from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from pydantic import ValidationError

from labrecipe.data.models import ColumnMetadata
from labrecipe.diagnostics import Diagnostic, DiagnosticSeverity
from labrecipe.errors import RecipeValidationError, SerializationError
from labrecipe.plan import plan_recipe
from labrecipe.recipe.models import ColumnRole, NumericTolerance, Recipe
from labrecipe.serialization import (
    EquivalencePolicy,
    canonical_csv_bytes,
    canonical_json_bytes,
    diagnostics_json_bytes,
    quality_markdown_bytes,
    stage_schema_record,
    validate_equivalence,
)
from labrecipe.transforms.models import FrameSnapshot


def recipe_mapping() -> dict[str, object]:
    return {
        "schema_version": 1,
        "source": {"path": "data/input.csv", "format": "csv"},
        "columns": [
            {"name": "time", "role": "axis", "unit": "s"},
            {"name": "signal", "role": "signal", "unit": "V"},
        ],
        "transforms": [
            {
                "id": "smooth",
                "operation": "smooth.rolling",
                "output_stage": "smoothed",
                "parameters": {
                    "input_column": "signal",
                    "output_column": "smooth1",
                    "method": "mean",
                    "window_samples": 3,
                    "center": True,
                    "min_periods": 1,
                    "edge_policy": "partial",
                    "nan_policy": "error",
                },
            },
            {
                "id": "scaled",
                "operation": "smooth.rolling",
                "input_stage": "smoothed",
                "output_stage": "scaled",
                "parameters": {
                    "input_column": "smooth1",
                    "output_column": "smooth2",
                    "method": "mean",
                    "window_samples": 3,
                    "center": True,
                    "min_periods": 1,
                    "edge_policy": "partial",
                    "nan_policy": "error",
                },
            },
        ],
    }


def snapshot(*, unit: str = "V", frame: pd.DataFrame | None = None) -> FrameSnapshot:
    data = (
        frame
        if frame is not None
        else pd.DataFrame(
            {
                "time": [0.0, 1.0, 2.0],
                "signal": [1.0, np.nan, np.inf],
                "group": ["a", "a", "b"],
                "replicate": [1, 2, 1],
            }
        )
    )
    return FrameSnapshot(
        "clean",
        "lineage-clean",
        data,
        (3, 4, 8),
        (
            ColumnMetadata("time", ColumnRole.AXIS, "float64", "s", False),
            ColumnMetadata("signal", ColumnRole.SIGNAL, "float64", unit, False),
            ColumnMetadata("group", ColumnRole.GROUP, "object", None, True),
            ColumnMetadata("replicate", ColumnRole.REPLICATE, "int64", None, True),
        ),
    )


def test_canonical_json_golden_utf8_sorted_compact_and_terminal_lf() -> None:
    value = {
        "z": "한글",
        "a": {"when": datetime(2026, 7, 14, 10, 0, tzinfo=UTC), "n": 2},
        "path": Path("logical/result.json"),
    }

    assert (
        canonical_json_bytes(value)
        == (
            '{"a":{"n":2,"when":"2026-07-14T10:00:00.000000Z"},'
            '"path":"logical/result.json","z":"한글"}\n'
        ).encode()
    )


@pytest.mark.parametrize("value", [np.nan, np.inf, -np.inf, Path("/private/data.json")])
def test_canonical_json_rejects_nonfinite_and_absolute_paths(value: object) -> None:
    with pytest.raises(SerializationError) as caught:
        canonical_json_bytes({"value": value})

    assert caught.value.diagnostics[0].code == "SERIALIZATION_JSON_INVALID"


def test_canonical_csv_golden_order_quoting_float_nan_and_lf() -> None:
    frame = pd.DataFrame(
        {
            "label": ["한글,one", 'two"quoted', "three"],
            "value": [1.2345678901234567, np.nan, 2.0],
        },
        index=[9, 3, 1],
    )

    assert (
        canonical_csv_bytes(frame, columns=("value", "label"))
        == ('value,label\n1.2345678901234567,"한글,one"\nNaN,"two""quoted"\n2,three\n').encode()
    )


def test_stage_schema_records_dtypes_units_rows_labels_and_separate_masks() -> None:
    record = stage_schema_record(snapshot())

    assert record["shape"] == [3, 4]
    assert [item["name"] for item in record["columns"]] == [
        "time",
        "signal",
        "group",
        "replicate",
    ]
    assert [item["dtype"] for item in record["columns"]] == [
        "float64",
        "float64",
        "str",
        "int64",
    ]
    assert [item["unit"] for item in record["columns"]] == ["s", "V", None, None]
    assert record["source_row_ids"] == [3, 4, 8]
    assert record["group_labels"] == [{"group": "a"}, {"group": "a"}, {"group": "b"}]
    assert record["replicate_labels"] == [
        {"replicate": 1},
        {"replicate": 2},
        {"replicate": 1},
    ]
    assert record["masks"]["nan"]["signal"] == [False, True, False]
    assert record["masks"]["positive_infinity"]["signal"] == [False, False, True]
    assert record["masks"]["negative_infinity"]["signal"] == [False, False, False]


