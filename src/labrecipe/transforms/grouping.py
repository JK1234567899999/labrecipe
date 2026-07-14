"""Central group/replicate partitioning and validated deterministic reassembly."""

from __future__ import annotations

from collections import OrderedDict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any, Literal

import pandas as pd

from ..data.models import ColumnMetadata
from ..diagnostics import Diagnostic, DiagnosticSeverity, JsonValue
from ..recipe.models import ColumnRole
from .models import MethodEvidence, PointMask, TransformOutcome

RowSemantics = Literal["preserve", "filter", "reorder"]
_MISSING_KEY = object()


class PartitionError(RuntimeError):
    """A structured group isolation or row-semantics contract violation."""

    def __init__(self, diagnostic: Diagnostic) -> None:
        super().__init__(diagnostic.render())
        self.diagnostic = diagnostic


def _failure(code: str, message: str, *, details: Mapping[str, JsonValue]) -> PartitionError:
    return PartitionError(
        Diagnostic(
            code=code,
            severity=DiagnosticSeverity.ERROR,
            stage="transform.grouping",
            message=message,
            location="transforms",
            count=1,
            details=dict(details),
            hint="Return only rows from the supplied immutable group context.",
        )
    )


def _missing(value: Any) -> bool:
    result = pd.isna(value)
    return bool(result) if isinstance(result, bool) else False


def _normalized(value: Any) -> Any:
    return _MISSING_KEY if _missing(value) else value


def _label(value: Any) -> str:
    return "<missing>" if value is _MISSING_KEY else str(value)


@dataclass(frozen=True, slots=True)
class GroupContext:
    key: tuple[tuple[str, str], ...]
    group_labels: tuple[tuple[str, str], ...]
    replicate_labels: tuple[tuple[str, str], ...]
    source_row_ids: tuple[int, ...]
    inspection: Mapping[str, JsonValue]

    def __post_init__(self) -> None:
        object.__setattr__(self, "inspection", MappingProxyType(dict(self.inspection)))


@dataclass(frozen=True, slots=True, init=False)
class GroupPartition:
    context: GroupContext
    _frame: pd.DataFrame

    def __init__(self, context: GroupContext, frame: pd.DataFrame) -> None:
        if len(context.source_row_ids) != len(frame):
            raise ValueError("group context and partition frame must align")
        object.__setattr__(self, "context", context)
        object.__setattr__(self, "_frame", frame.copy(deep=True))

    def to_frame(self) -> pd.DataFrame:
        return self._frame.copy(deep=True)


@dataclass(frozen=True, slots=True, init=False)
class ReassemblyResult:
    _frame: pd.DataFrame
    source_row_ids: tuple[int, ...]
    column_metadata: tuple[ColumnMetadata, ...]
    masks: tuple[PointMask, ...]
    evidence: tuple[MethodEvidence, ...]
    diagnostics: tuple[Diagnostic, ...]

    def __init__(
        self,
        frame: pd.DataFrame,
        source_row_ids: tuple[int, ...],
        column_metadata: tuple[ColumnMetadata, ...],
        masks: tuple[PointMask, ...],
        evidence: tuple[MethodEvidence, ...],
        diagnostics: tuple[Diagnostic, ...],
    ) -> None:
        object.__setattr__(self, "_frame", frame.copy(deep=True))
        object.__setattr__(self, "source_row_ids", source_row_ids)
        object.__setattr__(self, "column_metadata", column_metadata)
        object.__setattr__(self, "masks", masks)
        object.__setattr__(self, "evidence", evidence)
        object.__setattr__(self, "diagnostics", diagnostics)

    def to_frame(self) -> pd.DataFrame:
        return self._frame.copy(deep=True)


def _role_columns(
    metadata: Sequence[ColumnMetadata], role: ColumnRole
) -> tuple[str, ...]:
    return tuple(item.name for item in metadata if item.role is role)


