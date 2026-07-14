from __future__ import annotations

import copy
import xml.etree.ElementTree as ET
from pathlib import Path

import matplotlib
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import pytest

from labrecipe.analyses.runner import run_analyses
from labrecipe.data.models import ColumnMetadata
from labrecipe.errors import RecipeValidationError
from labrecipe.plan import plan_recipe
from labrecipe.recipe.models import ColumnRole, Recipe
from labrecipe.registry import default_registry
from labrecipe.transforms.models import (
    FrameSnapshot,
    PointMask,
    StageStore,
    TransformRunResult,
)
from labrecipe.visualization.renderer import FigureError, render_figures


def _figure_parameters(**updates: object) -> dict[str, object]:
    values: dict[str, object] = {
        "source_stages": ["raw"],
        "x_column": "time",
        "y_columns": ["signal"],
        "group_columns": [],
        "replicate_columns": [],
        "width_inches": 5.0,
        "height_inches": 3.0,
        "dpi": 100,
        "formats": ["png"],
        "title": None,
        "x_label": None,
        "y_label": None,
        "x_limits": None,
        "y_limits": None,
        "style": "labrecipe",
        "analysis_id": None,
        "table_id": None,
    }
    values.update(updates)
    return values


def _recipe(
    figures: list[dict[str, object]], analyses: list[dict[str, object]] | None = None
) -> Recipe:
    return Recipe.model_validate(
        {
            "schema_version": 1,
            "source": {"path": "data.csv", "format": "csv"},
            "columns": [
                {"name": "time", "role": "axis", "unit": "s"},
                {"name": "signal", "role": "signal", "unit": "V"},
                {"name": "other", "role": "signal", "unit": "A"},
                {"name": "group", "role": "group", "unitless": True},
            ],
            "validation": {"gap_factor": 2.0},
            "analyses": [] if analyses is None else analyses,
            "figures": figures,
        }
    )


def _trace_recipe(parameters: dict[str, object] | None = None) -> Recipe:
    return _recipe(
        [
            {
                "id": "trace_plot",
                "operation": "trace_overlay",
                "stage": "raw",
                "parameters": _figure_parameters() if parameters is None else parameters,
            }
        ]
    )


def _transforms() -> TransformRunResult:
    frame = pd.DataFrame(
        {
            "time": [0.0, 1.0, 2.0, 10.0, 11.0, 12.0],
            "signal": [0.0, np.nan, 2.0, 3.0, 4.0, 5.0],
            "other": [5.0, 4.0, 3.0, 2.0, 1.0, 0.0],
            "group": pd.Series(["A"] * 6, dtype="string"),
        }
    )
    metadata = (
        ColumnMetadata("time", ColumnRole.AXIS, "float64", "s", False),
        ColumnMetadata("signal", ColumnRole.SIGNAL, "float64", "V", False),
        ColumnMetadata("other", ColumnRole.SIGNAL, "float64", "A", False),
        ColumnMetadata("group", ColumnRole.GROUP, "string", None, True),
    )
    raw = FrameSnapshot(
        "raw",
        "raw-lineage",
        frame,
        tuple(range(1, 7)),
        metadata,
        (PointMask("missing", (2,), "signal"),),
    )
    processed_frame = frame.copy(deep=True)
    processed_frame["signal"] = [0.0, 1.0, 2.0, 3.0, 4.0, 5.0]
    processed_frame["smooth"] = [0.5, 1.0, 1.5, 3.5, 4.0, 4.5]
    processed_metadata = (
        *metadata,
        ColumnMetadata("smooth", ColumnRole.SIGNAL, "float64", "V", False),
    )
    processed = FrameSnapshot(
        "processed",
        "processed-lineage",
        processed_frame.iloc[[0, 1, 3, 4, 5]].reset_index(drop=True),
        (1, 2, 4, 5, 6),
        processed_metadata,
        (
            PointMask("missing", (2,), "signal"),
            PointMask("imputed", (2,), "signal"),
            PointMask("excluded", (3,), None),
            PointMask("edge_affected", (1, 6), "smooth"),
        ),
    )
    return TransformRunResult(
        StageStore(raw).publish(processed, parent_stage="raw"), (), (), "processed"
    )


