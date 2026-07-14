from __future__ import annotations

import json
from dataclasses import replace

import pandas as pd
import pytest

from labrecipe.data.models import ColumnMetadata, ParserFacts
from labrecipe.diagnostics import Diagnostic, DiagnosticSeverity
from labrecipe.recipe.models import ColumnRole
from labrecipe.transforms.lineage import derive_lineage_id, raw_lineage_id
from labrecipe.transforms.models import (
    FrameSnapshot,
    MethodEvidence,
    PointMask,
    StageStore,
    TransformRecord,
)


def metadata() -> tuple[ColumnMetadata, ...]:
    return (
        ColumnMetadata("time", ColumnRole.AXIS, "float64", "s", False),
        ColumnMetadata("signal", ColumnRole.SIGNAL, "float64", "V", False),
    )


def parser_facts() -> ParserFacts:
    return ParserFacts(
        format="csv",
        encoding="utf-8",
        delimiter=",",
        header=0,
        decimal=".",
        thousands=None,
        na_values=(),
        keep_default_na=False,
        quoting=0,
        date_policy="none",
        date_columns=(),
        engine="python",
    )


def snapshot(stage: str = "raw", lineage: str = "sha256:raw") -> FrameSnapshot:
    return FrameSnapshot(
        stage,
        lineage,
        pd.DataFrame({"time": [0.0, 1.0], "signal": [1.0, 2.0]}),
        (11, 12),
        metadata(),
        (PointMask("missing", (12,), column="signal"),),
    )


def test_frame_snapshot_is_copy_isolated_and_validates_structure() -> None:
    source = pd.DataFrame({"time": [0.0, 1.0], "signal": [1.0, 2.0]})
    item = FrameSnapshot(
        "raw",
        "sha256:raw",
        source,
        (11, 12),
        metadata(),
        (PointMask("missing", (12,), column="signal"),),
    )
    source.loc[0, "signal"] = 99
    returned = item.to_frame()
    returned.loc[1, "signal"] = -1

    assert item.to_frame()["signal"].tolist() == [1.0, 2.0]
    assert item.source_row_ids == (11, 12)
    assert item.column_metadata == metadata()
    assert item.masks[0].source_row_ids == (12,)
    assert item.lineage_id == "sha256:raw"
    with pytest.raises(ValueError, match="equal length"):
        FrameSnapshot("raw", "id", source, (1,), metadata())
    with pytest.raises(ValueError, match="metadata"):
        FrameSnapshot("raw", "id", source, (1, 2), metadata()[:1])


def test_stage_store_reserves_raw_and_is_persistent() -> None:
    raw = snapshot()
    store = StageStore(raw)
    child = snapshot("clean", "sha256:clean")
    published = store.publish(child, parent_stage="raw")

    assert store.names == ("raw",)
    assert published.names == ("raw", "clean")
    assert tuple(published) == ("raw", "clean")
    with pytest.raises(KeyError, match="parent"):
        store.publish(child, parent_stage="missing")
    with pytest.raises(ValueError, match="reserved"):
        store.publish(snapshot("raw"), parent_stage="raw")
    with pytest.raises(ValueError, match="alias"):
        published.publish(snapshot("clean"), parent_stage="clean")
    with pytest.raises(ValueError, match="already exists"):
        published.publish(snapshot("clean"), parent_stage="raw")
    with pytest.raises(ValueError, match="reserved raw"):
        StageStore(snapshot("not-raw"))


def test_raw_and_derived_lineage_are_canonical_and_sensitive_to_step_identity() -> None:
    raw_kwargs = {
        "source_hash": "source-hash",
        "recipe_hash": "recipe-hash",
        "parser_facts": parser_facts(),
        "column_metadata": metadata(),
    }
    first_raw = raw_lineage_id(**raw_kwargs)
    assert first_raw == raw_lineage_id(**raw_kwargs)
    base = {
        "parent_lineage_id": first_raw,
        "step_id": "scale",
        "operation": "fake.scale",
        "provider": "labrecipe",
        "provider_version": "0.1.0",
        "provider_api": "1",
        "effective_parameters": {"factor": 2.0},
        "input_stage": "raw",
        "output_stage": "scaled",
        "input_columns": ("signal",),
        "output_columns": ("signal",),
    }
    lineage = derive_lineage_id(**base)
    assert lineage == derive_lineage_id(**base)

    changes = (
        {"provider_version": "0.2.0"},
        {"effective_parameters": {"factor": 3.0}},
        {"input_columns": ("time", "signal")},
        {"output_columns": ("scaled_signal",)},
        {"parent_lineage_id": "sha256:other"},
    )
    for change in changes:
        assert derive_lineage_id(**(base | change)) != lineage


def test_transform_record_is_complete_json_safe_and_delta_checked() -> None:
    diagnostic = Diagnostic(
        code="TRANSFORM_NOTE",
        severity=DiagnosticSeverity.INFO,
        stage="transform",
        message="recorded",
    )
    record = TransformRecord(
        step_id="scale",
        operation="fake.scale",
        provider="labrecipe",
        provider_version="0.1.0",
        provider_api="1",
        effective_parameters={"factor": 2.0, "columns": ["signal"]},
        input_stage="raw",
        output_stage="scaled",
        input_lineage_id="sha256:raw",
        output_lineage_id="sha256:scaled",
        input_columns=("time", "signal"),
        output_columns=("time", "signal"),
        input_units=(("time", "s"), ("signal", "V")),
        output_units=(("time", "s"), ("signal", "V")),
        input_row_count=2,
        output_row_count=2,
        row_delta=0,
        input_column_count=2,
        output_column_count=2,
        column_delta=0,
        input_group_count=1,
        output_group_count=1,
        group_delta=0,
        input_replicate_count=1,
        output_replicate_count=1,
        replicate_delta=0,
        masks=(PointMask("flagged", (12,), column="signal"),),
        evidence=(MethodEvidence("scale", {"factor": 2.0}),),
        diagnostics=(diagnostic,),
    )
    serialized = record.as_record()

    assert set(serialized) == {
        "step_id",
        "operation",
        "provider",
        "provider_version",
        "provider_api",
        "effective_parameters",
        "input_stage",
        "output_stage",
        "input_lineage_id",
        "output_lineage_id",
        "input_columns",
        "output_columns",
        "input_units",
        "output_units",
        "input_row_count",
        "output_row_count",
        "row_delta",
        "input_column_count",
        "output_column_count",
        "column_delta",
        "input_group_count",
        "output_group_count",
        "group_delta",
        "input_replicate_count",
        "output_replicate_count",
        "replicate_delta",
        "masks",
        "evidence",
        "diagnostics",
    }
    json.dumps(serialized, allow_nan=False)
    with pytest.raises(ValueError):
        MethodEvidence("bad", {"value": float("nan")})
    with pytest.raises(ValueError):
        replace(record, effective_parameters={"value": float("inf")})
