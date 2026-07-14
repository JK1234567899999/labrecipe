from __future__ import annotations

import pandas as pd
import pytest

from labrecipe.data.models import LoadedDataset, ParserFacts, SourceFacts
from labrecipe.data.validate import validate_columns
from labrecipe.errors import DataValidationError
from labrecipe.recipe.models import ColumnSpec
from labrecipe.units import parse_unit, units_compatible


def dataset(frame: pd.DataFrame) -> LoadedDataset:
    return LoadedDataset(
        frame,
        SourceFacts("test.csv", "csv", "0" * 64, 0),
        ParserFacts("csv", "utf-8", ",", 0, ".", None, (), False, 0, "none", (), "python"),
        tuple(range(2, len(frame) + 2)),
    )


def columns(*items: dict[str, object]) -> tuple[ColumnSpec, ...]:
    return tuple(ColumnSpec.model_validate(item) for item in items)


def test_derived_units_parse_and_dimensionality_not_spelling_controls_compatibility() -> None:
    assert str(parse_unit("V/s")) == "volt / second"
    assert str(parse_unit("A/m^2")) == "ampere / meter ** 2"
    assert units_compatible("V", "mV")
    assert not units_compatible("V", "s")


def test_roles_units_and_unitless_metadata_are_retained_without_value_changes() -> None:
    original = pd.DataFrame({"time": [0.0, 1.0], "signal": [1.0, 2.0], "batch": [1, 1]})
    loaded = dataset(original)
    declared = columns(
        {"name": "time", "role": "axis", "unit": "s"},
        {"name": "signal", "role": "signal", "unit": "mV", "compatible_with": "V"},
        {"name": "batch", "role": "group", "unitless": True},
    )

    validated = validate_columns(loaded, declared)

    pd.testing.assert_frame_equal(validated.frame, original)
    assert validated.column_metadata[1].unit == "mV"
    assert validated.column_metadata[2].unitless is True
    assert validated.column_metadata[2].role.value == "group"


@pytest.mark.parametrize(
    ("declarations", "code"),
    [
        (
            (
                {"name": "time", "role": "axis", "unit": "s"},
                {"name": "missing", "role": "signal", "unit": "V"},
            ),
            "COLUMN_MISSING",
        ),
        (
            (
                {"name": "time", "role": "axis", "unit": "not_a_real_unit"},
                {"name": "signal", "role": "signal", "unit": "V"},
            ),
            "UNIT_INVALID",
        ),
        (
            (
                {"name": "time", "role": "axis", "unit": "s"},
                {"name": "signal", "role": "signal", "unit": "V", "compatible_with": "s"},
            ),
            "UNIT_INCOMPATIBLE",
        ),
    ],
)
def test_missing_column_invalid_unit_and_incompatible_unit_are_structured(
    declarations: tuple[dict[str, object], ...], code: str
) -> None:
    loaded = dataset(pd.DataFrame({"time": [0.0, 1.0], "signal": [1.0, 2.0]}))

    with pytest.raises(DataValidationError) as caught:
        validate_columns(loaded, columns(*declarations))

    assert code in {diagnostic.code for diagnostic in caught.value.diagnostics}
    assert all(diagnostic.location for diagnostic in caught.value.diagnostics)


def test_undeclared_source_column_is_rejected() -> None:
    loaded = dataset(pd.DataFrame({"time": [0.0], "signal": [1.0], "extra": [3]}))
    declared = columns(
        {"name": "time", "role": "axis", "unit": "s"},
        {"name": "signal", "role": "signal", "unit": "V"},
    )

    with pytest.raises(DataValidationError) as caught:
        validate_columns(loaded, declared)

    assert caught.value.diagnostics[0].code == "COLUMN_UNDECLARED"


def test_non_numeric_signal_is_not_silently_coerced() -> None:
    loaded = dataset(pd.DataFrame({"time": [0.0, 1.0], "signal": ["1", "bad"]}))
    declared = columns(
        {"name": "time", "role": "axis", "unit": "s"},
        {"name": "signal", "role": "signal", "unit": "V"},
    )

    with pytest.raises(DataValidationError) as caught:
        validate_columns(loaded, declared)

    assert "COLUMN_NON_NUMERIC" in {item.code for item in caught.value.diagnostics}
