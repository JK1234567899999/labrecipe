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
from labrecipe.errors import TransformError
from labrecipe.plan import plan_recipe
from labrecipe.recipe.models import ColumnRole, Recipe
from labrecipe.registry import OperationRegistry
from labrecipe.transforms.grouping import GroupContext
from labrecipe.transforms.missing import MissingParams, handle_missing, missing_descriptor
from labrecipe.transforms.runner import run_transforms


def context(row_ids: tuple[int, ...], group: str = "A") -> GroupContext:
    key = (("group", group),)
    return GroupContext(key, key, (), row_ids, {"row_count": len(row_ids)})


def metadata() -> tuple[ColumnMetadata, ...]:
    return (
        ColumnMetadata("time", ColumnRole.AXIS, "float64", "s", False),
        ColumnMetadata("signal", ColumnRole.SIGNAL, "float64", "V", False),
        ColumnMetadata("aux", ColumnRole.METADATA, "string", None, True),
        ColumnMetadata("group", ColumnRole.GROUP, "string", None, True),
    )


def params(policy: str, **updates) -> MissingParams:
    values = {
        "columns": ("signal",),
        "policy": policy,
        "include_infinite": True,
    }
    values.update(updates)
    return MissingParams.model_validate(values)


def mask_records(outcome) -> list[dict[str, object]]:
    return [item.as_record() for item in outcome.masks]


def test_error_and_flag_distinguish_nan_positive_and_negative_infinity() -> None:
    frame = pd.DataFrame(
        {
            "time": [0.0, 1.0, 2.0, 3.0],
            "signal": [float("nan"), float("inf"), float("-inf"), 4.0],
            "aux": pd.Series(["a", "b", "c", "d"], dtype="string"),
            "group": pd.Series(["A"] * 4, dtype="string"),
        }
    )
    group = context((11, 12, 13, 14))

    with pytest.raises(TransformError) as caught:
        handle_missing(frame, group, params("error"), metadata())
    before = caught.value.diagnostics[0].as_record()["details"]["before"]["signal"]
    assert before == {
        "missing": 1,
        "negative_infinity": 1,
        "nonfinite": 2,
        "positive_infinity": 1,
    }

    flagged = handle_missing(frame, group, params("flag"), metadata())
    pd.testing.assert_frame_equal(flagged.to_frame(), frame)
    assert mask_records(flagged) == [
        {
            "kind": "missing",
            "source_row_ids": [11],
            "column": "signal",
            "group_key": {"group": "A"},
        },
        {
            "kind": "nonfinite",
            "source_row_ids": [12, 13],
            "column": "signal",
            "group_key": {"group": "A"},
        },
        {
            "kind": "flagged",
            "source_row_ids": [11, 12, 13],
            "column": "signal",
            "group_key": {"group": "A"},
        },
    ]
    evidence = flagged.evidence[0].as_record()["values"]
    assert evidence["before"]["signal"] == before
    assert evidence["after"]["signal"] == before


def test_drop_reports_exact_excluded_rows_counts_and_fraction() -> None:
    frame = pd.DataFrame(
        {
            "time": [0.0, 1.0, 2.0, 3.0],
            "signal": [1.0, float("nan"), float("inf"), 4.0],
            "aux": pd.Series(["a", "b", "c", "d"], dtype="string"),
            "group": pd.Series(["A"] * 4, dtype="string"),
        }
    )

    outcome = handle_missing(frame, context((21, 22, 23, 24)), params("drop"), metadata())

    assert outcome.source_row_ids == (21, 24)
    assert outcome.to_frame()["signal"].tolist() == [1.0, 4.0]
    assert outcome.masks[-1].as_record() == {
        "kind": "excluded",
        "source_row_ids": [22, 23],
        "column": None,
        "group_key": {"group": "A"},
    }
    evidence = outcome.evidence[0].as_record()["values"]
    assert evidence["after"]["signal"] == {
        "missing": 0,
        "negative_infinity": 0,
        "nonfinite": 0,
        "positive_infinity": 0,
    }
    assert evidence["retained_fraction"] == 0.5


def test_bounded_linear_interpolation_preserves_rows_order_and_non_targets() -> None:
    frame = pd.DataFrame(
        {
            "time": [0.0, 1.0, 2.0, 3.0],
            "signal": [0.0, float("nan"), float("inf"), 3.0],
            "aux": pd.Series(["a", "b", "c", "d"], dtype="string"),
            "group": pd.Series(["A"] * 4, dtype="string"),
        }
    )
    outcome = handle_missing(
        frame,
        context((31, 32, 33, 34)),
        params(
            "interpolate",
            axis="time",
            max_gap_samples=2,
            max_gap_axis=3.0,
        ),
        metadata(),
    )

    assert outcome.source_row_ids == (31, 32, 33, 34)
    assert outcome.to_frame()["signal"].tolist() == [0.0, 1.0, 2.0, 3.0]
    assert outcome.to_frame()["aux"].tolist() == ["a", "b", "c", "d"]
    imputed = [item for item in outcome.masks if item.kind == "imputed"]
    assert imputed[0].source_row_ids == (32, 33)
    evidence = outcome.evidence[0].as_record()["values"]
    assert evidence["run_lengths"] == {"signal": [2]}
    assert evidence["maximum_axis_gap"] == 3.0
    assert evidence["filled_maximum_axis_gap"] == 3.0


