from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from labrecipe.data.inspect import inspect_dataset
from labrecipe.data.sources import load_source
from labrecipe.data.validate import validate_columns
from labrecipe.diagnostics import DiagnosticSeverity
from labrecipe.recipe.models import ColumnSpec, ParserConfig, SourceConfig, ValidationPolicy

FIXTURES = Path(__file__).parent / "fixtures"


def load_validated(
    fixture: str,
    declared: tuple[dict[str, object], ...],
    *,
    parser: ParserConfig | None = None,
):
    source = SourceConfig(
        path=fixture,
        format="csv",
        parser=parser or ParserConfig(),
    )
    loaded = load_source(source, FIXTURES / fixture)
    columns = tuple(ColumnSpec.model_validate(item) for item in declared)
    return validate_columns(loaded, columns)


def test_dirty_inspection_reports_exact_codes_counts_and_is_non_mutating() -> None:
    dataset = load_validated(
        "dirty.csv",
        (
            {"name": "time", "role": "axis", "unit": "s"},
            {"name": "signal", "role": "signal", "unit": "V"},
            {"name": "group", "role": "group", "unitless": True},
        ),
        parser=ParserConfig(na_values=("",)),
    )
    before = dataset.frame

    report = inspect_dataset(dataset)

    pd.testing.assert_frame_equal(dataset.frame, before)
    by_code = {diagnostic.code: diagnostic for diagnostic in report.diagnostics}
    assert report.shape == (7, 3)
    assert by_code["COLUMN_MISSING_VALUES"].count == 1
    assert by_code["COLUMN_MISSING_VALUES"].location == "columns.signal"
    assert by_code["COLUMN_NONFINITE_VALUES"].count == 1
    assert by_code["ROW_DUPLICATE"].count == 2
    assert "AXIS_DUPLICATE" in by_code
    assert "AXIS_NON_MONOTONIC" in by_code
    assert report.as_record()["shape"] == [7, 3]


def test_group_sampling_preserves_first_seen_and_missing_group_keys() -> None:
    dataset = load_validated(
        "grouped.csv",
        (
            {"name": "time", "role": "axis", "unit": "s"},
            {"name": "signal", "role": "signal", "unit": "V"},
            {"name": "group", "role": "group", "unitless": True},
            {"name": "replicate", "role": "replicate", "unitless": True},
        ),
        parser=ParserConfig(na_values=("",)),
    )

    report = inspect_dataset(dataset, ValidationPolicy(gap_factor=3.0))

    assert report.group_cardinality == (("group", 3),)
    assert [dict(item.group)["group"] for item in report.sampling] == ["B", "<missing>", "A"]
    assert [item.count for item in report.sampling] == [3, 1, 3]
    assert report.sampling[0].median_interval == 1.0
    assert report.sampling[0].interval_unit == "s"
    assert report.sampling[2].gap_count == 0
    assert any(item.code == "OBSERVATIONS_INSUFFICIENT" for item in report.diagnostics)


def test_warning_promotion_changes_only_selected_codes() -> None:
    dataset = load_validated(
        "dirty.csv",
        (
            {"name": "time", "role": "axis", "unit": "s"},
            {"name": "signal", "role": "signal", "unit": "V"},
            {"name": "group", "role": "group", "unitless": True},
        ),
        parser=ParserConfig(na_values=("",)),
    )

    report = inspect_dataset(
        dataset,
        ValidationPolicy(promote_warnings=("AXIS_DUPLICATE",)),
    )

    duplicates = [item for item in report.diagnostics if item.code == "AXIS_DUPLICATE"]
    others = [item for item in report.diagnostics if item.code != "AXIS_DUPLICATE"]
    assert duplicates and all(item.severity is DiagnosticSeverity.ERROR for item in duplicates)
    assert all(item.severity is DiagnosticSeverity.WARNING for item in others)


