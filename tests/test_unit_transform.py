from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
from pydantic import ValidationError

from labrecipe.data.models import (
    ColumnMetadata,
    LoadedDataset,
    ParserFacts,
    SourceFacts,
    SourceLocation,
)
from labrecipe.errors import RecipeValidationError, TransformError
from labrecipe.plan import plan_recipe
from labrecipe.recipe.models import ColumnRole, Recipe
from labrecipe.registry import OperationRegistry
from labrecipe.transforms.convert import (
    UnitConvertParams,
    convert_units,
    unit_convert_descriptor,
)
from labrecipe.transforms.grouping import GroupContext
from labrecipe.transforms.runner import run_transforms


def context(row_count: int) -> GroupContext:
    row_ids = tuple(range(101, 101 + row_count))
    return GroupContext((), (), (), row_ids, {"row_count": row_count})


def metadata(
    *,
    source_unit: str | None = "mA",
    unitless: bool = False,
    dtype: str = "float64",
) -> tuple[ColumnMetadata, ...]:
    return (
        ColumnMetadata(
            "current", ColumnRole.SIGNAL, dtype, source_unit, unitless
        ),
    )


def dataset_metadata() -> tuple[ColumnMetadata, ...]:
    return (
        ColumnMetadata("time", ColumnRole.AXIS, "float64", "s", False),
        *metadata(),
    )


@pytest.mark.parametrize(
    ("source_unit", "target_unit", "values", "expected"),
    [
        ("ms", "s", [0.0, 1.0, 2500.0], [0.0, 0.001, 2.5]),
        ("mA", "A", [0.0, 1.0, 2500.0], [0.0, 0.001, 2.5]),
        ("degC", "K", [-273.15, 0.0, 100.0], [0.0, 273.15, 373.15]),
        ("V/s", "mV/ms", [0.0, 1.0, 2.5], [0.0, 1.0, 2.5]),
    ],
)
def test_explicit_compatible_conversions_are_numerically_correct(
    source_unit: str,
    target_unit: str,
    values: list[float],
    expected: list[float],
) -> None:
    frame = pd.DataFrame({"current": values})
    declared = metadata(source_unit=source_unit)
    outcome = convert_units(
        frame,
        context(len(frame)),
        UnitConvertParams(
            input_column="current",
            output_column="converted",
            source_unit=source_unit,
            target_unit=target_unit,
            overwrite=False,
        ),
        declared,
    )

    np.testing.assert_allclose(outcome.to_frame()["converted"], expected, rtol=1e-12)
    pd.testing.assert_series_equal(outcome.to_frame()["current"], frame["current"])
    assert outcome.column_metadata is not None
    assert outcome.column_metadata[0] == declared[0]
    assert outcome.column_metadata[-1].unit == target_unit
    assert outcome.source_row_ids == context(len(frame)).source_row_ids


def test_nan_and_infinity_are_preserved_and_evidenced_without_conversion() -> None:
    frame = pd.DataFrame({"current": [0.0, np.nan, np.inf, -np.inf, 1000.0]})
    original = frame.copy(deep=True)
    outcome = convert_units(
        frame,
        context(len(frame)),
        UnitConvertParams(
            input_column="current",
            output_column="amperes",
            source_unit="mA",
            target_unit="A",
            overwrite=False,
        ),
        metadata(),
    )

    np.testing.assert_allclose(
        outcome.to_frame()["amperes"],
        [0.0, np.nan, np.inf, -np.inf, 1.0],
        equal_nan=True,
    )
    pd.testing.assert_frame_equal(frame, original)
    assert [(mask.kind, mask.source_row_ids, mask.column) for mask in outcome.masks] == [
        ("missing", (102,), "amperes"),
        ("nonfinite", (103, 104), "amperes"),
    ]
    evidence = outcome.evidence[0].as_record()["values"]
    assert evidence["provider"] == "pint"
    assert evidence["provider_version"]
    assert evidence["source_unit"] == "mA"
    assert evidence["target_unit"] == "A"
    assert evidence["scale"] == pytest.approx(0.001)
    assert evidence["offset"] == pytest.approx(0.0)
    assert evidence["row_delta"] == 0
    assert evidence["missing_source_row_ids"] == [102]
    assert evidence["nonfinite_source_row_ids"] == [103, 104]


