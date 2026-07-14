from __future__ import annotations

import pandas as pd
import pytest
from pydantic import BaseModel, ConfigDict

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
from labrecipe.registry import (
    ColumnSchema,
    ColumnSchemaEffect,
    OperationRegistry,
    TransformDescriptor,
)
from labrecipe.transforms.grouping import (
    PartitionError,
    partition_frame,
    reassemble_partitions,
)
from labrecipe.transforms.models import MethodEvidence, PointMask, TransformOutcome
from labrecipe.transforms.runner import run_transforms


def grouped_frame() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "time": pd.Series([0, 0, 1, 0, 0], dtype="int64"),
            "signal": pd.Series([10.0, 20.0, 11.0, 30.0, 40.0], dtype="float64"),
            "group": pd.Series(["A", None, "A", "A", "B"], dtype="string"),
            "replicate_a": pd.Series([1, 1, 1, 1, 2], dtype="int64"),
            "replicate_b": pd.Series(["x", "x", "x", "y", "x"], dtype="string"),
        }
    )


def grouped_metadata() -> tuple[ColumnMetadata, ...]:
    return (
        ColumnMetadata("time", ColumnRole.AXIS, "int64", "s", False),
        ColumnMetadata("signal", ColumnRole.SIGNAL, "float64", "V", False),
        ColumnMetadata("group", ColumnRole.GROUP, "string", None, True),
        ColumnMetadata("replicate_a", ColumnRole.REPLICATE, "int64", None, True),
        ColumnMetadata("replicate_b", ColumnRole.REPLICATE, "string", None, True),
    )


def identity_outcomes(partitions):
    return tuple(
        TransformOutcome(partition.to_frame(), partition.context.source_row_ids)
        for partition in partitions
    )


def test_group_and_two_replicate_partition_is_first_seen_and_missing_safe() -> None:
    frame = grouped_frame()
    row_ids = (101, 102, 103, 104, 105)

    partitions = partition_frame(frame, row_ids, grouped_metadata())

    assert [item.context.source_row_ids for item in partitions] == [
        (101, 103),
        (102,),
        (104,),
        (105,),
    ]
    assert partitions[0].context.group_labels == (("group", "A"),)
    assert partitions[0].context.replicate_labels == (
        ("replicate_a", "1"),
        ("replicate_b", "x"),
    )
    assert partitions[1].context.group_labels == (("group", "<missing>"),)
    assert partitions[0].context.inspection["row_count"] == 2


def test_row_preserving_group_reassembly_restores_exact_order_and_dtypes() -> None:
    frame = grouped_frame()
    row_ids = (101, 102, 103, 104, 105)
    partitions = partition_frame(frame, row_ids, grouped_metadata())

    result = reassemble_partitions(
        original_frame=frame,
        original_source_row_ids=row_ids,
        input_metadata=grouped_metadata(),
        partitions=partitions,
        outcomes=identity_outcomes(partitions),
        row_semantics="preserve",
    )

    pd.testing.assert_frame_equal(result.to_frame(), frame)
    assert result.source_row_ids == row_ids
    assert result.evidence[-1].values["ordering_policy"] == "original_source_order"


def test_filter_and_reorder_reassembly_retain_ids_and_report_ordering() -> None:
    frame = grouped_frame()
    row_ids = (101, 102, 103, 104, 105)
    partitions = partition_frame(frame, row_ids, grouped_metadata())
    filtered = []
    reordered = []
    for partition in partitions:
        part_frame = partition.to_frame()
        ids = partition.context.source_row_ids
        filtered.append(TransformOutcome(part_frame.iloc[1:].reset_index(drop=True), ids[1:]))
        reordered.append(
            TransformOutcome(part_frame.iloc[::-1].reset_index(drop=True), tuple(reversed(ids)))
        )

    filter_result = reassemble_partitions(
        original_frame=frame,
        original_source_row_ids=row_ids,
        input_metadata=grouped_metadata(),
        partitions=partitions,
        outcomes=tuple(filtered),
        row_semantics="filter",
    )
    reorder_result = reassemble_partitions(
        original_frame=frame,
        original_source_row_ids=row_ids,
        input_metadata=grouped_metadata(),
        partitions=partitions,
        outcomes=tuple(reordered),
        row_semantics="reorder",
    )

    assert filter_result.source_row_ids == (103,)
    assert filter_result.evidence[-1].as_record()["values"] == {
        "ordering_policy": "first_seen_partition_order",
        "output_source_row_ids": [103],
        "removed_source_row_ids": [101, 102, 104, 105],
        "row_semantics": "filter",
    }
    assert reorder_result.source_row_ids == (103, 101, 102, 104, 105)
    assert reorder_result.to_frame()["signal"].tolist() == [11.0, 10.0, 20.0, 30.0, 40.0]


