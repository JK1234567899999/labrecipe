from __future__ import annotations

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
from labrecipe.transforms.grouping import GroupContext
from labrecipe.transforms.runner import run_transforms
from labrecipe.transforms.structural import (
    CropParams,
    DuplicateParams,
    RenameParams,
    SortParams,
    crop_descriptor,
    crop_select,
    duplicate_descriptor,
    handle_duplicates,
    rename_columns,
    rename_descriptor,
    sort_descriptor,
    stable_sort,
)


def context(row_ids: tuple[int, ...], group: str = "A") -> GroupContext:
    key = (("group", group),)
    return GroupContext(key, key, (), row_ids, {"row_count": len(row_ids)})


def metadata() -> tuple[ColumnMetadata, ...]:
    return (
        ColumnMetadata("time", ColumnRole.AXIS, "float64", "s", False),
        ColumnMetadata("signal", ColumnRole.SIGNAL, "float64", "V", False),
        ColumnMetadata("tag", ColumnRole.METADATA, "string", None, True),
        ColumnMetadata("group", ColumnRole.GROUP, "string", None, True),
    )


def test_crop_is_inclusive_orders_selected_columns_and_retains_group_key() -> None:
    frame = pd.DataFrame(
        {
            "time": [0.0, 1.0, 2.0, 3.0],
            "signal": [0.0, 10.0, 20.0, 30.0],
            "tag": pd.Series(["a", "b", "c", "d"], dtype="string"),
            "group": pd.Series(["A"] * 4, dtype="string"),
        }
    )
    outcome = crop_select(
        frame,
        context((11, 12, 13, 14)),
        CropParams(
            axis="time",
            minimum=1.0,
            maximum=2.0,
            retained_columns=("signal", "time"),
        ),
        metadata(),
    )

    assert outcome.source_row_ids == (12, 13)
    assert list(outcome.to_frame().columns) == ["signal", "time", "group"]
    assert outcome.to_frame()["time"].tolist() == [1.0, 2.0]
    assert outcome.masks[0].source_row_ids == (11, 14)
    values = outcome.evidence[0].as_record()["values"]
    assert values["row_delta"] == -2
    assert values["column_delta"] == -1
    assert values["removed_source_row_ids"] == [11, 14]


def test_stable_multikey_sort_preserves_equal_key_source_order() -> None:
    frame = pd.DataFrame(
        {
            "time": [1.0, 1.0, 0.0, 1.0],
            "signal": [2.0, 2.0, 3.0, 1.0],
            "tag": pd.Series(["first", "second", "third", "fourth"], dtype="string"),
            "group": pd.Series(["A"] * 4, dtype="string"),
        }
    )
    outcome = stable_sort(
        frame,
        context((21, 22, 23, 24)),
        SortParams(keys=("time", "signal"), ascending=(True, False)),
        metadata(),
    )

    assert outcome.source_row_ids == (23, 21, 22, 24)
    assert outcome.to_frame()["tag"].tolist() == ["third", "first", "second", "fourth"]
    evidence = outcome.evidence[0].as_record()["values"]
    assert evidence["algorithm"] == "mergesort"
    assert evidence["output_source_row_ids"] == [23, 21, 22, 24]


@pytest.mark.parametrize(
    ("policy", "expected_ids", "mask_kind"),
    [
        ("flag", (31, 32, 33), "flagged"),
        ("drop_first", (32, 33), "excluded"),
        ("drop_last", (31, 33), "excluded"),
    ],
)
def test_duplicate_policies_are_exact_and_group_local(
    policy: str, expected_ids: tuple[int, ...], mask_kind: str
) -> None:
    frame = pd.DataFrame(
        {
            "time": [1.0, 1.0, 2.0],
            "signal": [10.0, 11.0, 20.0],
            "tag": pd.Series(["a", "b", "c"], dtype="string"),
            "group": pd.Series(["A"] * 3, dtype="string"),
        }
    )
    outcome = handle_duplicates(
        frame,
        context((31, 32, 33)),
        DuplicateParams(subset=("time",), policy=policy),
        metadata(),
    )

    assert outcome.source_row_ids == expected_ids
    assert outcome.masks[0].kind == mask_kind
    evidence = outcome.evidence[0].as_record()["values"]
    assert evidence["duplicate_source_row_ids"] == [31, 32]
    assert evidence["row_delta"] == len(expected_ids) - 3


def test_duplicate_error_has_stable_diagnostic() -> None:
    frame = pd.DataFrame(
        {
            "time": [1.0, 1.0],
            "signal": [10.0, 11.0],
            "tag": pd.Series(["a", "b"], dtype="string"),
            "group": pd.Series(["A", "A"], dtype="string"),
        }
    )
    with pytest.raises(TransformError) as caught:
        handle_duplicates(
            frame,
            context((41, 42)),
            DuplicateParams(subset=("time",), policy="error"),
            metadata(),
        )
    assert caught.value.diagnostics[0].code == "DUPLICATE_VALUES_PRESENT"


