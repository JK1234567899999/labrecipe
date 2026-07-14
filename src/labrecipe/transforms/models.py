"""Frozen value contracts for copy-isolated transform execution."""

from __future__ import annotations

import json
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any, Literal

import pandas as pd

from ..data.models import ColumnMetadata
from ..diagnostics import Diagnostic, JsonValue
from ..hashing import canonical_json

MaskKind = Literal[
    "missing",
    "nonfinite",
    "flagged",
    "imputed",
    "excluded",
    "edge_affected",
]


def _json_copy(value: Any) -> JsonValue:
    """Validate finite JSON content and return a detached JSON value."""

    return json.loads(canonical_json(value))


def _freeze_json(value: JsonValue) -> Any:
    if isinstance(value, dict):
        return MappingProxyType({key: _freeze_json(item) for key, item in value.items()})
    if isinstance(value, list):
        return tuple(_freeze_json(item) for item in value)
    return value


def _thaw_json(value: Any) -> JsonValue:
    if isinstance(value, Mapping):
        return {str(key): _thaw_json(item) for key, item in value.items()}
    if isinstance(value, tuple | list):
        return [_thaw_json(item) for item in value]
    return value


@dataclass(frozen=True, slots=True)
class PointMask:
    kind: MaskKind
    source_row_ids: tuple[int, ...]
    column: str | None = None
    group_key: tuple[tuple[str, str], ...] = ()

    def __post_init__(self) -> None:
        if len(set(self.source_row_ids)) != len(self.source_row_ids):
            raise ValueError("point-mask source_row_ids must be unique")
        if any(row_id < 1 for row_id in self.source_row_ids):
            raise ValueError("point-mask source_row_ids must be positive")

    def as_record(self) -> dict[str, JsonValue]:
        return {
            "kind": self.kind,
            "source_row_ids": list(self.source_row_ids),
            "column": self.column,
            "group_key": dict(self.group_key),
        }


@dataclass(frozen=True, slots=True)
class MethodEvidence:
    name: str
    values: Mapping[str, JsonValue] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.name:
            raise ValueError("method evidence name must not be empty")
        safe = _json_copy(dict(self.values))
        if not isinstance(safe, dict):
            raise TypeError("method evidence values must be a JSON object")
        object.__setattr__(self, "values", _freeze_json(safe))

    def as_record(self) -> dict[str, JsonValue]:
        return {"name": self.name, "values": _thaw_json(self.values)}


@dataclass(frozen=True, slots=True, init=False)
class FrameSnapshot:
    stage: str
    lineage_id: str
    _frame: pd.DataFrame
    source_row_ids: tuple[int, ...]
    column_metadata: tuple[ColumnMetadata, ...]
    masks: tuple[PointMask, ...]

    def __init__(
        self,
        stage: str,
        lineage_id: str,
        frame: pd.DataFrame,
        source_row_ids: tuple[int, ...],
        column_metadata: tuple[ColumnMetadata, ...],
        masks: tuple[PointMask, ...] = (),
    ) -> None:
        if not stage:
            raise ValueError("snapshot stage must not be empty")
        if not lineage_id:
            raise ValueError("snapshot lineage_id must not be empty")
        if len(frame) != len(source_row_ids):
            raise ValueError("snapshot frame and source-row IDs must have equal length")
        if len(set(source_row_ids)) != len(source_row_ids):
            raise ValueError("snapshot source-row IDs must be unique")
        names = tuple(item.name for item in column_metadata)
        columns = tuple(str(column) for column in frame.columns)
        if names != columns:
            raise ValueError("snapshot metadata must match dataframe columns in order")
        available = frozenset(source_row_ids)
        if any(not set(mask.source_row_ids) <= available for mask in masks):
            raise ValueError("snapshot masks must reference rows present in the snapshot")
        object.__setattr__(self, "stage", stage)
        object.__setattr__(self, "lineage_id", lineage_id)
        object.__setattr__(self, "_frame", frame.copy(deep=True))
        object.__setattr__(self, "source_row_ids", tuple(source_row_ids))
        object.__setattr__(self, "column_metadata", tuple(column_metadata))
        object.__setattr__(self, "masks", tuple(masks))

    def to_frame(self) -> pd.DataFrame:
        return self._frame.copy(deep=True)


@dataclass(frozen=True, slots=True, init=False)
class StageStore(Mapping[str, FrameSnapshot]):
    _stages: tuple[FrameSnapshot, ...]
    _by_name: Mapping[str, FrameSnapshot]

    def __init__(self, raw: FrameSnapshot) -> None:
        if raw.stage != "raw":
            raise ValueError("stage store must be initialized with reserved raw stage")
        self._initialize((raw,))

    @classmethod
    def _from_stages(cls, stages: tuple[FrameSnapshot, ...]) -> StageStore:
        store = object.__new__(cls)
        store._initialize(stages)
        return store

    def _initialize(self, stages: tuple[FrameSnapshot, ...]) -> None:
        names = tuple(stage.stage for stage in stages)
        if not names or names[0] != "raw":
            raise ValueError("stage store must retain raw as its first stage")
        if len(set(names)) != len(names):
            raise ValueError("stage names must be unique")
        object.__setattr__(self, "_stages", stages)
        object.__setattr__(
            self, "_by_name", MappingProxyType(dict(zip(names, stages, strict=True)))
        )

    @property
    def names(self) -> tuple[str, ...]:
        return tuple(stage.stage for stage in self._stages)

    def publish(self, snapshot: FrameSnapshot, *, parent_stage: str) -> StageStore:
        if parent_stage not in self._by_name:
            raise KeyError(f"parent stage {parent_stage!r} does not exist")
        if snapshot.stage == "raw":
            raise ValueError("raw is reserved and cannot be republished")
        if snapshot.stage == parent_stage:
            raise ValueError("output stage must not alias its parent stage")
        if snapshot.stage in self._by_name:
            raise ValueError(f"stage {snapshot.stage!r} already exists")
        return self._from_stages((*self._stages, snapshot))

    def __getitem__(self, key: str) -> FrameSnapshot:
        return self._by_name[key]

    def __iter__(self) -> Iterator[str]:
        return iter(self.names)

    def __len__(self) -> int:
        return len(self._stages)


