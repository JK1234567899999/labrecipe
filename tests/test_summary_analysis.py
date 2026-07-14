from __future__ import annotations

import math

import numpy as np
import pandas as pd
import pytest

from labrecipe.analyses.runner import AnalysisError, run_analyses
from labrecipe.data.models import ColumnMetadata
from labrecipe.recipe.models import ColumnRole, Recipe
from labrecipe.registry import default_registry
from labrecipe.transforms.models import (
    FrameSnapshot,
    PointMask,
    StageStore,
    TransformRunResult,
)


def _parameters(
    *,
    signals: list[str] | None = None,
    axis: str | None = "time",
    metrics: list[str] | None = None,
    quantiles: list[float] | None = None,
    quantile_method: str = "linear",
    mad_scale: str = "raw",
    missing_policy: str = "error",
    gap_policy: str = "error",
    group_columns: list[str] | None = None,
    replicate_columns: list[str] | None = None,
    aggregation: str = "rows",
    replicate_reducer: str | None = None,
    group_dispersion: str | None = None,
) -> dict[str, object]:
    result: dict[str, object] = {
        "signals": ["signal"] if signals is None else signals,
        "axis": axis,
        "metrics": ["mean"] if metrics is None else metrics,
        "quantiles": [] if quantiles is None else quantiles,
        "quantile_method": quantile_method,
        "mad_scale": mad_scale,
        "missing_policy": missing_policy,
        "gap_policy": gap_policy,
        "group_columns": [] if group_columns is None else group_columns,
        "replicate_columns": [] if replicate_columns is None else replicate_columns,
        "aggregation": aggregation,
        "replicate_reducer": replicate_reducer,
        "group_dispersion": group_dispersion,
    }
    return result


def _recipe(
    parameters: dict[str, object],
    *,
    groups: bool = False,
    replicates: bool = False,
    gap_factor: float = 5.0,
) -> Recipe:
    columns: list[dict[str, object]] = [
        {"name": "time", "role": "axis", "unit": "s"},
        {"name": "signal", "role": "signal", "unit": "V"},
    ]
    if groups:
        columns.append({"name": "group", "role": "group", "unitless": True})
    if replicates:
        columns.append(
            {"name": "replicate", "role": "replicate", "unitless": True}
        )
    return Recipe.model_validate(
        {
            "schema_version": 1,
            "source": {"path": "data.csv", "format": "csv"},
            "columns": columns,
            "validation": {"gap_factor": gap_factor},
            "analyses": [
                {
                    "id": "stats",
                    "operation": "summary",
                    "stage": "raw",
                    "parameters": parameters,
                }
            ],
        }
    )


def _transformed(
    frame: pd.DataFrame,
    *,
    groups: bool = False,
    replicates: bool = False,
    masks: tuple[PointMask, ...] = (),
    row_ids: tuple[int, ...] | None = None,
) -> TransformRunResult:
    metadata = [
        ColumnMetadata("time", ColumnRole.AXIS, str(frame["time"].dtype), "s", False),
        ColumnMetadata(
            "signal", ColumnRole.SIGNAL, str(frame["signal"].dtype), "V", False
        ),
    ]
    if groups:
        metadata.append(
            ColumnMetadata(
                "group", ColumnRole.GROUP, str(frame["group"].dtype), None, True
            )
        )
    if replicates:
        metadata.append(
            ColumnMetadata(
                "replicate",
                ColumnRole.REPLICATE,
                str(frame["replicate"].dtype),
                None,
                True,
            )
        )
    ids = tuple(range(1, len(frame) + 1)) if row_ids is None else row_ids
    snapshot = FrameSnapshot(
        "raw", "summary-lineage", frame, ids, tuple(metadata), masks
    )
    return TransformRunResult(StageStore(snapshot), (), (), "raw")


def _run(
    frame: pd.DataFrame,
    parameters: dict[str, object],
    *,
    groups: bool = False,
    replicates: bool = False,
    masks: tuple[PointMask, ...] = (),
    row_ids: tuple[int, ...] | None = None,
    gap_factor: float = 5.0,
):
    recipe = _recipe(
        parameters,
        groups=groups,
        replicates=replicates,
        gap_factor=gap_factor,
    )
    return run_analyses(
        recipe,
        _transformed(
            frame,
            groups=groups,
            replicates=replicates,
            masks=masks,
            row_ids=row_ids,
        ),
        default_registry(),
    )


def _records(result) -> dict[str, object]:
    return {record.metric: record for record in result.results[0].records}