def test_rename_preserves_values_roles_units_and_compatible_reference() -> None:
    frame = pd.DataFrame(
        {
            "time": [0.0, 1.0],
            "signal": [1.0, 2.0],
            "tag": pd.Series(["a", "b"], dtype="string"),
            "group": pd.Series(["A", "A"], dtype="string"),
        }
    )
    declared = list(metadata())
    declared[0] = ColumnMetadata(
        "time", ColumnRole.AXIS, "float64", "s", False, "signal"
    )
    outcome = rename_columns(
        frame,
        context((51, 52)),
        RenameParams(mapping={"signal": "voltage"}),
        tuple(declared),
    )

    assert list(outcome.to_frame().columns) == ["time", "voltage", "tag", "group"]
    assert outcome.to_frame()["voltage"].tolist() == [1.0, 2.0]
    assert outcome.column_metadata is not None
    assert outcome.column_metadata[1].name == "voltage"
    assert outcome.column_metadata[1].unit == "V"
    assert outcome.column_metadata[0].compatible_with == "voltage"


def test_grouped_structural_runner_records_exact_deltas_and_missing_group_key() -> None:
    dataset = structural_dataset()
    recipe = structural_recipe()
    registry = OperationRegistry(
        [
            crop_descriptor(),
            sort_descriptor(),
            duplicate_descriptor(),
            rename_descriptor(),
        ]
    )
    plan = plan_recipe(recipe, registry=registry)

    result = run_transforms(dataset, recipe, plan, registry)

    assert result.stages.names == ("raw", "cropped", "sorted", "deduplicated", "renamed")
    assert [record.row_delta for record in result.records] == [-1, 0, -2, 0]
    assert [record.column_delta for record in result.records] == [-1, 0, 0, 0]
    assert list(result.stages["renamed"].to_frame().columns) == [
        "time",
        "voltage",
        "group",
    ]
    assert result.stages["renamed"].source_row_ids == (3, 1, 2, 6)
    assert result.stages["renamed"].to_frame()["group"].isna().sum() == 1
    assert result.records[2].masks[0].kind == "excluded"
    assert result.records[2].masks[0].source_row_ids == (5,)
    assert result.records[2].masks[1].source_row_ids == (4,)


def test_invalid_structural_parameters_and_schema_fail_before_publication() -> None:
    with pytest.raises(ValidationError, match="minimum"):
        CropParams(axis="time", minimum=2.0, maximum=1.0)
    with pytest.raises(ValidationError, match="ascending"):
        SortParams(keys=("time", "signal"), ascending=(True,))
    with pytest.raises(ValidationError, match="Extra inputs"):
        DuplicateParams.model_validate(
            {"subset": ("time",), "policy": "flag", "aggregate": "mean"}
        )
    with pytest.raises(ValidationError, match="unique"):
        RenameParams(mapping={"time": "x", "signal": "x"})

    registry = OperationRegistry([rename_descriptor()])
    collision = base_recipe(
        [
            {
                "id": "rename",
                "operation": "column.rename",
                "output_stage": "bad",
                "parameters": {"mapping": {"signal": "time"}},
            }
        ]
    )
    with pytest.raises(RecipeValidationError) as caught:
        plan_recipe(collision, registry=registry)
    assert caught.value.diagnostics[0].code == "COLUMN_SCHEMA_EFFECT_INVALID"

    protected = base_recipe(
        [
            {
                "id": "rename",
                "operation": "column.rename",
                "output_stage": "bad",
                "parameters": {"mapping": {"group": "batch"}},
            }
        ]
    )
    with pytest.raises(RecipeValidationError) as caught:
        plan_recipe(protected, registry=registry)
    assert caught.value.diagnostics[0].code == "COLUMN_SCHEMA_EFFECT_INVALID"


def structural_dataset() -> LoadedDataset:
    frame = pd.DataFrame(
        {
            "time": [2.0, 1.0, 1.0, 1.0, 1.0, 1.0, 0.0],
            "signal": [20.0, 100.0, 10.0, 101.0, 11.0, 50.0, 0.0],
            "tag": pd.Series(["a", "b", "c", "d", "e", "f", "g"], dtype="string"),
            "group": pd.Series(
                ["A", "B", "A", "B", "A", None, "A"], dtype="string"
            ),
        }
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
        SourceFacts("structural.csv", "csv", "structural-source", 100),
        parser,
        tuple(SourceLocation(index, index + 1, index + 1) for index in range(1, 8)),
        metadata(),
    )


def base_recipe(transforms: list[dict[str, object]]) -> Recipe:
    return Recipe.model_validate(
        {
            "schema_version": 1,
            "source": {"path": "structural.csv", "format": "csv"},
            "columns": [
                {"name": "time", "role": "axis", "unit": "s"},
                {"name": "signal", "role": "signal", "unit": "V"},
                {"name": "tag", "role": "metadata", "unitless": True},
                {"name": "group", "role": "group", "unitless": True},
            ],
            "transforms": transforms,
        }
    )


def structural_recipe() -> Recipe:
    return base_recipe(
        [
            {
                "id": "crop",
                "operation": "select.crop",
                "output_stage": "cropped",
                "parameters": {
                    "axis": "time",
                    "minimum": 1.0,
                    "maximum": 2.0,
                    "retained_columns": ["time", "signal"],
                },
            },
            {
                "id": "sort",
                "operation": "sort.stable",
                "input_stage": "cropped",
                "output_stage": "sorted",
                "parameters": {"keys": ["time"], "ascending": [True]},
            },
            {
                "id": "deduplicate",
                "operation": "duplicates.handle",
                "input_stage": "sorted",
                "output_stage": "deduplicated",
                "parameters": {"subset": ["time"], "policy": "drop_last"},
            },
            {
                "id": "rename",
                "operation": "column.rename",
                "input_stage": "deduplicated",
                "output_stage": "renamed",
                "parameters": {"mapping": {"signal": "voltage"}},
            },
        ]
    )
