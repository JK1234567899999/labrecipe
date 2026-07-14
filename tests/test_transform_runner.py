from __future__ import annotations

import pandas as pd
import pytest

from labrecipe.data.models import ColumnMetadata
from labrecipe.recipe.models import ColumnRole
from labrecipe.transforms.grouping import (
    PartitionError,
    partition_frame,
    reassemble_partitions,
)
from labrecipe.transforms.models import TransformOutcome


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