def test_exact_scalar_extrema_area_gradient_values_and_units() -> None:
    frame = pd.DataFrame(
        {"time": [0.0, 1.0, 2.0, 3.0], "signal": [1.0, 2.0, 3.0, 4.0]}
    )
    parameters = _parameters(
        metrics=[
            "count",
            "min",
            "max",
            "range",
            "mean",
            "median",
            "sample_std",
            "mad",
            "quantiles",
            "extrema",
            "area",
            "gradient",
        ],
        quantiles=[0.25, 0.5, 0.75],
    )

    result = _run(frame, parameters)
    records = _records(result)

    assert records["count"].value == 4
    assert records["min"].value == 1.0
    assert records["max"].value == 4.0
    assert records["range"].value == 3.0
    assert records["mean"].value == 2.5
    assert records["median"].value == 2.5
    assert records["sample_std"].value == pytest.approx(math.sqrt(5.0 / 3.0))
    assert records["mad"].value == 1.0
    assert records["quantile_0.25"].value == 1.75
    assert records["quantile_0.5"].value == 2.5
    assert records["quantile_0.75"].value == 3.25
    assert records["extrema_min"].value == {
        "signal_value": 1.0,
        "axis_value": 0.0,
        "source_row_id": 1,
    }
    assert records["extrema_max"].value["source_row_id"] == 4
    assert records["area"].value == 7.5
    assert records["gradient"].value == (1.0, 1.0, 1.0, 1.0)
    assert records["count"].units["value"] == "dimensionless"
    assert records["mean"].units["value"] == "V"
    assert records["area"].units["value"] in {"second * volt", "volt * second"}
    assert records["gradient"].units["value"] == "volt / second"
    assert result.results[0].tables[0].rows[0]["source_row_id"] == 1


@pytest.mark.parametrize(
    ("method", "expected"),
    [
        ("linear", 2.5),
        ("lower", 0.0),
        ("higher", 10.0),
        ("midpoint", 5.0),
        ("nearest", 0.0),
    ],
)
def test_every_quantile_method_has_a_known_result(method: str, expected: float) -> None:
    frame = pd.DataFrame({"time": [0.0, 1.0], "signal": [0.0, 10.0]})
    result = _run(
        frame,
        _parameters(
            metrics=["quantiles"], quantiles=[0.25], quantile_method=method
        ),
    )
    record = result.results[0].records[0]
    assert record.value == expected
    assert record.details["quantile_method"] == method


@pytest.mark.parametrize(
    ("scale", "expected"), [("raw", 1.0), ("normal", 1.4826)]
)
def test_both_mad_scales_are_explicit(scale: str, expected: float) -> None:
    frame = pd.DataFrame({"time": [0.0, 1.0, 2.0], "signal": [0.0, 1.0, 10.0]})
    result = _run(frame, _parameters(axis=None, metrics=["mad"], mad_scale=scale))
    record = result.results[0].records[0]
    assert record.value == expected
    assert record.details["mad_scale"] == scale


def test_missing_exclusion_records_exact_ids_and_segments_without_bridging() -> None:
    frame = pd.DataFrame(
        {"time": [0.0, 1.0, 2.0, 3.0, 4.0], "signal": [0.0, 1.0, np.nan, 3.0, 4.0]}
    )
    mask = (PointMask("missing", (3,), column="signal"),)
    parameters = _parameters(
        metrics=["count", "area"], missing_policy="exclude", gap_policy="segment"
    )

    result = _run(frame, parameters, masks=mask)
    records = _records(result)

    assert records["count"].value == 4
    assert records["count"].effective_n == 4
    assert records["count"].excluded_source_row_ids == (3,)
    assert records["area"].value == 4.0
    assert records["area"].details["segments"] == (
        {"start_source_row_id": 1, "end_source_row_id": 2, "point_count": 2},
        {"start_source_row_id": 4, "end_source_row_id": 5, "point_count": 2},
    )


def test_gap_error_rejects_internal_missing_before_calculus() -> None:
    frame = pd.DataFrame(
        {"time": [0.0, 1.0, 2.0, 3.0], "signal": [0.0, 1.0, np.nan, 3.0]}
    )
    with pytest.raises(AnalysisError) as caught:
        _run(
            frame,
            _parameters(metrics=["area"], missing_policy="exclude", gap_policy="error"),
        )
    assert caught.value.diagnostics[0].code == "SUMMARY_INTERNAL_GAP"


def test_acquisition_gap_is_segmented_and_records_boundary_rows() -> None:
    frame = pd.DataFrame(
        {"time": [0.0, 1.0, 10.0, 11.0], "signal": [1.0, 1.0, 1.0, 1.0]}
    )
    segmented = _run(
        frame,
        _parameters(metrics=["area"], gap_policy="segment"),
        gap_factor=2.0,
    )
    record = segmented.results[0].records[0]
    assert record.value == 2.0
    assert record.details["acquisition_gap_boundaries"] == (
        {"left_source_row_id": 2, "right_source_row_id": 3},
    )

    with pytest.raises(AnalysisError) as caught:
        _run(
            frame,
            _parameters(metrics=["area"], gap_policy="error"),
            gap_factor=2.0,
        )
    assert caught.value.diagnostics[0].code == "SUMMARY_INTERNAL_GAP"


