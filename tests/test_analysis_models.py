from __future__ import annotations

import json

import pandas as pd
import pytest
from pydantic import BaseModel, ConfigDict

from labrecipe.analyses.models import AnalysisResult, MetricRecord
from labrecipe.analyses.runner import AnalysisError, run_analyses
from labrecipe.data.models import ColumnMetadata
from labrecipe.hashing import canonical_json
from labrecipe.plan import plan_recipe
from labrecipe.recipe.models import ColumnRole, Recipe
from labrecipe.registry import AnalysisDescriptor, OperationRegistry
from labrecipe.transforms.grouping import partition_snapshot
from labrecipe.transforms.models import (
    FrameSnapshot,
    PointMask,
    StageStore,
    TransformRunResult,
)


class ProbeParams(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    signal: str
    missing_policy: str = "error"


def _recipe(analyses: list[dict[str, object]]) -> Recipe:
    return Recipe.model_validate(
        {
            "schema_version": 1,
            "source": {"path": "data.csv", "format": "csv"},
            "columns": [
                {"name": "time", "role": "axis", "unit": "s"},
                {"name": "signal", "role": "signal", "unit": "V"},
                {"name": "group", "role": "group", "unitless": True},
            ],
            "analyses": analyses,
        }
    )


def _result(snapshot: FrameSnapshot, invocation, parameters: ProbeParams):
    results = []
    metadata = {item.name: item for item in snapshot.column_metadata}
    for partition in partition_snapshot(snapshot):
        frame = partition.to_frame()
        value = float(frame[parameters.signal].iloc[0])
        record = MetricRecord(
            analysis_id=invocation.spec.id,
            method="probe",
            source_stage=snapshot.stage,
            source_lineage_id=snapshot.lineage_id,
            columns=(parameters.signal,),
            units={"value": metadata[parameters.signal].unit},
            missing_policy=parameters.missing_policy,
            exclusion_policy="none",
            effective_n=len(frame),
            experimental_unit="row",
            aggregation="rows",
            assumptions=("first row is representative",),
            diagnostic_codes=(),
            metric="first",
            value=value,
            group_key=partition.context.group_labels,
            replicate_key=partition.context.replicate_labels,
            source_row_ids=partition.context.source_row_ids,
            excluded_source_row_ids=(),
        )
        results.append(
            AnalysisResult(
                analysis_id=invocation.spec.id,
                method="probe",
                source_stage=snapshot.stage,
                source_lineage_id=snapshot.lineage_id,
                columns=(parameters.signal,),
                units={"value": metadata[parameters.signal].unit},
                group_key=partition.context.group_labels,
                replicate_key=partition.context.replicate_labels,
                missing_policy=parameters.missing_policy,
                exclusion_policy="none",
                effective_n=len(frame),
                experimental_unit="row",
                aggregation="rows",
                assumptions=("first row is representative",),
                diagnostic_codes=(),
                source_row_ids=partition.context.source_row_ids,
                excluded_source_row_ids=(),
                records=(record,),
            )
        )
        frame.loc[:, parameters.signal] = -999.0
    return tuple(results)


def _registry(callable_=_result) -> OperationRegistry:
    return OperationRegistry(
        (
            AnalysisDescriptor(
                name="probe",
                parameter_model=ProbeParams,
                callable=callable_,
                column_resolver=lambda params: (params.signal,),
            ),
        )
    )


def _transformed() -> TransformRunResult:
    metadata = (
        ColumnMetadata("time", ColumnRole.AXIS, "float64", "s", False),
        ColumnMetadata("signal", ColumnRole.SIGNAL, "float64", "V", False),
        ColumnMetadata("group", ColumnRole.GROUP, "string", None, True),
    )
    raw = FrameSnapshot(
        "raw",
        "lineage-raw",
        pd.DataFrame(
            {
                "time": [0.0, 0.0, 1.0],
                "signal": [1.0, 10.0, 2.0],
                "group": pd.Series(["A", "B", "A"], dtype="string"),
            }
        ),
        (1, 2, 3),
        metadata,
        (PointMask("flagged", (3,), column="signal"),),
    )
    scaled = FrameSnapshot(
        "scaled",
        "lineage-scaled",
        pd.DataFrame(
            {
                "time": [0.0, 0.0, 1.0],
                "signal": [100.0, 1000.0, 200.0],
                "group": pd.Series(["A", "B", "A"], dtype="string"),
            }
        ),
        (1, 2, 3),
        metadata,
        raw.masks,
    )
    return TransformRunResult(
        raw_store := StageStore(raw).publish(scaled, parent_stage="raw"),
        (),
        (),
        raw_store.names[-1],
    )


def test_metric_record_is_frozen_and_exactly_json_safe() -> None:
    record = MetricRecord(
        analysis_id="stats",
        method="summary",
        source_stage="clean",
        source_lineage_id="lineage-clean",
        columns=("signal",),
        units={"value": "V"},
        missing_policy="exclude",
        exclusion_policy="missing_nonfinite_transform_excluded",
        effective_n=3,
        experimental_unit="row",
        aggregation="rows",
        assumptions=("finite values",),
        diagnostic_codes=("OMITTED_ROWS",),
        group_key=(),
        replicate_key=(),
        metric="mean",
        value=2.0,
        source_row_ids=(1, 3, 4),
        excluded_source_row_ids=(2,),
    )

    serialized = record.as_record()

    assert tuple(serialized)[:13] == (
        "analysis_id",
        "method",
        "source_stage",
        "source_lineage_id",
        "columns",
        "units",
        "missing_policy",
        "exclusion_policy",
        "effective_n",
        "experimental_unit",
        "aggregation",
        "assumptions",
        "diagnostic_codes",
    )
    assert json.loads(canonical_json(serialized))["excluded_source_row_ids"] == [2]
    with pytest.raises(TypeError):
        record.units["value"] = "A"  # type: ignore[index]


def test_planner_validates_typed_analysis_defaults_and_parameter_columns() -> None:
    recipe = _recipe(
        [
            {
                "id": "stats",
                "operation": "probe",
                "parameters": {"signal": "signal"},
            }
        ]
    )

    planned = plan_recipe(recipe, registry=_registry()).operations[0]

    assert planned.parameters == {"signal": "signal", "missing_policy": "error"}

    bad = _recipe(
        [
            {
                "id": "stats",
                "operation": "probe",
                "parameters": {"signal": "absent"},
            }
        ]
    )
    with pytest.raises(Exception) as caught:
        plan_recipe(bad, registry=_registry())
    assert caught.value.diagnostics[0].code == "COLUMN_REFERENCE_UNKNOWN"
    assert caught.value.diagnostics[0].location == "analyses.0.columns"


def test_runner_uses_named_stage_and_preserves_first_seen_partition_order() -> None:
    recipe = _recipe(
        [
            {
                "id": "raw_stats",
                "operation": "probe",
                "stage": "raw",
                "parameters": {"signal": "signal"},
            },
            {
                "id": "scaled_stats",
                "operation": "probe",
                "stage": "scaled",
                "parameters": {"signal": "signal"},
            },
        ]
    )
    transformed = _transformed()
    raw_before = transformed.stages["raw"].to_frame()
    scaled_before = transformed.stages["scaled"].to_frame()
    masks_before = tuple(item.as_record() for item in transformed.stages["raw"].masks)
    records_before = transformed.records

    result = run_analyses(recipe, transformed, _registry())

    assert [(item.analysis_id, dict(item.group_key)) for item in result.results] == [
        ("raw_stats", {"group": "A"}),
        ("raw_stats", {"group": "B"}),
        ("scaled_stats", {"group": "A"}),
        ("scaled_stats", {"group": "B"}),
    ]
    assert [item.records[0].value for item in result.results] == [1.0, 10.0, 100.0, 1000.0]
    pd.testing.assert_frame_equal(transformed.stages["raw"].to_frame(), raw_before)
    pd.testing.assert_frame_equal(transformed.stages["scaled"].to_frame(), scaled_before)
    assert tuple(item.as_record() for item in transformed.stages["raw"].masks) == masks_before
    assert transformed.records == records_before


@pytest.mark.parametrize(
    ("stage", "signal", "code", "location"),
    [
        ("missing", "signal", "ANALYSIS_STAGE_UNKNOWN", "analyses.0.stage"),
        ("raw", "missing", "ANALYSIS_COLUMN_UNKNOWN", "analyses.0.columns"),
    ],
)
def test_runner_rejects_stage_and_column_before_calling_operation(
    stage: str, signal: str, code: str, location: str
) -> None:
    called = False

    def spy(*_args):
        nonlocal called
        called = True
        return ()

    recipe = _recipe(
        [
            {
                "id": "stats",
                "operation": "probe",
                "stage": stage,
                "parameters": {"signal": signal},
            }
        ]
    )

    with pytest.raises(AnalysisError) as caught:
        run_analyses(recipe, _transformed(), _registry(spy))

    assert not called
    assert caught.value.diagnostics[0].code == code
    assert caught.value.diagnostics[0].location == location
    assert caught.value.diagnostics[0].details["analysis_id"] == "stats"