@pytest.mark.parametrize(
    ("frame", "declared", "source_unit", "target_unit", "output", "code", "column"),
    [
        (
            pd.DataFrame({"current": [1.0]}),
            metadata(),
            "mA",
            "s",
            "converted",
            "UNIT_DIMENSION_MISMATCH",
            "converted",
        ),
        (
            pd.DataFrame({"current": [1.0]}),
            metadata(),
            "A",
            "V",
            "converted",
            "UNIT_SOURCE_MISMATCH",
            "current",
        ),
        (
            pd.DataFrame({"current": [1.0]}),
            metadata(source_unit=None, unitless=True),
            "mA",
            "A",
            "converted",
            "UNIT_SOURCE_UNDECLARED",
            "current",
        ),
        (
            pd.DataFrame({"current": [1.0]}),
            metadata(),
            "mA",
            "A",
            "current",
            "UNIT_OUTPUT_COLLISION",
            "current",
        ),
        (
            pd.DataFrame({"current": pd.Series(["1"], dtype="string")}),
            metadata(dtype="string"),
            "mA",
            "A",
            "converted",
            "UNIT_COLUMN_NON_NUMERIC",
            "current",
        ),
        (
            pd.DataFrame({"current": [1.0]}),
            metadata(),
            "mA",
            "definitely_not_a_unit",
            "converted",
            "UNIT_TARGET_UNPARSEABLE",
            "converted",
        ),
    ],
)
def test_invalid_conversions_fail_with_column_located_diagnostics(
    frame: pd.DataFrame,
    declared: tuple[ColumnMetadata, ...],
    source_unit: str,
    target_unit: str,
    output: str,
    code: str,
    column: str,
) -> None:
    with pytest.raises(TransformError) as caught:
        convert_units(
            frame,
            context(len(frame)),
            UnitConvertParams(
                input_column="current",
                output_column=output,
                source_unit=source_unit,
                target_unit=target_unit,
                overwrite=False,
            ),
            declared,
        )

    diagnostic = caught.value.diagnostics[0]
    assert diagnostic.code == code
    assert diagnostic.location == f"columns.{column}"


def test_parameters_are_strict_and_overwrite_is_never_supported() -> None:
    valid = {
        "input_column": "current",
        "output_column": "amperes",
        "source_unit": "mA",
        "target_unit": "A",
        "overwrite": False,
    }
    with pytest.raises(ValidationError, match="Input should be False"):
        UnitConvertParams.model_validate({**valid, "overwrite": True})
    with pytest.raises(ValidationError, match="Extra inputs"):
        UnitConvertParams.model_validate({**valid, "infer_units": True})
    with pytest.raises(ValidationError, match="input_column"):
        UnitConvertParams.model_validate(
            {key: value for key, value in valid.items() if key != "input_column"}
        )


def test_planner_rejects_incompatible_units_before_execution() -> None:
    recipe = recipe_with_conversion(target_unit="s")
    registry = OperationRegistry([unit_convert_descriptor()])

    with pytest.raises(RecipeValidationError) as caught:
        plan_recipe(recipe, registry=registry)

    assert caught.value.diagnostics[0].code == "COLUMN_SCHEMA_EFFECT_INVALID"


def test_runner_records_pint_evidence_and_preserves_raw_stage() -> None:
    recipe = recipe_with_conversion(target_unit="A")
    registry = OperationRegistry([unit_convert_descriptor()])
    plan = plan_recipe(recipe, registry=registry)
    dataset = unit_dataset()

    result = run_transforms(dataset, recipe, plan, registry)

    assert result.stages.names == ("raw", "converted")
    assert result.stages["raw"].to_frame().columns.tolist() == ["time", "current"]
    assert result.stages["raw"].to_frame()["current"].tolist() == [0.0, 500.0, 1000.0]
    assert result.stages["converted"].to_frame()["amperes"].tolist() == [0.0, 0.5, 1.0]
    assert result.records[0].row_delta == 0
    assert result.records[0].column_delta == 1
    assert result.records[0].output_units == (
        ("time", "s"),
        ("current", "mA"),
        ("amperes", "A"),
    )
    evidence = result.records[0].evidence[0].as_record()["values"]
    assert evidence["provider"] == "pint"
    assert evidence["scale"] == pytest.approx(0.001)


def recipe_with_conversion(*, target_unit: str) -> Recipe:
    return Recipe.model_validate(
        {
            "schema_version": 1,
            "source": {"path": "units.csv", "format": "csv"},
            "columns": [
                {"name": "time", "role": "axis", "unit": "s"},
                {"name": "current", "role": "signal", "unit": "mA"},
            ],
            "transforms": [
                {
                    "id": "convert",
                    "operation": "unit.convert",
                    "output_stage": "converted",
                    "parameters": {
                        "input_column": "current",
                        "output_column": "amperes",
                        "source_unit": "mA",
                        "target_unit": target_unit,
                        "overwrite": False,
                    },
                }
            ],
        }
    )


def unit_dataset() -> LoadedDataset:
    frame = pd.DataFrame(
        {"time": [0.0, 1.0, 2.0], "current": [0.0, 500.0, 1000.0]}
    )
    parser = ParserFacts(
        format="csv",
        encoding="utf-8",
        delimiter=",",
        header=0,
        decimal=".",
        thousands=None,
        na_values=(),
        keep_default_na=False,
        quoting=0,
        date_policy="none",
        date_columns=(),
        engine="python",
    )
    return LoadedDataset(
        frame,
        SourceFacts("units.csv", "csv", "units-source", 50),
        parser,
        tuple(SourceLocation(index, index + 1, index + 1) for index in range(1, 4)),
        dataset_metadata(),
    )
