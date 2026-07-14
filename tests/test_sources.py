from __future__ import annotations

import hashlib
from pathlib import Path

import pandas as pd
import pytest

from labrecipe.data.sources import load_source
from labrecipe.errors import SourceFormatError, SourceNotFoundError
from labrecipe.recipe.models import ParserConfig, SourceConfig

FIXTURES = Path(__file__).parent / "fixtures"


def source(
    path: str,
    format: str = "csv",
    *,
    parser: ParserConfig | None = None,
) -> SourceConfig:
    return SourceConfig.model_validate(
        {"path": path, "format": format, "parser": (parser or ParserConfig()).model_dump()}
    )


def test_csv_is_hashed_before_parse_and_never_modified() -> None:
    path = FIXTURES / "clean.csv"
    content = path.read_bytes()
    before = path.stat()

    loaded = load_source(source("clean.csv"), path)

    after = path.stat()
    assert loaded.source_facts.sha256 == hashlib.sha256(content).hexdigest()
    assert loaded.source_facts.byte_size == len(content)
    assert path.read_bytes() == content
    assert after.st_mtime_ns == before.st_mtime_ns
    assert loaded.source_rows == (2, 3, 4)
    assert loaded.frame["sample"].tolist() == [1, 2, 3]


def test_tsv_defaults_to_tab_and_records_every_parser_fact() -> None:
    parser = ParserConfig(dtypes={"sample": "string"})
    loaded = load_source(source("clean.tsv", "tsv", parser=parser), FIXTURES / "clean.tsv")

    assert loaded.frame["sample"].tolist() == ["001", "002", "003"]
    assert loaded.parser_facts.as_record() == {
        "format": "tsv",
        "encoding": "utf-8",
        "delimiter": "\t",
        "header": 0,
        "decimal": ".",
        "thousands": None,
        "na_values": [],
        "keep_default_na": False,
        "quoting": 0,
        "date_policy": "none",
        "date_columns": [],
        "engine": "python",
        "dtypes": {"sample": "string"},
    }


def test_bom_non_ascii_header_custom_na_and_iso_date(tmp_path: Path) -> None:
    path = tmp_path / "unicode.csv"
    path.write_bytes(
        "날짜,전류,표본\n2026-01-01,1.0,NA\n2026-01-02,MISSING,01\n".encode("utf-8-sig")
    )
    parser = ParserConfig(
        encoding="utf-8-sig",
        na_values=("MISSING",),
        keep_default_na=False,
        date_policy="iso8601",
        date_columns=("날짜",),
        dtypes={"표본": "string"},
    )

    loaded = load_source(source("unicode.csv", parser=parser), path)

    assert str(loaded.frame["날짜"].dtype).startswith("datetime64")
    assert pd.isna(loaded.frame.loc[1, "전류"])
    assert loaded.frame.loc[0, "표본"] == "NA"


def test_decimal_thousands_and_leading_zero_string_are_explicit(tmp_path: Path) -> None:
    path = tmp_path / "decimal.csv"
    path.write_text('id;value\n001;"1.234,5"\n', encoding="utf-8")
    parser = ParserConfig(
        delimiter=";",
        decimal=",",
        thousands=".",
        dtypes={"id": "string", "value": "float"},
    )

    loaded = load_source(source("decimal.csv", parser=parser), path)

    assert loaded.frame.loc[0, "id"] == "001"
    assert loaded.frame.loc[0, "value"] == pytest.approx(1234.5)


def test_defensive_frame_access_cannot_mutate_loaded_data() -> None:
    loaded = load_source(source("clean.csv"), FIXTURES / "clean.csv")
    changed = loaded.frame
    changed.loc[0, "current"] = 999

    assert loaded.frame.loc[0, "current"] == 1.0


def test_duplicate_headers_fail_before_pandas_mangling(tmp_path: Path) -> None:
    path = tmp_path / "duplicate.csv"
    path.write_text("time,signal,signal\n0,1,2\n", encoding="utf-8")

    with pytest.raises(SourceFormatError) as caught:
        load_source(source("duplicate.csv"), path)

    assert caught.value.diagnostics[0].code == "SOURCE_HEADER_DUPLICATE"
    assert caught.value.diagnostics[0].details["headers"] == ("signal",)


def test_missing_directory_format_and_output_alias_fail_explicitly(tmp_path: Path) -> None:
    with pytest.raises(SourceNotFoundError):
        load_source(source("missing.csv"), tmp_path / "missing.csv")
    with pytest.raises(SourceFormatError, match="regular file"):
        load_source(source("folder.csv"), tmp_path)
    with pytest.raises(SourceFormatError, match="suffix"):
        load_source(source("clean.csv"), FIXTURES / "clean.tsv")
    with pytest.raises(SourceFormatError, match="different"):
        load_source(source("clean.csv"), FIXTURES / "clean.csv", output_path=FIXTURES / "clean.csv")


def test_blank_line_locations_report_actual_physical_lines() -> None:
    loaded = load_source(
        source("blank-lines.csv", parser=ParserConfig(na_values=("",))),
        FIXTURES / "blank-lines.csv",
    )

    assert loaded.source_rows == (2, 4)
    assert [location.as_record() for location in loaded.source_locations] == [
        {"logical_record": 1, "physical_start_line": 2, "physical_end_line": 2},
        {"logical_record": 2, "physical_start_line": 4, "physical_end_line": 4},
    ]


def test_multiline_record_locations_include_start_and_end_lines() -> None:
    loaded = load_source(
        source("multiline.csv", parser=ParserConfig(na_values=("",))),
        FIXTURES / "multiline.csv",
    )

    assert loaded.frame.loc[0, "note"] == "first\ncontinued"
    assert [location.as_record() for location in loaded.source_locations] == [
        {"logical_record": 1, "physical_start_line": 2, "physical_end_line": 3},
        {"logical_record": 2, "physical_start_line": 4, "physical_end_line": 4},
    ]


def test_scanner_parser_disagreement_fails_instead_of_guessing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    original = pd.read_csv

    def missing_row(*args, **kwargs):
        return original(*args, **kwargs).iloc[:-1]

    monkeypatch.setattr(pd, "read_csv", missing_row)
    with pytest.raises(SourceFormatError) as caught:
        load_source(source("clean.csv"), FIXTURES / "clean.csv")

    assert caught.value.diagnostics[0].code == "SOURCE_LOCATION_MISMATCH"
