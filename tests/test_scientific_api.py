from __future__ import annotations

import hashlib
from pathlib import Path

import pytest
import yaml

import labrecipe
from labrecipe import RecipeValidationError, ScientificRunResult, analyze_source
from labrecipe.analyses.runner import AnalysisError


def _mapping(source_name: str = "experiment.csv") -> dict[str, object]:
    figure_parameters = {
        "source_stages": ["raw", "smoothed"],
        "x_column": "time",
        "y_columns": ["signal", "smooth"],
        "group_columns": ["group"],
        "replicate_columns": [],
        "width_inches": 5.0,
        "height_inches": 3.0,
        "dpi": 100,
        "formats": ["png", "svg"],
        "title": "Raw and smoothed signal",
        "x_label": None,
        "y_label": None,
        "x_limits": None,
        "y_limits": None,
        "style": "labrecipe",
        "analysis_id": None,
        "table_id": None,
    }
    return {
        "schema_version": 1,
        "source": {
            "path": source_name,
            "format": "csv",
            "parser": {"dtypes": {"group": "string"}},
        },
        "columns": [
            {"name": "time", "role": "axis", "unit": "s"},
            {"name": "signal", "role": "signal", "unit": "V"},
            {"name": "other", "role": "signal", "unit": "A"},
            {"name": "group", "role": "group", "unitless": True},
        ],
        "transforms": [
            {
                "id": "smooth_signal",
                "operation": "smooth.rolling",
                "input_stage": "raw",
                "output_stage": "smoothed",
                "parameters": {
                    "input_column": "signal",
                    "output_column": "smooth",
                    "method": "mean",
                    "window_samples": 3,
                    "center": True,
                    "min_periods": 1,
                    "edge_policy": "partial",
                    "nan_policy": "error",
                },
            }
        ],
        "analyses": [
            {
                "id": "group_summary",
                "operation": "summary",
                "stage": "smoothed",
                "parameters": {
                    "signals": ["smooth"],
                    "axis": "time",
                    "metrics": ["mean", "area"],
                    "quantiles": [],
                    "quantile_method": "linear",
                    "mad_scale": "raw",
                    "missing_policy": "error",
                    "gap_policy": "segment",
                    "group_columns": ["group"],
                    "replicate_columns": [],
                    "aggregation": "rows",
                    "replicate_reducer": None,
                    "group_dispersion": None,
                },
            },
            {
                "id": "selected_correlation",
                "operation": "correlation",
                "stage": "raw",
                "parameters": {
                    "pairs": [{"x": "signal", "y": "other"}],
                    "method": "spearman",
                    "alternative": "two-sided",
                    "missing_policy": "error",
                    "comparison_family": "preplanned",
                    "planned_comparisons": 1,
                    "correction": "none",
                },
            },
            {
                "id": "outlier_candidates",
                "operation": "robust_outlier",
                "stage": "raw",
                "parameters": {
                    "signal": "signal",
                    "threshold": 10.0,
                    "missing_policy": "error",
                },
            },
            {
                "id": "change_candidates",
                "operation": "robust_change_candidate",
                "stage": "raw",
                "parameters": {
                    "signal": "signal",
                    "axis": "time",
                    "threshold": 1.0,
                    "min_segment_size": 2,
                    "missing_policy": "error",
                },
            },
        ],
        "figures": [
            {
                "id": "trace_comparison",
                "operation": "trace_overlay",
                "stage": "smoothed",
                "columns": ["time", "smooth"],
                "parameters": figure_parameters,
            }
        ],
        "outputs": {"directory": "must-not-be-created"},
    }


def _write_fixture(tmp_path: Path) -> tuple[bytes, bytes]:
    source = (
        b"time,signal,other,group\n0,0,12,A\n1,1,11,A\n2,2,10,A\n3,10,3,A\n4,11,2,A\n5,12,1,A\n"
    )
    (tmp_path / "experiment.csv").write_bytes(source)
    recipe = yaml.safe_dump(_mapping(), sort_keys=False).encode()
    return source, recipe