def _analysis_recipe(kind: str) -> Recipe:
    if kind == "distribution":
        analysis = {
            "id": "dist",
            "operation": "distribution",
            "stage": "raw",
            "parameters": {
                "variables": ["other"],
                "missing_policy": "error",
                "bins": None,
                "bin_edges": [0.0, 2.0, 4.0, 6.0],
            },
        }
        figure_parameters = _figure_parameters(
            x_column="left_edge",
            y_columns=["count"],
            analysis_id="dist",
            table_id="distribution_bins",
        )
        analysis_id = "dist"
    else:
        analysis = {
            "id": "pairs",
            "operation": "scatter",
            "stage": "raw",
            "parameters": {"x": "signal", "y": "other", "missing_policy": "exclude"},
        }
        figure_parameters = _figure_parameters(
            x_column="x",
            y_columns=["y"],
            analysis_id="pairs",
            table_id="scatter_pairs",
        )
        analysis_id = "pairs"
    return _recipe(
        [
            {
                "id": f"{kind}_plot",
                "operation": kind,
                "stage": "raw",
                "analyses": [analysis_id],
                "parameters": figure_parameters,
            }
        ],
        [analysis],
    )


def test_strict_spec_is_resolved_in_plan_and_requires_png() -> None:
    recipe = _trace_recipe(
        _figure_parameters(
            formats=["png", "svg", "pdf"],
            title="Measured trace",
            x_limits=[0.0, 12.0],
        )
    )
    plan = plan_recipe(recipe)
    planned = plan.operations[-1]
    assert planned.name == "trace_overlay"
    assert planned.parameters["source_stages"] == ["raw"]
    assert planned.parameters["formats"] == ["png", "svg", "pdf"]
    with pytest.raises(RecipeValidationError) as caught:
        plan_recipe(_trace_recipe(_figure_parameters(formats=["svg"])))
    assert caught.value.diagnostics[0].code == "OPERATION_PARAMETERS_INVALID"


@pytest.mark.parametrize(
    ("parameters", "code"),
    [
        (_figure_parameters(source_stages=["missing"]), "STAGE_REFERENCE_UNKNOWN"),
        (_figure_parameters(y_columns=["absent"]), "COLUMN_REFERENCE_UNKNOWN"),
        (_figure_parameters(x_limits=[2.0, 1.0]), "OPERATION_PARAMETERS_INVALID"),
        (_figure_parameters(formats=["png", "gif"]), "OPERATION_PARAMETERS_INVALID"),
    ],
)
def test_plan_rejects_invalid_figure_specs(parameters: dict[str, object], code: str) -> None:
    with pytest.raises(RecipeValidationError) as caught:
        plan_recipe(_trace_recipe(parameters))
    assert caught.value.diagnostics[0].code == code


def test_unsafe_figure_id_is_rejected_by_recipe_schema() -> None:
    with pytest.raises(ValueError, match="id"):
        _recipe(
            [
                {
                    "id": "../unsafe",
                    "operation": "trace_overlay",
                    "parameters": _figure_parameters(),
                }
            ]
        )


def test_analysis_figure_references_are_validated_before_rendering() -> None:
    valid = _analysis_recipe("distribution")
    plan_recipe(valid)
    wrong = valid.model_copy(
        update={
            "figures": (
                valid.figures[0].model_copy(
                    update={
                        "parameters": {
                            **dict(valid.figures[0].parameters),
                            "table_id": "scatter_pairs",
                        }
                    }
                ),
            )
        }
    )
    with pytest.raises(RecipeValidationError) as caught:
        plan_recipe(wrong)
    assert caught.value.diagnostics[0].code == "FIGURE_TABLE_KIND_MISMATCH"