def test_transform_excluded_rows_are_segment_boundaries_after_filtering() -> None:
    frame = pd.DataFrame(
        {"time": [0.0, 1.0, 3.0, 4.0], "signal": [0.0, 1.0, 3.0, 4.0]}
    )
    result = _run(
        frame,
        _parameters(metrics=["area"], missing_policy="exclude", gap_policy="segment"),
        masks=(PointMask("excluded", (3,), column=None),),
        row_ids=(1, 2, 4, 5),
    )
    record = result.results[0].records[0]
    assert record.value == 4.0
    assert record.excluded_source_row_ids == (3,)
    assert record.details["transform_excluded_gap_boundaries"] == (
        {"left_source_row_id": 2, "right_source_row_id": 4},
    )


@pytest.mark.parametrize(
    ("axis", "code"),
    [
        ([0.0, 1.0, 1.0], "SUMMARY_AXIS_DUPLICATE"),
        ([0.0, 2.0, 1.0], "SUMMARY_AXIS_NONMONOTONIC"),
    ],
)
def test_duplicate_and_nonmonotonic_axes_have_stable_codes(
    axis: list[float], code: str
) -> None:
    frame = pd.DataFrame({"time": axis, "signal": [0.0, 1.0, 2.0]})
    with pytest.raises(AnalysisError) as caught:
        _run(frame, _parameters(metrics=["gradient"], gap_policy="segment"))
    assert caught.value.diagnostics[0].code == code


def test_too_short_gradient_segment_has_stable_code() -> None:
    frame = pd.DataFrame(
        {"time": [0.0, 1.0, 2.0], "signal": [0.0, np.nan, 2.0]}
    )
    with pytest.raises(AnalysisError) as caught:
        _run(
            frame,
            _parameters(
                metrics=["gradient"], missing_policy="exclude", gap_policy="segment"
            ),
        )
    assert caught.value.diagnostics[0].code == "SUMMARY_SEGMENT_TOO_SHORT"


def test_interleaved_groups_remain_independent_for_gradient() -> None:
    frame = pd.DataFrame(
        {
            "time": [0.0, 0.0, 1.0, 1.0, 2.0, 2.0],
            "signal": [0.0, 0.0, 100.0, 0.0, 0.0, 0.0],
            "group": pd.Series(["A", "B", "A", "B", "A", "B"], dtype="string"),
        }
    )
    result = _run(
        frame,
        _parameters(
            metrics=["gradient"], gap_policy="segment", group_columns=["group"]
        ),
        groups=True,
    )

    assert [dict(item.group_key) for item in result.results] == [
        {"group": "A"},
        {"group": "B"},
    ]
    assert result.results[1].records[0].value == (0.0, 0.0, 0.0)


@pytest.mark.parametrize(
    ("reducer", "expected"), [("mean", 5.0), ("median", 5.0)]
)
def test_replicate_first_aggregation_uses_replicate_n_not_row_n(
    reducer: str, expected: float
) -> None:
    frame = pd.DataFrame(
        {
            "time": list(map(float, range(2))) + list(map(float, range(8))),
            "signal": [0.0, 0.0] + [10.0] * 8,
            "group": pd.Series(["A"] * 10, dtype="string"),
            "replicate": pd.Series(["R1"] * 2 + ["R2"] * 8, dtype="string"),
        }
    )
    result = _run(
        frame,
        _parameters(
            axis=None,
            metrics=["mean"],
            group_columns=["group"],
            replicate_columns=["replicate"],
            aggregation="replicate_then_group",
            replicate_reducer=reducer,
            group_dispersion="sample_std",
        ),
        groups=True,
        replicates=True,
    )
    record = result.results[0].records[0]

    assert record.value == expected
    assert record.effective_n == 2
    assert record.experimental_unit == "replicate"
    assert record.details["contributing_row_count"] == 10
    assert record.details["replicate_values"] == (0.0, 10.0)
    assert record.details["group_dispersion_value"] == pytest.approx(math.sqrt(50.0))


@pytest.mark.parametrize(
    ("dispersion", "expected"),
    [("mad_raw", 5.0), ("mad_normal", 7.413)],
)
def test_replicate_dispersion_choices_are_known(
    dispersion: str, expected: float
) -> None:
    frame = pd.DataFrame(
        {
            "time": [0.0, 0.0],
            "signal": [0.0, 10.0],
            "group": pd.Series(["A", "A"], dtype="string"),
            "replicate": pd.Series(["R1", "R2"], dtype="string"),
        }
    )
    result = _run(
        frame,
        _parameters(
            axis=None,
            metrics=["mean"],
            group_columns=["group"],
            replicate_columns=["replicate"],
            aggregation="replicate_then_group",
            replicate_reducer="mean",
            group_dispersion=dispersion,
        ),
        groups=True,
        replicates=True,
    )
    assert result.results[0].records[0].details["group_dispersion_value"] == pytest.approx(
        expected
    )