@pytest.mark.parametrize(
    ("signal", "max_samples"),
    [
        ([float("nan"), 1.0, 2.0], 1),
        ([0.0, 1.0, float("nan")], 1),
        ([0.0, float("nan"), float("nan"), 3.0], 1),
        ([float("nan"), float("nan"), float("nan")], 3),
    ],
)
def test_endpoint_over_limit_and_all_missing_gaps_fail_atomically(
    signal: list[float], max_samples: int
) -> None:
    frame = pd.DataFrame(
        {
            "time": [float(index) for index in range(len(signal))],
            "signal": signal,
            "aux": pd.Series(["x"] * len(signal), dtype="string"),
            "group": pd.Series(["A"] * len(signal), dtype="string"),
        }
    )

    with pytest.raises(TransformError) as caught:
        handle_missing(
            frame,
            context(tuple(range(41, 41 + len(signal)))),
            params("interpolate", axis="time", max_gap_samples=max_samples),
            metadata(),
        )

    assert caught.value.diagnostics[0].code == "MISSING_GAP_UNFILLED"


@pytest.mark.parametrize(
    ("axis", "code"),
    [
        ([0.0, 1.0, 1.0], "MISSING_AXIS_NOT_INCREASING_UNIQUE"),
        ([0.0, 2.0, 1.0], "MISSING_AXIS_NOT_INCREASING_UNIQUE"),
        ([0.0, float("nan"), 2.0], "MISSING_AXIS_NONFINITE"),
    ],
)
def test_invalid_interpolation_axes_fail_with_stable_diagnostics(
    axis: list[float], code: str
) -> None:
    frame = pd.DataFrame(
        {
            "time": axis,
            "signal": [0.0, float("nan"), 2.0],
            "aux": pd.Series(["a", "b", "c"], dtype="string"),
            "group": pd.Series(["A"] * 3, dtype="string"),
        }
    )

    with pytest.raises(TransformError) as caught:
        handle_missing(
            frame,
            context((51, 52, 53)),
            params("interpolate", axis="time", max_gap_samples=1),
            metadata(),
        )
    assert caught.value.diagnostics[0].code == code


def test_two_groups_use_only_their_own_axis_gap_and_runner_publishes_nothing() -> None:
    frame = pd.DataFrame(
        {
            "time": [0.0, 0.0, 1.0, 10.0, 2.0, 20.0],
            "signal": [0.0, 100.0, float("nan"), float("nan"), 2.0, 120.0],
            "aux": pd.Series(["x"] * 6, dtype="string"),
            "group": pd.Series(["A", "B", "A", "B", "A", "B"], dtype="string"),
        }
    )
    dataset = loaded_dataset(frame)
    recipe = missing_recipe()
    registry = OperationRegistry([missing_descriptor()])
    plan = plan_recipe(recipe, registry=registry)

    with pytest.raises(TransformError) as caught:
        run_transforms(dataset, recipe, plan, registry)

    assert caught.value.diagnostics[0].code == "MISSING_GAP_UNFILLED"
    assert dict(caught.value.group_key)["group"] == "B"
    assert caught.value.stage_store.names == ("raw",)
    assert caught.value.records == ()


def test_interpolation_parameters_require_axis_limit_and_forbid_unknowns() -> None:
    with pytest.raises(ValidationError, match="axis"):
        params("interpolate", max_gap_samples=1)
    with pytest.raises(ValidationError, match="max_gap_samples"):
        params("interpolate", axis="time")
    with pytest.raises(ValidationError, match="Extra inputs"):
        MissingParams.model_validate(
            {
                "columns": ("signal",),
                "policy": "flag",
                "include_infinite": True,
                "automatic": True,
            }
        )


def loaded_dataset(frame: pd.DataFrame) -> LoadedDataset:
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
    locations = tuple(
        SourceLocation(index, index + 1, index + 1) for index in range(1, len(frame) + 1)
    )
    return LoadedDataset(
        frame,
        SourceFacts("missing.csv", "csv", "missing-source", 100),
        parser,
        locations,
        metadata(),
    )


def missing_recipe() -> Recipe:
    return Recipe.model_validate(
        {
            "schema_version": 1,
            "source": {"path": "missing.csv", "format": "csv"},
            "columns": [
                {"name": "time", "role": "axis", "unit": "s"},
                {"name": "signal", "role": "signal", "unit": "V"},
                {"name": "aux", "role": "metadata", "unitless": True},
                {"name": "group", "role": "group", "unitless": True},
            ],
            "transforms": [
                {
                    "id": "fill",
                    "operation": "missing.handle",
                    "output_stage": "filled",
                    "parameters": {
                        "columns": ["signal"],
                        "policy": "interpolate",
                        "include_infinite": True,
                        "axis": "time",
                        "method": "linear",
                        "max_gap_samples": 1,
                        "max_gap_axis": 5.0,
                        "limit_area": "inside",
                    },
                }
            ],
        }
    )
