from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import yaml
from click.testing import CliRunner
from openpyxl import Workbook
from test_engine_modes import SOURCE

from labrecipe import run_recipe
from labrecipe.cli import main


def manifest(path: Path) -> dict[str, Any]:
    return json.loads((path / "manifest.json").read_bytes())


def assert_equivalent(api_target: Path, cli_target: Path) -> None:
    api = manifest(api_target)
    cli = manifest(cli_target)
    assert api["identity"] == cli["identity"]
    assert api["resolved_plan"] == cli["resolved_plan"]
    assert api["source"] == cli["source"]
    assert api["steps"] == cli["steps"]
    assert api["artifacts"] == cli["artifacts"]
    assert api["diagnostics"] == cli["diagnostics"]
    assert api["environment"] == cli["environment"]
    assert api["observed_utc"] != cli["observed_utc"] or api == cli


def invoke_cli(recipe: Path, target: Path) -> dict[str, Any]:
    result = CliRunner().invoke(
        main,
        ["run", str(recipe), "--output", str(target), "--format", "json"],
    )
    assert result.exit_code == 0, result.output
    return json.loads(result.output)


def test_csv_api_and_cli_have_identical_science_inventory_and_provenance(
    tmp_path: Path,
) -> None:
    recipe = tmp_path / "recipe.yaml"
    recipe.write_bytes(
        (Path(__file__).parent / "fixtures/recipe-complete.yaml").read_bytes()
    )
    (tmp_path / "experiment.csv").write_bytes(SOURCE)
    api_target = tmp_path / "api"
    cli_target = tmp_path / "cli"

    api_result = run_recipe(recipe, api_target)
    cli_result = invoke_cli(recipe, cli_target)

    assert cli_result["run_id"] == api_result.manifest.identity.run_id
    assert_equivalent(api_target, cli_target)
    assert [item["path"] for item in manifest(api_target)["artifacts"]] == [
        item["path"] for item in manifest(cli_target)["artifacts"]
    ]


def write_xlsx(path: Path) -> None:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Data"
    sheet.append(["time", "signal"])
    sheet.append([0.0, 1.0])
    sheet.append([1.0, 2.0])
    sheet.append([2.0, 3.0])
    workbook.save(path)
    workbook.close()


def test_bounded_xlsx_api_and_cli_have_identical_workbook_facts_and_bundle(
    tmp_path: Path,
) -> None:
    workbook = tmp_path / "experiment.xlsx"
    write_xlsx(workbook)
    mapping = {
        "schema_version": 1,
        "source": {
            "path": workbook.name,
            "format": "xlsx",
            "sheet": "Data",
            "range": "A1:B4",
            "header_row": 0,
            "engine": "openpyxl",
            "formula_policy": "error",
            "merged_cell_policy": "error",
        },
        "columns": [
            {"name": "time", "role": "axis", "unit": "s"},
            {"name": "signal", "role": "signal", "unit": "V"},
        ],
        "outputs": {"stage_selection": ["raw"]},
    }
    recipe = tmp_path / "xlsx-recipe.yaml"
    recipe.write_text(yaml.safe_dump(mapping, sort_keys=False), encoding="utf-8")
    api_target = tmp_path / "xlsx-api"
    cli_target = tmp_path / "xlsx-cli"

    api_result = run_recipe(recipe, api_target)
    cli_result = invoke_cli(recipe, cli_target)

    assert cli_result["run_id"] == api_result.manifest.identity.run_id
    assert_equivalent(api_target, cli_target)
    parser = manifest(api_target)["source"]["parser"]
    assert parser["sheet"] == "Data"
    assert parser["range"] == "A1:B4"
    assert parser["engine"] == "openpyxl"
