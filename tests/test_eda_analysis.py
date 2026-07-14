from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from labrecipe.analyses.runner import AnalysisError, run_analyses
from labrecipe.data.models import ColumnMetadata
from labrecipe.recipe.models import ColumnRole, Recipe
from labrecipe.registry import default_registry
from labrecipe.transforms.models import FrameSnapshot, PointMask, StageStore, TransformRunResult


def _run(
    frame: pd.DataFrame,
    operation: str,
    parameters: dict[str, object],
    *,
    masks: tuple[PointMask, ...] = (),
    row_ids: tuple[int, ...] | None = None,
):
    frame = frame.copy(deep=True)
    frame.insert(0, "time", np.arange(len(frame), dtype=float))
    columns = []
    metadata = []
    for name in frame.columns:
        role = (
            ColumnRole.AXIS
            if name == "time"
            else (ColumnRole.GROUP if name == "group" else ColumnRole.SIGNAL)
        )
        unit = None if role is ColumnRole.GROUP else ("s" if role is ColumnRole.AXIS else "V")
        columns.append(
            {"name": name, "role": role.value, **({"unit": unit} if unit else {"unitless": True})}
        )
        metadata.append(ColumnMetadata(name, role, str(frame[name].dtype), unit, unit is None))
    recipe = Recipe.model_validate(
        {
            "schema_version": 1,
            "source": {"path": "data.csv", "format": "csv"},
            "columns": columns,
            "analyses": [
                {
                    "id": "eda",
                    "operation": operation,
                    "stage": "raw",
                    "parameters": parameters,
                }
            ],
        }
    )
    ids = tuple(range(1, len(frame) + 1)) if row_ids is None else row_ids
    snapshot = FrameSnapshot("raw", "eda-lineage", frame, ids, tuple(metadata), masks)
    transformed = TransformRunResult(StageStore(snapshot), (), (), "raw")
    return run_analyses(recipe, transformed, default_registry())


def test_distribution_exact_counts_edges_units_and_lineage() -> None:
    frame = pd.DataFrame({"x": [0.0, 0.5, 1.0, 1.5, 2.0]})
    result = _run(
        frame,
        "distribution",
        {
            "variables": ["x"],
            "missing_policy": "error",
            "bins": None,
            "bin_edges": [0.0, 1.0, 2.0],
        },
    ).results[0]
    record = result.records[0]
    assert record.value == (2, 3)
    assert record.details["resolved_edges"] == (0.0, 1.0, 2.0)
    assert result.tables[0].rows[1]["count"] == 3
    assert result.units == {"x": "V"}
    assert result.source_stage == "raw"
    assert result.source_lineage_id == "eda-lineage"
    assert result.effective_n == 5


def test_distribution_and_scatter_exclude_exact_selected_rows() -> None:
    frame = pd.DataFrame({"x": [1.0, np.nan, 3.0, 4.0], "y": [2.0, 4.0, np.inf, 8.0]})
    distribution = _run(
        frame,
        "distribution",
        {
            "variables": ["x"],
            "missing_policy": "exclude",
            "bins": 2,
            "bin_edges": None,
        },
    ).results[0]
    assert distribution.source_row_ids == (1, 3, 4)
    assert distribution.excluded_source_row_ids == (2,)
    scatter = _run(
        frame,
        "scatter",
        {"x": "x", "y": "y", "missing_policy": "exclude"},
    ).results[0]
    assert scatter.source_row_ids == (1, 4)
    assert scatter.excluded_source_row_ids == (2, 3)
    assert scatter.records[0].details["excluded_pair_count"] == 2
    assert [row["source_row_id"] for row in scatter.tables[0].rows] == [1, 4]


@pytest.mark.parametrize("operation", ["distribution", "scatter"])
def test_error_policy_never_silently_filters(operation: str) -> None:
    frame = pd.DataFrame({"x": [1.0, np.nan, 3.0], "y": [2.0, 4.0, 6.0]})
    parameters = (
        {
            "variables": ["x"],
            "missing_policy": "error",
            "bins": 2,
            "bin_edges": None,
        }
        if operation == "distribution"
        else {"x": "x", "y": "y", "missing_policy": "error"}
    )
    with pytest.raises(AnalysisError) as caught:
        _run(frame, operation, parameters)
    assert caught.value.diagnostics[0].code == "EDA_SELECTED_VALUES_INVALID"
    assert caught.value.diagnostics[0].details["source_row_ids"] == (2,)