@pytest.mark.parametrize(
    ("second_timestamp", "expected_interval"),
    [
        ("2026-01-01T00:00:01", 1.0),
        ("2026-01-01T00:00:00.001", 0.001),
    ],
)
def test_datetime_sampling_reports_true_seconds(
    tmp_path: Path, second_timestamp: str, expected_interval: float
) -> None:
    path = tmp_path / "datetime.csv"
    path.write_text(
        f"time,signal\n2026-01-01T00:00:00,1\n{second_timestamp},2\n",
        encoding="utf-8",
    )
    source = SourceConfig(
        path=path.name,
        format="csv",
        parser=ParserConfig(date_policy="iso8601", date_columns=("time",)),
    )
    loaded = load_source(source, path)
    dataset = validate_columns(
        loaded,
        (
            ColumnSpec(name="time", role="axis", unit="s"),
            ColumnSpec(name="signal", role="signal", unit="V"),
        ),
    )

    facts = inspect_dataset(dataset).sampling[0]

    assert facts.median_interval == pytest.approx(expected_interval)
    assert facts.interval_unit == "s"


def test_blank_and_multiline_diagnostics_retain_exact_record_locations() -> None:
    blank = load_validated(
        "blank-lines.csv",
        (
            {"name": "time", "role": "axis", "unit": "s"},
            {"name": "signal", "role": "signal", "unit": "V"},
        ),
        parser=ParserConfig(na_values=("",)),
    )
    multiline = load_validated(
        "multiline.csv",
        (
            {"name": "time", "role": "axis", "unit": "s"},
            {"name": "signal", "role": "signal", "unit": "V"},
            {"name": "note", "role": "metadata", "unitless": True},
        ),
        parser=ParserConfig(na_values=("",)),
    )

    for dataset in (blank, multiline):
        missing = next(
            item
            for item in inspect_dataset(dataset).diagnostics
            if item.code == "COLUMN_MISSING_VALUES"
        )
        assert missing.as_record()["details"]["source_locations"] == [
            {
                "logical_record": 2,
                "physical_start_line": 4,
                "physical_end_line": 4,
            }
        ]


def test_group_axis_diagnostics_include_exact_affected_locations() -> None:
    dataset = load_validated(
        "dirty.csv",
        (
            {"name": "time", "role": "axis", "unit": "s"},
            {"name": "signal", "role": "signal", "unit": "V"},
            {"name": "group", "role": "group", "unitless": True},
        ),
        parser=ParserConfig(na_values=("",)),
    )

    report = inspect_dataset(dataset, ValidationPolicy(gap_factor=1.05))
    diagnostics = {(item.code, item.location): item.as_record() for item in report.diagnostics}

    duplicate_a = diagnostics[("AXIS_DUPLICATE", "groups.group=A.time")]
    duplicate_b = diagnostics[("AXIS_DUPLICATE", "groups.group=B.time")]
    reset_b = diagnostics[("AXIS_NON_MONOTONIC", "groups.group=B.time")]
    irregular_b = diagnostics[("AXIS_IRREGULAR_SAMPLING", "groups.group=B.time")]
    gap_b = diagnostics[("AXIS_GAP", "groups.group=B.time")]
    assert duplicate_a["details"]["source_locations"] == [
        {"logical_record": 2, "physical_start_line": 3, "physical_end_line": 3},
        {"logical_record": 3, "physical_start_line": 4, "physical_end_line": 4},
    ]
    assert duplicate_b["details"]["source_locations"] == [
        {"logical_record": 6, "physical_start_line": 7, "physical_end_line": 7},
        {"logical_record": 7, "physical_start_line": 8, "physical_end_line": 8},
    ]
    assert reset_b["details"]["source_locations"] == [
        {"logical_record": 6, "physical_start_line": 7, "physical_end_line": 7}
    ]
    assert irregular_b["details"]["source_locations"] == [
        {"logical_record": 5, "physical_start_line": 6, "physical_end_line": 6},
        {"logical_record": 6, "physical_start_line": 7, "physical_end_line": 7},
    ]
    assert gap_b["details"]["source_locations"] == [
        {"logical_record": 5, "physical_start_line": 6, "physical_end_line": 6}
    ]
