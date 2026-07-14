from __future__ import annotations

import json
from dataclasses import replace
from io import BytesIO
from pathlib import Path

import pandas as pd
import pytest
import yaml

from labrecipe import analyze_source
from labrecipe.bundle import assemble_bundle
from labrecipe.errors import InventoryError


def scientific_result(tmp_path: Path):
    (tmp_path / "data.csv").write_text("time,signal\n0,0\n1,1\n2,2\n3,3\n", encoding="utf-8")
    recipe = {
        "schema_version": 1,
        "source": {"path": "data.csv", "format": "csv"},
        "columns": [
            {"name": "time", "role": "axis", "unit": "s"},
            {"name": "signal", "role": "signal", "unit": "V"},
        ],
        "analyses": [
            {
                "id": "dist",
                "operation": "distribution",
                "stage": "raw",
                "parameters": {
                    "variables": ["signal"],
                    "missing_policy": "error",
                    "bins": None,
                    "bin_edges": [0.0, 1.0, 2.0, 3.0, 4.0],
                },
            }
        ],
        "figures": [
            {
                "id": "dist_plot",
                "operation": "distribution",
                "stage": "raw",
                "analyses": ["dist"],
                "parameters": {
                    "source_stages": ["raw"],
                    "x_column": "left_edge",
                    "y_columns": ["count"],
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
                    "analysis_id": "dist",
                    "table_id": "distribution_bins",
                },
            }
        ],
        "outputs": {"stage_selection": ["raw"], "figure_formats": ["png"]},
    }
    return analyze_source(
        yaml.safe_dump(recipe, sort_keys=False).encode(), recipe_directory=tmp_path
    )


def test_bundle_has_exact_ordered_inventory_and_evidence(tmp_path: Path) -> None:
    result = scientific_result(tmp_path)
    before = sorted(path.relative_to(tmp_path) for path in tmp_path.rglob("*"))

    bundle = assemble_bundle(result)

    assert bundle.paths == (
        "recipe.source.yaml",
        "recipe.resolved.json",
        "data/stages/raw.csv",
        "data/stages/raw.schema.json",
        "tables/metrics.csv",
        "tables/metrics.json",
        "tables/dist--distribution_bins.csv",
        "figures/dist_plot.png",
        "reports/quality.md",
        "reports/diagnostics.json",
    )
    assert sorted(path.relative_to(tmp_path) for path in tmp_path.rglob("*")) == before
    payloads = bundle.payloads
    assert pd.read_csv(BytesIO(payloads["data/stages/raw.csv"])).columns.tolist() == [
        "time",
        "signal",
    ]
    schema = json.loads(payloads["data/stages/raw.schema.json"])
    assert schema["source_row_ids"] == [1, 2, 3, 4]
    assert [(item["name"], item["unit"]) for item in schema["columns"]] == [
        ("time", "s"),
        ("signal", "V"),
    ]
    assert schema["masks"]["nan"] == {
        "signal": [False] * 4,
        "time": [False] * 4,
    }
    metrics = json.loads(payloads["tables/metrics.json"])["records"]
    assert (
        metrics
        and {
            "source_stage",
            "source_lineage_id",
            "columns",
            "units",
            "effective_n",
            "assumptions",
            "diagnostic_codes",
            "source_row_ids",
        }
        <= metrics[0].keys()
    )
    figure = result.figures.figures[0]
    assert payloads["figures/dist_plot.png"] == figure.assets[0].data
    figure_spec = next(item for item in bundle.specs if item.kind == "figure")
    assert figure_spec.evidence["plot"] == figure.evidence.as_record()
    assert figure_spec.source_references[0].raw_sha256 == result.source_facts.sha256


def test_bundle_rejects_result_plan_or_lineage_mismatch(tmp_path: Path) -> None:
    result = scientific_result(tmp_path)
    missing = replace(result, analyses=replace(result.analyses, results=()))
    with pytest.raises(InventoryError, match="resolved plan"):
        assemble_bundle(missing)

    analysis = replace(result.analyses.results[0])
    object.__setattr__(analysis, "source_lineage_id", "not-the-stage-lineage")
    mismatched = replace(result, analyses=replace(result.analyses, results=(analysis,)))
    with pytest.raises(InventoryError, match="lineage"):
        assemble_bundle(mismatched)


def test_bundle_rejects_unsafe_and_colliding_table_ids(tmp_path: Path) -> None:
    result = scientific_result(tmp_path)
    analysis = result.analyses.results[0]
    table = analysis.tables[0]

    unsafe = replace(analysis, tables=(replace(table, name="../escape"),))
    with pytest.raises(InventoryError, match="not safe"):
        assemble_bundle(replace(result, analyses=replace(result.analyses, results=(unsafe,))))

    colliding = replace(
        analysis,
        tables=(table, replace(table, name=table.name.upper())),
    )
    with pytest.raises(InventoryError, match="collide"):
        assemble_bundle(replace(result, analyses=replace(result.analyses, results=(colliding,))))


def test_bundle_rejects_missing_figure_asset(tmp_path: Path) -> None:
    result = scientific_result(tmp_path)
    figure = replace(result.figures.figures[0], assets=())
    bad = replace(result, figures=replace(result.figures, figures=(figure,)))
    with pytest.raises(InventoryError, match="formats"):
        assemble_bundle(bad)


def test_grouped_analysis_tables_receive_stable_result_suffixes(tmp_path: Path) -> None:
    result = scientific_result(tmp_path)
    analysis = result.analyses.results[0]
    grouped = replace(
        result,
        analyses=replace(
            result.analyses,
            results=(
                replace(analysis, group_key=(("device", "D1"),)),
                replace(analysis, group_key=(("device", "D2"),)),
            ),
        ),
    )

    bundle = assemble_bundle(grouped)

    assert [path for path in bundle.paths if "distribution_bins" in path] == [
        "tables/dist--distribution_bins--result-0001.csv",
        "tables/dist--distribution_bins--result-0002.csv",
    ]