def test_analyze_source_returns_complete_traced_in_memory_result(tmp_path: Path) -> None:
    source, recipe = _write_fixture(tmp_path)
    result = analyze_source(recipe, recipe_directory=tmp_path)

    assert isinstance(result, ScientificRunResult)
    assert result.source_facts.sha256 == hashlib.sha256(source).hexdigest()
    assert result.submitted_recipe_hash == hashlib.sha256(recipe).hexdigest()
    assert result.resolved_recipe_hash == result.plan.resolved_hash
    assert result.canonical_recipe == result.plan.canonical_json
    assert '"providers"' in result.canonical_recipe
    assert result.transforms.stages.names == ("raw", "smoothed")
    assert (
        result.transforms.stages["raw"].lineage_id == result.transforms.records[0].input_lineage_id
    )
    assert (
        result.transforms.stages["smoothed"].lineage_id
        == result.transforms.records[0].output_lineage_id
    )
    assert {item.analysis_id for item in result.analyses.results} == {
        "group_summary",
        "selected_correlation",
        "outlier_candidates",
        "change_candidates",
    }
    assert all(item.source_lineage_id for item in result.analyses.results)
    figure = result.figures.figures[0]
    assert figure.spec.id == "trace_comparison"
    assert figure.evidence.source_stages == (
        ("raw", result.transforms.stages["raw"].lineage_id),
        ("smoothed", result.transforms.stages["smoothed"].lineage_id),
    )
    assert figure.evidence.units["time"] == "s"
    assert figure.evidence.units["smooth"] == "V"
    assert {asset.format for asset in figure.assets} == {"png", "svg"}
    assert result.submitted_recipe_bytes == recipe
    assert (tmp_path / "experiment.csv").read_bytes() == source
    assert not (tmp_path / "must-not-be-created").exists()


def test_unknown_figure_analysis_fails_before_source_access(tmp_path: Path) -> None:
    mapping = _mapping("missing.csv")
    mapping["figures"] = [
        {
            "id": "bad_distribution",
            "operation": "distribution",
            "stage": "raw",
            "parameters": {
                **_mapping()["figures"][0]["parameters"],  # type: ignore[index]
                "source_stages": ["raw"],
                "x_column": "left_edge",
                "y_columns": ["count"],
                "analysis_id": "absent",
                "table_id": "distribution_bins",
            },
        }
    ]
    recipe = yaml.safe_dump(mapping, sort_keys=False).encode()
    with pytest.raises(RecipeValidationError) as caught:
        analyze_source(recipe, recipe_directory=tmp_path)
    assert caught.value.diagnostics[0].code == "FIGURE_ANALYSIS_UNKNOWN"
    assert not (tmp_path / "missing.csv").exists()


def test_scientific_failure_is_typed_and_returns_no_partial_success(tmp_path: Path) -> None:
    _, recipe = _write_fixture(tmp_path)
    mapping = yaml.safe_load(recipe)
    mapping["analyses"][2]["parameters"]["signal"] = "constant"
    mapping["columns"].append({"name": "constant", "role": "signal", "unit": "V"})
    source_path = tmp_path / "experiment.csv"
    source_path.write_text(
        "time,signal,other,group,constant\n"
        "0,0,12,A,1\n1,1,11,A,1\n2,2,10,A,1\n"
        "3,10,3,A,1\n4,11,2,A,1\n5,12,1,A,1\n",
        encoding="utf-8",
    )
    with pytest.raises(AnalysisError) as caught:
        analyze_source(yaml.safe_dump(mapping, sort_keys=False).encode(), recipe_directory=tmp_path)
    assert caught.value.diagnostics[0].code == "CANDIDATE_OUTLIER_ZERO_MAD"


def test_phase_three_public_api_exports_stable_results_without_matplotlib_objects() -> None:
    for name in (
        "analyze_source",
        "ScientificRunResult",
        "AnalysisRunResult",
        "FigureRunResult",
        "RenderedFigure",
        "PlotEvidence",
    ):
        assert name in labrecipe.__all__
        assert getattr(labrecipe, name) is not None
    assert "Figure" not in labrecipe.__all__