@dataclass(frozen=True, slots=True, init=False)
class TransformOutcome:
    _frame: pd.DataFrame
    source_row_ids: tuple[int, ...]
    column_metadata: tuple[ColumnMetadata, ...] | None
    masks: tuple[PointMask, ...]
    evidence: tuple[MethodEvidence, ...]
    diagnostics: tuple[Diagnostic, ...]

    def __init__(
        self,
        frame: pd.DataFrame,
        source_row_ids: tuple[int, ...],
        *,
        column_metadata: tuple[ColumnMetadata, ...] | None = None,
        masks: tuple[PointMask, ...] = (),
        evidence: tuple[MethodEvidence, ...] = (),
        diagnostics: tuple[Diagnostic, ...] = (),
    ) -> None:
        if len(frame) != len(source_row_ids):
            raise ValueError("transform outcome frame and source-row IDs must align")
        object.__setattr__(self, "_frame", frame.copy(deep=True))
        object.__setattr__(self, "source_row_ids", tuple(source_row_ids))
        object.__setattr__(
            self, "column_metadata", None if column_metadata is None else tuple(column_metadata)
        )
        object.__setattr__(self, "masks", tuple(masks))
        object.__setattr__(self, "evidence", tuple(evidence))
        object.__setattr__(self, "diagnostics", tuple(diagnostics))

    def to_frame(self) -> pd.DataFrame:
        return self._frame.copy(deep=True)


@dataclass(frozen=True, slots=True)
class TransformRecord:
    step_id: str
    operation: str
    provider: str
    provider_version: str
    provider_api: str
    effective_parameters: Mapping[str, JsonValue]
    input_stage: str
    output_stage: str
    input_lineage_id: str
    output_lineage_id: str
    input_columns: tuple[str, ...]
    output_columns: tuple[str, ...]
    input_units: tuple[tuple[str, str | None], ...]
    output_units: tuple[tuple[str, str | None], ...]
    input_row_count: int
    output_row_count: int
    row_delta: int
    input_column_count: int
    output_column_count: int
    column_delta: int
    input_group_count: int
    output_group_count: int
    group_delta: int
    input_replicate_count: int
    output_replicate_count: int
    replicate_delta: int
    masks: tuple[PointMask, ...] = ()
    evidence: tuple[MethodEvidence, ...] = ()
    diagnostics: tuple[Diagnostic, ...] = ()

    def __post_init__(self) -> None:
        safe = _json_copy(dict(self.effective_parameters))
        if not isinstance(safe, dict):
            raise TypeError("effective parameters must be a JSON object")
        object.__setattr__(self, "effective_parameters", _freeze_json(safe))
        expected = (
            (self.row_delta, self.output_row_count - self.input_row_count, "row"),
            (
                self.column_delta,
                self.output_column_count - self.input_column_count,
                "column",
            ),
            (self.group_delta, self.output_group_count - self.input_group_count, "group"),
            (
                self.replicate_delta,
                self.output_replicate_count - self.input_replicate_count,
                "replicate",
            ),
        )
        for actual, calculated, label in expected:
            if actual != calculated:
                raise ValueError(f"{label} delta does not match input/output counts")

    def as_record(self) -> dict[str, JsonValue]:
        return {
            "step_id": self.step_id,
            "operation": self.operation,
            "provider": self.provider,
            "provider_version": self.provider_version,
            "provider_api": self.provider_api,
            "effective_parameters": _thaw_json(self.effective_parameters),
            "input_stage": self.input_stage,
            "output_stage": self.output_stage,
            "input_lineage_id": self.input_lineage_id,
            "output_lineage_id": self.output_lineage_id,
            "input_columns": list(self.input_columns),
            "output_columns": list(self.output_columns),
            "input_units": dict(self.input_units),
            "output_units": dict(self.output_units),
            "input_row_count": self.input_row_count,
            "output_row_count": self.output_row_count,
            "row_delta": self.row_delta,
            "input_column_count": self.input_column_count,
            "output_column_count": self.output_column_count,
            "column_delta": self.column_delta,
            "input_group_count": self.input_group_count,
            "output_group_count": self.output_group_count,
            "group_delta": self.group_delta,
            "input_replicate_count": self.input_replicate_count,
            "output_replicate_count": self.output_replicate_count,
            "replicate_delta": self.replicate_delta,
            "masks": [mask.as_record() for mask in self.masks],
            "evidence": [item.as_record() for item in self.evidence],
            "diagnostics": [item.as_record() for item in self.diagnostics],
        }


@dataclass(frozen=True, slots=True)
class TransformRunResult:
    stages: StageStore
    records: tuple[TransformRecord, ...]
    diagnostics: tuple[Diagnostic, ...]
    final_stage: str

    def __post_init__(self) -> None:
        if self.final_stage not in self.stages:
            raise ValueError("final stage must exist in the stage store")