def partition_frame(
    frame: pd.DataFrame,
    source_row_ids: tuple[int, ...],
    column_metadata: Sequence[ColumnMetadata],
) -> tuple[GroupPartition, ...]:
    """Partition by declared groups then replicates in deterministic first-seen order."""

    if len(frame) != len(source_row_ids):
        raise ValueError("frame and source-row IDs must align before partitioning")
    group_columns = _role_columns(column_metadata, ColumnRole.GROUP)
    replicate_columns = _role_columns(column_metadata, ColumnRole.REPLICATE)
    key_columns = (*group_columns, *replicate_columns)
    positions: OrderedDict[tuple[Any, ...], list[int]] = OrderedDict()
    if key_columns:
        for position, row in enumerate(frame.loc[:, list(key_columns)].itertuples(index=False)):
            key = tuple(_normalized(value) for value in row)
            positions.setdefault(key, []).append(position)
    else:
        positions[()] = list(range(len(frame)))

    partitions: list[GroupPartition] = []
    for key, group_positions in positions.items():
        labels = tuple(
            (name, _label(value)) for name, value in zip(key_columns, key, strict=True)
        )
        group_labels = labels[: len(group_columns)]
        replicate_labels = labels[len(group_columns) :]
        row_ids = tuple(source_row_ids[position] for position in group_positions)
        subset = frame.iloc[group_positions].copy(deep=True).reset_index(drop=True)
        inspection = {
            "row_count": len(subset),
            "column_count": len(subset.columns),
            "missing_count": int(subset.isna().to_numpy().sum()),
        }
        partitions.append(
            GroupPartition(
                GroupContext(labels, group_labels, replicate_labels, row_ids, inspection),
                subset,
            )
        )
    return tuple(partitions)


def partition_snapshot(snapshot: Any) -> tuple[GroupPartition, ...]:
    """Partition a FrameSnapshot without exposing its owned dataframe."""

    return partition_frame(
        snapshot.to_frame(), snapshot.source_row_ids, snapshot.column_metadata
    )


def _original_group_keys(
    frame: pd.DataFrame,
    source_row_ids: tuple[int, ...],
    key_columns: tuple[str, ...],
) -> dict[int, tuple[Any, ...]]:
    keys: dict[int, tuple[Any, ...]] = {}
    for position, row_id in enumerate(source_row_ids):
        keys[row_id] = tuple(
            _normalized(frame.iloc[position][column]) for column in key_columns
        )
    return keys


def _validate_outcome(
    partition: GroupPartition,
    outcome: TransformOutcome,
    *,
    row_semantics: RowSemantics,
    key_columns: tuple[str, ...],
    original_keys: Mapping[int, tuple[Any, ...]],
) -> None:
    row_ids = outcome.source_row_ids
    if len(set(row_ids)) != len(row_ids):
        raise _failure(
            "TRANSFORM_ROW_ID_DUPLICATE",
            "An operation returned duplicate source-row identifiers.",
            details={"source_row_ids": list(row_ids)},
        )
    allowed = frozenset(partition.context.source_row_ids)
    unknown = [row_id for row_id in row_ids if row_id not in allowed]
    if unknown:
        raise _failure(
            "TRANSFORM_ROW_ID_UNKNOWN",
            "An operation returned rows outside its assigned partition.",
            details={"source_row_ids": unknown},
        )
    if row_semantics in {"preserve", "reorder"} and frozenset(row_ids) != allowed:
        raise _failure(
            "TRANSFORM_ROW_COUNT_UNDECLARED",
            "The outcome changed row membership without filter semantics.",
            details={
                "row_semantics": row_semantics,
                "input_count": len(allowed),
                "output_count": len(row_ids),
            },
        )
    outcome_frame = outcome.to_frame()
    missing_columns = [column for column in key_columns if column not in outcome_frame]
    if missing_columns:
        raise _failure(
            "TRANSFORM_GROUP_COLUMN_MISSING",
            "An operation removed grouping columns before group validation.",
            details={"columns": missing_columns},
        )
    for position, row_id in enumerate(row_ids):
        returned_key = tuple(
            _normalized(outcome_frame.iloc[position][column]) for column in key_columns
        )
        if returned_key != original_keys[row_id]:
            raise _failure(
                "TRANSFORM_GROUP_KEY_CHANGED",
                "An operation changed a row's group or replicate key.",
                details={"source_row_id": row_id},
            )