@pytest.mark.parametrize(
    ("mutation", "code"),
    [
        ("duplicate", "TRANSFORM_ROW_ID_DUPLICATE"),
        ("unknown", "TRANSFORM_ROW_ID_UNKNOWN"),
        ("group", "TRANSFORM_GROUP_KEY_CHANGED"),
        ("count", "TRANSFORM_ROW_COUNT_UNDECLARED"),
    ],
)
def test_group_reassembly_rejects_invalid_partition_outcomes(
    mutation: str, code: str
) -> None:
    frame = grouped_frame()
    row_ids = (101, 102, 103, 104, 105)
    partitions = partition_frame(frame, row_ids, grouped_metadata())
    outcomes = list(identity_outcomes(partitions))
    first = partitions[0].to_frame()
    if mutation == "duplicate":
        outcomes[0] = TransformOutcome(
            pd.concat([first.iloc[[0]], first.iloc[[0]]], ignore_index=True), (101, 101)
        )
    elif mutation == "unknown":
        outcomes[0] = TransformOutcome(first, (101, 999))
    elif mutation == "group":
        changed = first.copy()
        changed.loc[0, "group"] = "B"
        outcomes[0] = TransformOutcome(changed, (101, 103))
    else:
        outcomes[0] = TransformOutcome(first.iloc[[0]], (101,))

    with pytest.raises(PartitionError) as caught:
        reassemble_partitions(
            original_frame=frame,
            original_source_row_ids=row_ids,
            input_metadata=grouped_metadata(),
            partitions=partitions,
            outcomes=tuple(outcomes),
            row_semantics="preserve",
        )

    assert caught.value.diagnostic.code == code