@pytest.mark.parametrize(("method", "expected"), [("pearson", 1.0), ("spearman", 1.0)])
def test_known_correlations_and_multiplicity_context(method: str, expected: float) -> None:
    frame = pd.DataFrame(
        {"x": [1.0, 2.0, 3.0, 4.0], "y": [2.0, 4.0, 6.0, 8.0], "z": [4.0, 1.0, 3.0, 2.0]}
    )
    run = _run(
        frame,
        "correlation",
        {
            "pairs": [{"x": "x", "y": "y"}],
            "method": method,
            "alternative": "two-sided",
            "missing_policy": "error",
            "comparison_family": "preplanned_primary",
            "planned_comparisons": 1,
            "correction": "none",
        },
    )
    assert len(run.results) == 1
    result = run.results[0]
    record = result.records[0]
    assert record.value["coefficient"] == pytest.approx(expected)
    assert record.details["comparison_family"] == "preplanned_primary"
    assert record.details["planned_comparisons"] == 1
    assert record.details["correction"] == "none"
    assert "assumes" in result.assumptions[-1]
    assert result.columns == ("x", "y")


def test_pairwise_correlation_exclusions_are_exact() -> None:
    frame = pd.DataFrame({"x": [1.0, np.nan, 3.0, 4.0, 5.0], "y": [2.0, 4.0, 6.0, np.nan, 10.0]})
    result = _run(
        frame,
        "correlation",
        {
            "pairs": [{"x": "x", "y": "y"}],
            "method": "pearson",
            "alternative": "greater",
            "missing_policy": "exclude",
            "comparison_family": "one_pair",
            "planned_comparisons": 1,
            "correction": "none",
        },
    ).results[0]
    assert result.source_row_ids == (1, 3, 5)
    assert result.excluded_source_row_ids == (2, 4)
    assert result.effective_n == 3
    assert result.records[0].details["excluded_pair_count"] == 2


def test_masked_selected_point_is_excluded_with_stable_identity() -> None:
    frame = pd.DataFrame({"x": [1.0, 2.0, 3.0], "y": [2.0, 4.0, 6.0]})
    result = _run(
        frame,
        "scatter",
        {"x": "x", "y": "y", "missing_policy": "exclude"},
        masks=(PointMask("excluded", (20,), column="x"),),
        row_ids=(10, 20, 30),
    ).results[0]
    assert result.source_row_ids == (10, 30)
    assert result.excluded_source_row_ids == (20,)


@pytest.mark.parametrize(
    ("frame", "code"),
    [
        (pd.DataFrame({"x": [1.0, 2.0], "y": [2.0, 3.0]}), "EDA_CORRELATION_TOO_SHORT"),
        (pd.DataFrame({"x": [1.0, 1.0, 1.0], "y": [2.0, 3.0, 4.0]}), "EDA_CORRELATION_CONSTANT"),
    ],
)
def test_invalid_correlation_inputs_fail_stably(frame: pd.DataFrame, code: str) -> None:
    with pytest.raises(AnalysisError) as caught:
        _run(
            frame,
            "correlation",
            {
                "pairs": [{"x": "x", "y": "y"}],
                "method": "pearson",
                "alternative": "two-sided",
                "missing_policy": "error",
                "comparison_family": "invalid_control",
                "planned_comparisons": 1,
                "correction": "none",
            },
        )
    assert caught.value.diagnostics[0].code == code


def test_group_partitions_have_independent_pairwise_samples() -> None:
    frame = pd.DataFrame(
        {
            "x": [1.0, 10.0, 2.0, 20.0, 3.0, 30.0],
            "y": [2.0, 30.0, 4.0, 20.0, 6.0, 10.0],
            "group": pd.Series(["A", "B"] * 3, dtype="string"),
        }
    )
    results = _run(
        frame,
        "correlation",
        {
            "pairs": [{"x": "x", "y": "y"}],
            "method": "spearman",
            "alternative": "two-sided",
            "missing_policy": "error",
            "comparison_family": "groups",
            "planned_comparisons": 1,
            "correction": "none",
        },
    ).results
    assert results[0].records[0].value["coefficient"] == pytest.approx(1.0)
    assert results[1].records[0].value["coefficient"] == pytest.approx(-1.0)