def test_all_formats_render_in_memory_with_signatures_and_no_write(tmp_path: Path) -> None:
    recipe = _trace_recipe(_figure_parameters(formats=["png", "svg", "pdf"]))
    before = tuple(tmp_path.iterdir())
    result = render_figures(
        recipe,
        _transforms(),
        run_analyses(recipe, _transforms(), default_registry()),
        default_registry(),
    )
    assets = {asset.format: asset for asset in result.figures[0].assets}
    assert assets["png"].data.startswith(b"\x89PNG\r\n\x1a\n")
    assert assets["pdf"].data.startswith(b"%PDF")
    ET.fromstring(assets["svg"].data)
    assert assets["png"].media_type == "image/png"
    assert assets["svg"].media_type == "image/svg+xml"
    assert assets["pdf"].media_type == "application/pdf"
    assert tuple(tmp_path.iterdir()) == before


def test_renderer_preserves_global_state_on_success_and_failure() -> None:
    before_params = copy.deepcopy(dict(matplotlib.rcParams))
    before_figures = tuple(plt.get_fignums())
    recipe = _trace_recipe()
    render_figures(
        recipe,
        _transforms(),
        run_analyses(recipe, _transforms(), default_registry()),
        default_registry(),
    )
    assert dict(matplotlib.rcParams) == before_params
    assert tuple(plt.get_fignums()) == before_figures
    missing = _trace_recipe(_figure_parameters(source_stages=["absent"]))
    with pytest.raises(FigureError):
        render_figures(
            missing,
            _transforms(),
            run_analyses(missing, _transforms(), default_registry()),
            default_registry(),
        )
    assert dict(matplotlib.rcParams) == before_params
    assert tuple(plt.get_fignums()) == before_figures


def test_overlay_semantics_include_masks_gaps_units_and_exact_segments() -> None:
    recipe = _trace_recipe(
        _figure_parameters(
            source_stages=["raw", "processed"],
            y_columns=["signal", "smooth"],
            group_columns=["group"],
        )
    )
    result = render_figures(
        recipe,
        _transforms(),
        run_analyses(recipe, _transforms(), default_registry()),
        default_registry(),
    )
    evidence = result.figures[0].evidence
    kinds = [layer["kind"] for layer in evidence.layers]
    assert {"line", "missing", "imputed", "excluded", "edge_affected", "acquisition_gap"} <= set(
        kinds
    )
    assert evidence.source_stages == (
        ("raw", "raw-lineage"),
        ("processed", "processed-lineage"),
    )
    assert evidence.units["time"] == "s"
    assert evidence.units["smooth"] == "V"
    assert evidence.mask_counts["missing"] == 1
    assert evidence.mask_counts["imputed"] == 1
    assert evidence.mask_counts["excluded"] == 1
    assert evidence.mask_counts["edge_affected"] == 2
    assert evidence.mask_counts["acquisition_gap"] >= 1
    assert all(
        3 not in layer["source_row_ids"]
        for layer in evidence.layers
        if layer["kind"] == "line" and layer["stage"] == "processed"
    )
    assert evidence.canonical_spec["kind"] == "trace_overlay"
    assert all(reference.lineage_id for reference in evidence.data_references)


@pytest.mark.parametrize("kind", ["distribution", "scatter"])
def test_analysis_figures_consume_exact_named_tables(kind: str) -> None:
    recipe = _analysis_recipe(kind)
    transforms = _transforms()
    analyses = run_analyses(recipe, transforms, default_registry())
    result = render_figures(recipe, transforms, analyses, default_registry()).figures[0]
    layer = result.evidence.layers[0]
    matching = next(
        table
        for analysis in analyses.results
        for table in analysis.tables
        if table.name == result.spec.table_id
    )
    assert layer["table_id"] == matching.name
    if kind == "distribution":
        assert layer["counts"] == tuple(row["count"] for row in matching.rows)
        assert layer["left_edges"] == tuple(row["left_edge"] for row in matching.rows)
    else:
        assert layer["x"] == tuple(row["x"] for row in matching.rows)
        assert layer["y"] == tuple(row["y"] for row in matching.rows)
        assert layer["source_row_ids"] == tuple(row["source_row_id"] for row in matching.rows)
    assert result.evidence.data_references[0].analysis_id == result.spec.analysis_id
    assert result.evidence.effective_sample_count == analyses.results[0].effective_n