class RunnerScaleParams(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    factor: float = 1.0


class RunnerFailParams(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    fail_group: str


class RunnerWindowParams(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    window: int


def runner_dataset() -> LoadedDataset:
    frame = pd.DataFrame(
        {
            "time": [0.0, 0.0, 1.0, 1.0],
            "signal": [1.0, 10.0, 2.0, 20.0],
            "group": pd.Series(["A", "B", "A", "B"], dtype="string"),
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
    locations = tuple(SourceLocation(index, index + 1, index + 1) for index in range(1, 5))
    return LoadedDataset(
        frame,
        SourceFacts("data.csv", "csv", "source-hash", 100),
        parser,
        locations,
        (
            ColumnMetadata("time", ColumnRole.AXIS, "float64", "s", False),
            ColumnMetadata("signal", ColumnRole.SIGNAL, "float64", "V", False),
            ColumnMetadata("group", ColumnRole.GROUP, "string", None, True),
        ),
    )


def runner_recipe(transforms: list[dict[str, object]]) -> Recipe:
    return Recipe.model_validate(
        {
            "schema_version": 1,
            "source": {"path": "data.csv", "format": "csv"},
            "columns": [
                {"name": "time", "role": "axis", "unit": "s"},
                {"name": "signal", "role": "signal", "unit": "V"},
                {"name": "group", "role": "group", "unitless": True},
            ],
            "transforms": transforms,
        }
    )


def scale_operation(frame, context, parameters, metadata):
    del context, metadata
    changed = frame.copy()
    changed["signal"] = changed["signal"] * parameters.factor
    return TransformOutcome(changed, tuple(frame.index + 1))


def scale_operation_with_context(frame, context, parameters, metadata):
    del metadata
    changed = frame.copy()
    changed["signal"] = changed["signal"] * parameters.factor
    return TransformOutcome(changed, context.source_row_ids)


def fail_operation(frame, context, parameters, metadata):
    del metadata
    if dict(context.group_labels).get("group") == parameters.fail_group:
        raise ValueError("requested group failure")
    return TransformOutcome(frame, context.source_row_ids)


def window_operation(frame, context, parameters, metadata):
    del metadata
    changed = frame.copy()
    changed["smoothed"] = changed["signal"].rolling(parameters.window, min_periods=1).mean()
    return TransformOutcome(
        changed,
        context.source_row_ids,
        masks=(
            PointMask(
                "edge_affected",
                context.source_row_ids[:1],
                column="smoothed",
                group_key=context.key,
            ),
        ),
        evidence=(
            MethodEvidence(
                "window",
                {"group": dict(context.key), "window": parameters.window},
            ),
        ),
    )


def runner_registry(*descriptors: TransformDescriptor) -> OperationRegistry:
    return OperationRegistry(descriptors)


def scale_descriptor(name: str = "fake.scale") -> TransformDescriptor:
    return TransformDescriptor(
        name=name,
        parameter_model=RunnerScaleParams,
        callable=scale_operation_with_context,
        row_semantics="preserve",
        schema_effect=ColumnSchemaEffect("preserve"),
    )


def test_atomic_runner_supports_ordered_branching_and_immutable_prior_stages() -> None:
    recipe = runner_recipe(
        [
            {
                "id": "double",
                "operation": "fake.scale",
                "output_stage": "doubled",
                "parameters": {"factor": 2.0},
            },
            {
                "id": "triple",
                "operation": "fake.scale",
                "input_stage": "doubled",
                "output_stage": "tripled",
                "parameters": {"factor": 3.0},
            },
            {
                "id": "branch",
                "operation": "fake.scale",
                "input_stage": "doubled",
                "output_stage": "branch",
                "parameters": {"factor": 4.0},
            },
        ]
    )
    registry = runner_registry(scale_descriptor())
    plan = plan_recipe(recipe, registry=registry)

    result = run_transforms(runner_dataset(), recipe, plan, registry)
    modified = result.stages["doubled"].to_frame()
    modified.loc[0, "signal"] = -100

    assert result.stages.names == ("raw", "doubled", "tripled", "branch")
    assert [item.step_id for item in result.records] == ["double", "triple", "branch"]
    assert result.stages["raw"].to_frame()["signal"].tolist() == [1.0, 10.0, 2.0, 20.0]
    assert result.stages["doubled"].to_frame()["signal"].tolist() == [2.0, 20.0, 4.0, 40.0]
    assert result.stages["tripled"].to_frame()["signal"].tolist() == [6.0, 60.0, 12.0, 120.0]
    assert result.stages["branch"].to_frame()["signal"].tolist() == [8.0, 80.0, 16.0, 160.0]
    assert result.records[1].input_lineage_id == result.records[0].output_lineage_id
    assert result.records[2].input_lineage_id == result.records[0].output_lineage_id


def test_failure_in_second_group_publishes_no_failed_stage_or_record() -> None:
    recipe = runner_recipe(
        [
            {
                "id": "double",
                "operation": "fake.scale",
                "output_stage": "doubled",
                "parameters": {"factor": 2.0},
            },
            {
                "id": "fail",
                "operation": "fake.fail",
                "input_stage": "doubled",
                "output_stage": "failed",
                "parameters": {"fail_group": "B"},
            },
        ]
    )
    fail_descriptor = TransformDescriptor(
        name="fake.fail",
        parameter_model=RunnerFailParams,
        callable=fail_operation,
        row_semantics="preserve",
        schema_effect=ColumnSchemaEffect("preserve"),
    )
    registry = runner_registry(scale_descriptor(), fail_descriptor)
    plan = plan_recipe(recipe, registry=registry)

    with pytest.raises(TransformError) as caught:
        run_transforms(runner_dataset(), recipe, plan, registry)

    assert caught.value.step_id == "fail"
    assert dict(caught.value.group_key)["group"] == "B"
    assert caught.value.stage_store.names == ("raw", "doubled")
    assert [item.step_id for item in caught.value.records] == ["double"]
    assert caught.value.stage_store["raw"].to_frame()["signal"].tolist() == [
        1.0,
        10.0,
        2.0,
        20.0,
    ]


def test_central_window_runner_equals_separate_group_execution() -> None:
    recipe = runner_recipe(
        [
            {
                "id": "window",
                "operation": "fake.window",
                "output_stage": "windowed",
                "parameters": {"window": 2},
            }
        ]
    )
    window_descriptor = TransformDescriptor(
        name="fake.window",
        parameter_model=RunnerWindowParams,
        callable=window_operation,
        row_semantics="preserve",
        schema_effect=ColumnSchemaEffect(
            "add",
            additions=(ColumnSchema("smoothed", ColumnRole.SIGNAL, "V", False),),
        ),
    )
    registry = runner_registry(window_descriptor)
    plan = plan_recipe(recipe, registry=registry)
    dataset = runner_dataset()

    result = run_transforms(dataset, recipe, plan, registry)
    partitions = partition_frame(
        dataset.frame,
        tuple(item.logical_record for item in dataset.source_locations),
        dataset.column_metadata,
    )
    parameters = RunnerWindowParams(window=2)
    separate = tuple(
        window_operation(
            partition.to_frame(), partition.context, parameters, dataset.column_metadata
        )
        for partition in partitions
    )
    expected = reassemble_partitions(
        original_frame=dataset.frame,
        original_source_row_ids=tuple(
            item.logical_record for item in dataset.source_locations
        ),
        input_metadata=dataset.column_metadata,
        partitions=partitions,
        outcomes=separate,
        row_semantics="preserve",
    )

    pd.testing.assert_frame_equal(result.stages["windowed"].to_frame(), expected.to_frame())
    assert [item.as_record() for item in result.records[0].masks] == [
        item.as_record() for item in expected.masks
    ]
    assert [item.as_record() for item in result.records[0].evidence] == [
        item.as_record() for item in expected.evidence
    ]
