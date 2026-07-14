from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from labrecipe.errors import RecipeValidationError
from labrecipe.plan import plan_recipe
from labrecipe.recipe.models import Recipe, XlsxSourceSpec


def xlsx_mapping(**updates: Any) -> dict[str, Any]:
    source: dict[str, Any] = {
        "path": "missing.xlsx",
        "format": "xlsx",
        "sheet": "Data",
        "range": "A1:C4",
        "header_row": 0,
        "engine": "openpyxl",
        "formula_policy": "error",
        "merged_cell_policy": "error",
    }
    source.update(updates)
    return {
        "schema_version": 1,
        "source": source,
        "columns": [
            {"name": "time", "role": "axis", "unit": "s"},
            {"name": "signal", "role": "signal", "unit": "V"},
            {"name": "sample", "role": "metadata"},
        ],
    }


def xlsx_source(**updates: Any) -> XlsxSourceSpec:
    recipe = Recipe.model_validate(xlsx_mapping(**updates))
    assert isinstance(recipe.source, XlsxSourceSpec)
    return recipe.source


def test_xlsx_schema_resolves_closed_range_and_limits() -> None:
    source = xlsx_source(range="a1:c4")

    assert source.range == "A1:C4"
    assert source.engine == "openpyxl"
    assert source.model_dump()["max_compressed_bytes"] == 67_108_864
    assert source.model_dump()["max_zip_members"] == 10_000
    assert source.model_dump()["max_uncompressed_bytes"] == 536_870_912
    assert source.model_dump()["max_sheets"] == 128
    assert source.model_dump()["max_rows"] == 200_000
    assert source.model_dump()["max_columns"] == 2_048
    assert source.model_dump()["max_cells"] == 2_000_000


@pytest.mark.parametrize(
    ("updates", "field"),
    [
        ({"sheet": 1}, "sheet"),
        ({"sheet": ["Data", "Other"]}, "sheet"),
        ({"range": "A:F"}, "range"),
        ({"range": "1:20"}, "range"),
        ({"range": "A1:"}, "range"),
        ({"range": "A1:B2,C1:D2"}, "range"),
        ({"range": "C3:A1"}, "range"),
        ({"path": "data.xls"}, "path"),
        ({"path": "data.xlsm"}, "path"),
        ({"header_row": 4}, "source"),
        ({"range": "A1:C4", "max_rows": 3}, "source"),
        ({"range": "A1:C4", "max_columns": 2}, "source"),
        ({"range": "A1:C4", "max_cells": 11}, "source"),
        ({"unknown": True}, "unknown"),
    ],
)
def test_xlsx_schema_rejects_ambiguous_range_selector_and_limit(
    updates: dict[str, Any], field: str
) -> None:
    with pytest.raises(ValidationError) as caught:
        Recipe.model_validate(xlsx_mapping(**updates))

    assert field in ".".join(str(part) for part in caught.value.errors()[0]["loc"])


def test_xlsx_extra_provider_fails_during_plan_before_source_access(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    recipe = Recipe.model_validate(xlsx_mapping())
    original = importlib.util.find_spec

    def missing_openpyxl(name: str, package: str | None = None):
        if name == "openpyxl":
            return None
        return original(name, package)

    monkeypatch.setattr("labrecipe.plan.importlib.util.find_spec", missing_openpyxl)
    assert not (tmp_path / "missing.xlsx").exists()

    with pytest.raises(RecipeValidationError) as caught:
        plan_recipe(recipe)

    diagnostic = caught.value.diagnostics[0]
    assert diagnostic.code == "SOURCE_PROVIDER_UNAVAILABLE"
    assert diagnostic.location == "source.engine"
    assert diagnostic.hint == "Install the provider with `pip install labrecipe[excel]`."


def test_excel_extra_metadata_does_not_add_core_dependencies() -> None:
    project = Path(__file__).parents[1] / "pyproject.toml"
    text = project.read_text(encoding="utf-8")

    core = text.split("dependencies = [", 1)[1].split("]", 1)[0]
    excel = text.split("excel = [", 1)[1].split("]", 1)[0]
    assert "openpyxl" not in core
    assert "defusedxml" not in core
    assert '"openpyxl>=3.1.5"' in excel
    assert '"defusedxml>=0.7.1"' in excel