def test_diagnostic_json_and_markdown_use_stable_severity_code_order() -> None:
    warning = Diagnostic(
        code="Z_WARNING",
        severity=DiagnosticSeverity.WARNING,
        stage="inspect",
        message="warning",
        location="signal",
        count=2,
        details={},
        hint="review",
    )
    error = warning.model_copy(
        update={"code": "A_ERROR", "severity": DiagnosticSeverity.ERROR, "message": "error"}
    )

    payload = diagnostics_json_bytes((warning, error)).decode()
    markdown = quality_markdown_bytes((warning, error)).decode()

    assert payload.index("A_ERROR") < payload.index("Z_WARNING")
    assert markdown.index("ERROR A_ERROR") < markdown.index("WARNING Z_WARNING")
    assert payload.endswith("\n") and markdown.endswith("\n")


def test_equivalence_rejects_broadcast_schema_mask_unit_and_missing_tolerance() -> None:
    reference = snapshot()
    reference_frame = reference.to_frame()
    schema = stage_schema_record(reference)
    policy = EquivalencePolicy(
        artifact_id="stage:clean",
        numeric_tolerances={
            "time": NumericTolerance(rtol=0.0, atol=0.0),
            "signal": NumericTolerance(rtol=1e-6, atol=1e-9),
        },
    )
    candidate_frame = reference_frame.copy()
    candidate_frame.loc[0, "signal"] += 5e-7
    candidate = snapshot(frame=candidate_frame)
    validate_equivalence(
        reference_frame,
        candidate_frame,
        policy,
        reference_schema=schema,
        candidate_schema=stage_schema_record(candidate),
    )

    with pytest.raises(SerializationError, match="broadcasting"):
        validate_equivalence(
            reference_frame,
            candidate_frame.iloc[:1],
            policy,
            reference_schema=schema,
            candidate_schema=schema,
        )
    changed_unit = stage_schema_record(snapshot(unit="mV"))
    with pytest.raises(SerializationError, match="unit"):
        validate_equivalence(
            reference_frame,
            reference_frame.copy(),
            policy,
            reference_schema=schema,
            candidate_schema=changed_unit,
        )
    missing_policy = EquivalencePolicy(
        artifact_id="stage:clean",
        numeric_tolerances={"time": NumericTolerance()},
    )
    with pytest.raises(SerializationError, match="no numeric tolerance"):
        validate_equivalence(
            reference_frame,
            reference_frame.copy(),
            missing_policy,
            reference_schema=schema,
            candidate_schema=schema,
        )


def test_output_policy_defaults_and_exact_selected_stage_inventory() -> None:
    default = plan_recipe(Recipe.model_validate(recipe_mapping()))
    assert default.outputs.directory == "labrecipe-output"
    assert default.outputs.stages == ("smoothed", "scaled")
    assert default.outputs.figure_formats == ("png",)
    assert tuple(default.outputs.numeric_tolerances["scaled"]) == (
        "time",
        "signal",
        "smooth1",
        "smooth2",
    )

    exact_mapping = recipe_mapping()
    exact_mapping["outputs"] = {
        "directory": "results/run-1",
        "stage_selection": ["raw", "scaled"],
        "figure_formats": ["png", "svg"],
        "default_numeric_tolerance": {"rtol": 1e-8, "atol": 1e-12},
        "numeric_tolerances": {"scaled": {"signal": {"rtol": 1e-6, "atol": 1e-9}}},
    }
    exact = plan_recipe(Recipe.model_validate(exact_mapping))
    assert exact.outputs.stages == ("raw", "scaled")
    assert exact.outputs.numeric_tolerances["scaled"]["signal"].rtol == 1e-6


@pytest.mark.parametrize(
    "outputs",
    [
        {"stage_selection": ["missing"]},
        {"stage_selection": ["raw", "raw"]},
        {"stage_selection": ["raw"], "default_numeric_tolerance": None},
        {"directory": "data"},
        {"directory": "/absolute/output"},
    ],
)
def test_output_policy_rejects_unknown_duplicate_missing_and_colliding_before_io(
    outputs: dict[str, object],
) -> None:
    mapping = recipe_mapping()
    mapping["outputs"] = outputs
    try:
        recipe = Recipe.model_validate(mapping)
    except ValidationError:
        return
    with pytest.raises(RecipeValidationError):
        plan_recipe(recipe)
