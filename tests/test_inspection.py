from __future__ import annotations

from pathlib import Path

import pandas as pd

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
