from __future__ import annotations

import hashlib
import importlib.util
import io
import zipfile
from pathlib import Path
from typing import Any

import pandas as pd
import pytest
from openpyxl import Workbook
from pydantic import ValidationError

from labrecipe.data.inspect import inspect_dataset
from labrecipe.data.sources import load_source
from labrecipe.data.validate import validate_columns
from labrecipe.errors import RecipeValidationError, SourceFormatError
from labrecipe.plan import plan_recipe
from labrecipe.recipe.models import ColumnSpec, Recipe, ValidationPolicy, XlsxSourceSpec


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


def write_workbook(path: Path) -> bytes:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Data"
    sheet.append(["time", "signal", "sample"])
    sheet.append([0.0, 1.0, "a"])
    sheet.append([1.0, 2.0, "b"])
    sheet.append([2.0, 3.0, "c"])
    ignored = workbook.create_sheet("Ignored")
    ignored.append(["time", "signal", "sample"])
    ignored.append([999.0, 999.0, "wrong"])
    workbook.save(path)
    workbook.close()
    return path.read_bytes()


def replace_member(content: bytes, name: str, transform) -> bytes:
    source = zipfile.ZipFile(io.BytesIO(content), "r")
    output = io.BytesIO()
    with source, zipfile.ZipFile(output, "w") as target:
        for info in source.infolist():
            value = source.read(info.filename)
            target.writestr(info, transform(value) if info.filename == name else value)
    return output.getvalue()


def error_code(source: XlsxSourceSpec, path: Path) -> str:
    with pytest.raises(SourceFormatError) as caught:
        load_source(source, path)
    return caught.value.diagnostics[0].code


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


def test_xlsx_clean_named_range_hash_locations_and_parser_facts(tmp_path: Path) -> None:
    path = tmp_path / "experiment.xlsx"
    content = write_workbook(path)
    before = path.stat()

    loaded = load_source(xlsx_source(path=path.name), path)

    assert loaded.frame.to_dict("list") == {
        "time": [0, 1, 2],
        "signal": [1, 2, 3],
        "sample": ["a", "b", "c"],
    }
    assert 999 not in loaded.frame["time"].tolist()
    assert loaded.source_facts.sha256 == hashlib.sha256(content).hexdigest()
    assert loaded.source_facts.byte_size == len(content)
    assert path.read_bytes() == content
    assert path.stat().st_mtime_ns == before.st_mtime_ns
    assert [item.as_record() for item in loaded.source_locations] == [
        {
            "logical_record": 1,
            "physical_start_line": 2,
            "physical_end_line": 2,
            "physical_start_cell": "A2",
            "physical_end_cell": "C2",
        },
        {
            "logical_record": 2,
            "physical_start_line": 3,
            "physical_end_line": 3,
            "physical_start_cell": "A3",
            "physical_end_cell": "C3",
        },
        {
            "logical_record": 3,
            "physical_start_line": 4,
            "physical_end_line": 4,
            "physical_start_cell": "A4",
            "physical_end_cell": "C4",
        },
    ]
    facts = loaded.parser_facts
    assert facts.sheet == "Data"
    assert facts.cell_range == "A1:C4"
    assert facts.header_row == 0
    assert facts.formula_policy == "error"
    assert facts.merged_cell_policy == "error"
    assert facts.openpyxl_version == "3.1.5"
    assert facts.defusedxml_version == "0.7.1"
    assert (facts.workbook_rows, facts.workbook_columns) == (4, 3)
    assert (facts.selected_rows, facts.selected_columns, facts.selected_cells) == (4, 3, 12)
    assert facts.findings == ()


def test_xlsx_formula_policies_never_execute_and_require_cache(tmp_path: Path) -> None:
    path = tmp_path / "formula.xlsx"
    write_workbook(path)
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Data"
    sheet.append(["time", "signal", "sample"])
    sheet.append([0, "=1+2", "a"])
    workbook.save(path)
    workbook.close()

    assert error_code(xlsx_source(path=path.name, range="A1:C2"), path) == (
        "XLSX_FORMULA_DISALLOWED"
    )
    assert error_code(
        xlsx_source(path=path.name, range="A1:C2", formula_policy="cached_value"), path
    ) == "XLSX_FORMULA_CACHE_MISSING"

    def add_cache(value: bytes) -> bytes:
        return value.replace(b"<f>1+2</f><v />", b"<f>1+2</f><v>3</v>")

    cached = replace_member(path.read_bytes(), "xl/worksheets/sheet1.xml", add_cache)
    path.write_bytes(cached)
    loaded = load_source(
        xlsx_source(path=path.name, range="A1:C2", formula_policy="cached_value"), path
    )
    assert loaded.frame.loc[0, "signal"] == 3
    assert [item.code for item in loaded.parser_facts.findings] == ["XLSX_FORMULAS_CACHED"]


