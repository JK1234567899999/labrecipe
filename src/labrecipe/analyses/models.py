"""Frozen JSON-safe value contracts for in-memory scientific analyses."""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any

from ..diagnostics import Diagnostic, JsonValue
from ..hashing import canonical_json


def _json_copy(value: Any) -> JsonValue:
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


def _frozen_mapping(value: Mapping[str, JsonValue]) -> Mapping[str, JsonValue]:
    safe = _json_copy(dict(value))
    if not isinstance(safe, dict):
        raise TypeError("analysis mapping must be a JSON object")
    return _freeze_json(safe)


@dataclass(frozen=True, slots=True)
class MetricRecord:
    """One ordered scalar or structured metric with complete provenance."""

    analysis_id: str
    method: str
    source_stage: str
    source_lineage_id: str
    columns: tuple[str, ...]
    units: Mapping[str, JsonValue]
    missing_policy: str
    exclusion_policy: str
    effective_n: int
    experimental_unit: str
    aggregation: str
    assumptions: tuple[str, ...]
    diagnostic_codes: tuple[str, ...]
    group_key: tuple[tuple[str, str], ...]
    replicate_key: tuple[tuple[str, str], ...]
    source_row_ids: tuple[int, ...]
    excluded_source_row_ids: tuple[int, ...]
    metric: str
    value: JsonValue
    details: Mapping[str, JsonValue] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.analysis_id or not self.method or not self.source_stage:
            raise ValueError("analysis identity, method, and source stage are required")
        if not self.source_lineage_id:
            raise ValueError("source lineage ID is required")
        if self.effective_n < 0:
            raise ValueError("effective_n must be non-negative")
        if len(set(self.source_row_ids)) != len(self.source_row_ids):
            raise ValueError("source-row references must be unique")
        if len(set(self.excluded_source_row_ids)) != len(self.excluded_source_row_ids):
            raise ValueError("excluded source-row references must be unique")
        object.__setattr__(self, "units", _frozen_mapping(self.units))
        object.__setattr__(self, "details", _frozen_mapping(self.details))
        object.__setattr__(self, "value", _freeze_json(_json_copy(self.value)))

    def as_record(self) -> dict[str, JsonValue]:
        """Return a detached JSON-safe record with stable key ordering."""

        return {
            "analysis_id": self.analysis_id,
            "method": self.method,
            "source_stage": self.source_stage,
            "source_lineage_id": self.source_lineage_id,
            "columns": list(self.columns),
            "units": _thaw_json(self.units),
            "missing_policy": self.missing_policy,
            "exclusion_policy": self.exclusion_policy,
            "effective_n": self.effective_n,
            "experimental_unit": self.experimental_unit,
            "aggregation": self.aggregation,
            "assumptions": list(self.assumptions),
            "diagnostic_codes": list(self.diagnostic_codes),
            "metric": self.metric,
            "value": _thaw_json(self.value),
            "group_key": dict(self.group_key),
            "replicate_key": dict(self.replicate_key),
            "source_row_ids": list(self.source_row_ids),
            "excluded_source_row_ids": list(self.excluded_source_row_ids),
            "details": _thaw_json(self.details),
        }


@dataclass(frozen=True, slots=True)
class AnalysisTable:
    """An immutable ordered table emitted by an analysis method."""

    name: str
    columns: tuple[str, ...]
    rows: tuple[Mapping[str, JsonValue], ...]

    def __post_init__(self) -> None:
        frozen_rows: list[Mapping[str, JsonValue]] = []
        for row in self.rows:
            unknown = tuple(key for key in row if key not in self.columns)
            if unknown:
                raise ValueError(f"analysis table row has undeclared columns: {unknown}")
            frozen_rows.append(_frozen_mapping(row))
        object.__setattr__(self, "rows", tuple(frozen_rows))

    def as_record(self) -> dict[str, JsonValue]:
        return {
            "name": self.name,
            "columns": list(self.columns),
            "rows": [_thaw_json(row) for row in self.rows],
        }


@dataclass(frozen=True, slots=True)
class AnalysisResult:
    """Ordered results for one invocation or isolated experimental context."""

    analysis_id: str
    method: str
    source_stage: str
    source_lineage_id: str
    columns: tuple[str, ...]
    units: Mapping[str, JsonValue]
    group_key: tuple[tuple[str, str], ...]
    replicate_key: tuple[tuple[str, str], ...]
    missing_policy: str
    exclusion_policy: str
    effective_n: int
    experimental_unit: str
    aggregation: str
    assumptions: tuple[str, ...]
    diagnostic_codes: tuple[str, ...]
    source_row_ids: tuple[int, ...]
    excluded_source_row_ids: tuple[int, ...]
    records: tuple[MetricRecord, ...]
    tables: tuple[AnalysisTable, ...] = ()
    diagnostics: tuple[Diagnostic, ...] = ()

    def __post_init__(self) -> None:
        if self.effective_n < 0:
            raise ValueError("effective_n must be non-negative")
        object.__setattr__(self, "units", _frozen_mapping(self.units))
        for record in self.records:
            expected = (self.analysis_id, self.source_stage, self.source_lineage_id)
            actual = (record.analysis_id, record.source_stage, record.source_lineage_id)
            if actual != expected:
                raise ValueError("metric identity and source must match its analysis result")

    def as_record(self) -> dict[str, JsonValue]:
        return {
            "analysis_id": self.analysis_id,
            "method": self.method,
            "source_stage": self.source_stage,
            "source_lineage_id": self.source_lineage_id,
            "columns": list(self.columns),
            "units": _thaw_json(self.units),
            "group_key": dict(self.group_key),
            "replicate_key": dict(self.replicate_key),
            "missing_policy": self.missing_policy,
            "exclusion_policy": self.exclusion_policy,
            "effective_n": self.effective_n,
            "experimental_unit": self.experimental_unit,
            "aggregation": self.aggregation,
            "assumptions": list(self.assumptions),
            "diagnostic_codes": list(self.diagnostic_codes),
            "source_row_ids": list(self.source_row_ids),
            "excluded_source_row_ids": list(self.excluded_source_row_ids),
            "records": [item.as_record() for item in self.records],
            "tables": [item.as_record() for item in self.tables],
            "diagnostics": [item.as_record() for item in self.diagnostics],
        }


@dataclass(frozen=True, slots=True)
class AnalysisRunResult:
    """Complete in-memory analysis result in recipe and first-seen order."""

    results: tuple[AnalysisResult, ...]
    diagnostics: tuple[Diagnostic, ...] = ()

    def as_record(self) -> dict[str, JsonValue]:
        return {
            "results": [item.as_record() for item in self.results],
            "diagnostics": [item.as_record() for item in self.diagnostics],
        }