def reassemble_partitions(
    *,
    original_frame: pd.DataFrame,
    original_source_row_ids: tuple[int, ...],
    input_metadata: tuple[ColumnMetadata, ...],
    partitions: Sequence[GroupPartition],
    outcomes: Sequence[TransformOutcome],
    row_semantics: RowSemantics,
) -> ReassemblyResult:
    """Validate group outcomes and deterministically reassemble their rows."""

    if len(partitions) != len(outcomes):
        raise _failure(
            "TRANSFORM_PARTITION_COUNT_MISMATCH",
            "Every input partition must produce exactly one outcome.",
            details={"partitions": len(partitions), "outcomes": len(outcomes)},
        )
    key_columns = (
        *_role_columns(input_metadata, ColumnRole.GROUP),
        *_role_columns(input_metadata, ColumnRole.REPLICATE),
    )
    original_keys = _original_group_keys(
        original_frame, original_source_row_ids, key_columns
    )
    returned_ids: list[int] = []
    metadata_options: list[tuple[ColumnMetadata, ...]] = []
    for partition, outcome in zip(partitions, outcomes, strict=True):
        _validate_outcome(
            partition,
            outcome,
            row_semantics=row_semantics,
            key_columns=key_columns,
            original_keys=original_keys,
        )
        returned_ids.extend(outcome.source_row_ids)
        metadata_options.append(outcome.column_metadata or input_metadata)
    if len(set(returned_ids)) != len(returned_ids):
        raise _failure(
            "TRANSFORM_ROW_ID_DUPLICATE",
            "A source row appeared in more than one partition outcome.",
            details={"source_row_ids": returned_ids},
        )
    if metadata_options and any(item != metadata_options[0] for item in metadata_options[1:]):
        raise _failure(
            "TRANSFORM_METADATA_MISMATCH",
            "Partition outcomes returned inconsistent column metadata.",
            details={},
        )
    output_metadata = metadata_options[0] if metadata_options else input_metadata
    frames = [outcome.to_frame() for outcome in outcomes]
    if row_semantics == "preserve":
        rows_by_id: dict[int, pd.DataFrame] = {}
        for frame, outcome in zip(frames, outcomes, strict=True):
            for position, row_id in enumerate(outcome.source_row_ids):
                rows_by_id[row_id] = frame.iloc[[position]]
        output_ids = original_source_row_ids
        output_frame = pd.concat(
            [rows_by_id[row_id] for row_id in output_ids], ignore_index=True
        )
        ordering_policy = "original_source_order"
    else:
        output_ids = tuple(returned_ids)
        output_frame = (
            pd.concat(frames, ignore_index=True)
            if frames
            else original_frame.iloc[0:0].copy(deep=True)
        )
        ordering_policy = "first_seen_partition_order"
    removed = tuple(row_id for row_id in original_source_row_ids if row_id not in output_ids)
    reassembly_evidence = MethodEvidence(
        "row_reassembly",
        {
            "row_semantics": row_semantics,
            "ordering_policy": ordering_policy,
            "removed_source_row_ids": list(removed),
            "output_source_row_ids": list(output_ids),
        },
    )
    return ReassemblyResult(
        output_frame,
        output_ids,
        output_metadata,
        tuple(mask for outcome in outcomes for mask in outcome.masks),
        (
            *(item for outcome in outcomes for item in outcome.evidence),
            reassembly_evidence,
        ),
        tuple(item for outcome in outcomes for item in outcome.diagnostics),
    )
