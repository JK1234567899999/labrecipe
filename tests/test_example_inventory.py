from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import yaml
from openpyxl import load_workbook

EXAMPLES = Path(__file__).parents[1] / "examples"
IDS = ("clean_time_series", "dirty_time_series", "grouped_sweep", "xlsx_named_range")


def load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_bytes())


def test_exact_example_inventory_and_expected_contract_shape() -> None:
    directories = tuple(sorted(path.name for path in EXAMPLES.iterdir() if path.is_dir()))
    assert directories == IDS
    manifest = load_json(EXAMPLES / "data_manifest.json")
    assert manifest["schema_version"] == 1
    assert manifest["license"] == "CC0-1.0"
    assert [item["id"] for item in manifest["datasets"]] == list(IDS)

    for item in manifest["datasets"]:
        directory = EXAMPLES / item["id"]
        source = EXAMPLES / item["path"]
        assert {path.name for path in directory.iterdir()} == {
            source.name,
            "recipe.yaml",
            "expected.json",
        }
        expected = load_json(directory / "expected.json")
        recipe = yaml.safe_load((directory / "recipe.yaml").read_bytes())
        assert expected["schema_version"] == recipe["schema_version"] == 1
        assert expected["example_id"] == item["id"]
        assert expected["required_artifacts"][-1] == "manifest.json"
        assert all("message" not in diagnostic for diagnostic in expected["diagnostics"])
        assert all(
            {"rtol", "atol", "unit", "source_stage"} <= metric.keys()
            for metric in expected["metrics"]
        )


def test_manifest_hash_size_provenance_and_license_match_committed_bytes() -> None:
    for item in load_json(EXAMPLES / "data_manifest.json")["datasets"]:
        content = (EXAMPLES / item["path"]).read_bytes()
        assert item["sha256"] == hashlib.sha256(content).hexdigest()
        assert item["byte_size"] == len(content)
        assert item["license"] == "CC0-1.0"
        assert item["provenance"] and item["scientific_intent"]


def test_analytical_and_dirty_expected_facts_are_reviewable() -> None:
    clean = load_json(EXAMPLES / "clean_time_series/expected.json")
    values = {metric["metric"]: metric for metric in clean["metrics"]}
    assert values["mean"]["value"] == 5.0 and values["mean"]["unit"] == "V"
    assert values["area"]["value"] == 20.0
    assert values["gradient"]["value"] == [2.0] * 5

    dirty = load_json(EXAMPLES / "dirty_time_series/expected.json")
    assert dirty["source_evidence"] == {
        "missing_source_row_ids": [5],
        "positive_infinity_source_row_ids": [6],
        "duplicate_source_row_ids": [5, 7],
        "duplicate_excluded_source_row_ids": [7],
        "nonmonotonic_source_row_ids": [5],
        "gap_right_source_row_ids": [8],
    }
    assert {mask["kind"] for mask in dirty["masks"]} == {
        "missing",
        "nonfinite",
        "excluded",
        "imputed",
    }


def test_group_and_bounded_workbook_metadata_are_exact() -> None:
    grouped = load_json(EXAMPLES / "grouped_sweep/expected.json")
    assert grouped["groups"]["groups"] == ["D1", "D2"]
    assert grouped["groups"]["experimental_units"] == 4
    slopes = [
        metric["value"][0]
        for metric in grouped["metrics"]
        if metric["metric"] == "gradient"
    ]
    assert slopes == [1.0, 2.0, 3.0, 4.0]

    recipe = yaml.safe_load((EXAMPLES / "xlsx_named_range/recipe.yaml").read_bytes())
    expected = load_json(EXAMPLES / "xlsx_named_range/expected.json")
    assert recipe["source"]["sheet"] == "SweepData"
    assert recipe["source"]["range"] == "A1:D13"
    assert expected["parser"] == {
        "engine": "openpyxl",
        "sheet": "SweepData",
        "range": "A1:D13",
        "workbook_rows": 13,
        "workbook_columns": 4,
        "selected_rows": 13,
        "selected_columns": 4,
        "selected_cells": 52,
        "formula_policy": "error",
        "merged_cell_policy": "error",
    }
    workbook = load_workbook(EXAMPLES / "xlsx_named_range/data.xlsx", read_only=True)
    try:
        assert workbook.sheetnames == ["SweepData", "Notes"]
        assert workbook["SweepData"].sheet_state == "visible"
        assert workbook["SweepData"].max_row == 13
        assert workbook["SweepData"].max_column == 4
        assert workbook["Notes"].sheet_state == "visible"
    finally:
        workbook.close()