def test_xlsx_merged_policies_never_propagate_anchor(tmp_path: Path) -> None:
    path = tmp_path / "merged.xlsx"
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Data"
    sheet.append(["time", "signal", "sample"])
    sheet.append([0, 1, "a"])
    sheet.append([2, None, "b"])
    sheet.merge_cells("A2:A3")
    workbook.save(path)
    workbook.close()

    assert error_code(xlsx_source(path=path.name, range="A1:C3"), path) == (
        "XLSX_MERGED_CELL_DISALLOWED"
    )
    loaded = load_source(
        xlsx_source(path=path.name, range="A1:C3", merged_cell_policy="blank"), path
    )
    assert loaded.frame.loc[0, "time"] == 0
    assert pd.isna(loaded.frame.loc[1, "time"])
    assert [item.code for item in loaded.parser_facts.findings] == [
        "XLSX_MERGED_CELLS_BLANKED"
    ]


def test_xlsx_hidden_sheet_rows_columns_and_truncation_are_diagnosed(
    tmp_path: Path,
) -> None:
    path = tmp_path / "hidden.xlsx"
    workbook = Workbook()
    visible = workbook.active
    visible.title = "Visible"
    visible.append(["x"])
    sheet = workbook.create_sheet("Data")
    sheet.append(["time", "signal", "sample"])
    sheet.append([0, 1, "a"])
    sheet.sheet_state = "hidden"
    sheet.row_dimensions[2].hidden = True
    sheet.column_dimensions["B"].hidden = True
    workbook.save(path)
    workbook.close()

    loaded = load_source(xlsx_source(path=path.name), path)

    assert [item.code for item in loaded.parser_facts.findings] == [
        "XLSX_RANGE_TRUNCATED",
        "XLSX_SHEET_HIDDEN",
        "XLSX_ROWS_HIDDEN",
        "XLSX_COLUMNS_HIDDEN",
    ]


def test_xlsx_missing_sheet_bad_zip_and_archive_limits_have_stable_codes(
    tmp_path: Path,
) -> None:
    path = tmp_path / "limits.xlsx"
    write_workbook(path)
    assert error_code(xlsx_source(path=path.name, sheet="Absent"), path) == "XLSX_SHEET_MISSING"
    assert error_code(xlsx_source(path=path.name, max_compressed_bytes=1), path) == (
        "XLSX_COMPRESSED_SIZE_LIMIT"
    )
    assert error_code(xlsx_source(path=path.name, max_zip_members=1), path) == (
        "XLSX_ZIP_MEMBER_LIMIT"
    )
    assert error_code(xlsx_source(path=path.name, max_uncompressed_bytes=1), path) == (
        "XLSX_UNCOMPRESSED_SIZE_LIMIT"
    )
    assert error_code(xlsx_source(path=path.name, max_sheets=1), path) == "XLSX_SHEET_LIMIT"
    path.write_bytes(b"not a workbook")
    assert error_code(xlsx_source(path=path.name), path) == "XLSX_ZIP_INVALID"


def test_xlsx_encrypted_member_and_worksheet_dimensions_have_stable_codes(
    tmp_path: Path,
) -> None:
    path = tmp_path / "adversarial.xlsx"
    content = bytearray(write_workbook(path))
    central = content.find(b"PK\x01\x02")
    assert central >= 0
    flags = int.from_bytes(content[central + 8 : central + 10], "little") | 0x1
    content[central + 8 : central + 10] = flags.to_bytes(2, "little")
    path.write_bytes(content)
    assert error_code(xlsx_source(path=path.name), path) == "XLSX_ZIP_ENCRYPTED"

    write_workbook(path)
    assert error_code(
        xlsx_source(path=path.name, range="A1:C2", max_rows=2, max_cells=6), path
    ) == "XLSX_WORKSHEET_DIMENSION_LIMIT"


def test_xlsx_loaded_dataset_uses_same_validation_and_inspection_path_as_csv(
    tmp_path: Path,
) -> None:
    workbook_path = tmp_path / "equivalent.xlsx"
    write_workbook(workbook_path)
    csv_path = tmp_path / "equivalent.csv"
    csv_path.write_text(
        "time,signal,sample\n0,1,a\n1,2,b\n2,3,c\n", encoding="utf-8"
    )
    columns = tuple(
        ColumnSpec.model_validate(item)
        for item in xlsx_mapping()["columns"]
    )
    xlsx_loaded = validate_columns(
        load_source(xlsx_source(path=workbook_path.name), workbook_path), columns
    )
    csv_recipe = Recipe.model_validate(
        {**xlsx_mapping(), "source": {"path": csv_path.name, "format": "csv"}}
    )
    csv_loaded = validate_columns(
        load_source(csv_recipe.source, csv_path), columns
    )

    assert xlsx_loaded.frame.equals(csv_loaded.frame)
    assert inspect_dataset(xlsx_loaded, ValidationPolicy()).as_record() == inspect_dataset(
        csv_loaded, ValidationPolicy()
    ).as_record()
