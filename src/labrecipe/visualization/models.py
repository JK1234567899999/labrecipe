"""Strict figure specifications and frozen in-memory rendering evidence."""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any, Literal

import numpy as np
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from ..diagnostics import Diagnostic, JsonValue
from ..hashing import canonical_json

FigureKind = Literal["trace_overlay", "distribution", "scatter"]
FigureFormat = Literal["png", "svg", "pdf"]


class FigureParameters(BaseModel):
    """All rendering choices supplied inside one recipe figure operation."""

    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    source_stages: tuple[str, ...]
    x_column: str = Field(min_length=1)
    y_columns: tuple[str, ...]
    group_columns: tuple[str, ...]
    replicate_columns: tuple[str, ...]
    width_inches: float = Field(gt=0, allow_inf_nan=False)
    height_inches: float = Field(gt=0, allow_inf_nan=False)
    dpi: int = Field(gt=0)
    formats: tuple[FigureFormat, ...]
    title: str | None
    x_label: str | None
    y_label: str | None
    x_limits: tuple[float, float] | None
    y_limits: tuple[float, float] | None
    style: Literal["labrecipe"]
    analysis_id: str | None
    table_id: str | None

    @field_validator("source_stages", "y_columns", "group_columns", "replicate_columns", "formats")
    @classmethod
    def unique_items(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        if len(value) != len(set(value)) or any(not item for item in value):
            raise ValueError("figure tuple fields must contain unique non-empty values")
        return value

    @model_validator(mode="after")
    def validate_specification(self) -> FigureParameters:
        if not self.source_stages or not self.y_columns:
            raise ValueError("source_stages and y_columns must not be empty")
        if "png" not in self.formats:
            raise ValueError("figure formats must contain png")
        for limits in (self.x_limits, self.y_limits):
            if limits is not None and (not np.isfinite(limits).all() or limits[0] >= limits[1]):
                raise ValueError("figure limits must be finite and strictly increasing")
        return self


class FigureSpec(FigureParameters):
    """Fully resolved figure identity plus all effective rendering choices."""

    id: str = Field(min_length=1, pattern=r"^[A-Za-z][A-Za-z0-9_-]*$")
    kind: FigureKind

    @model_validator(mode="after")
    def validate_kind(self) -> FigureSpec:
        if self.kind == "trace_overlay":
            if len(self.source_stages) != len(self.y_columns):
                raise ValueError("trace_overlay requires one y column per source stage")
            if self.analysis_id is not None or self.table_id is not None:
                raise ValueError("trace_overlay must not reference an analysis table")
        else:
            if len(self.source_stages) != 1 or len(self.y_columns) != 1:
                raise ValueError("analysis figures require one stage and one y column")
            if self.analysis_id is None or self.table_id is None:
                raise ValueError("distribution and scatter require analysis_id and table_id")
        return self


def resolve_figure_spec(
    figure_id: str, kind: FigureKind, parameters: FigureParameters
) -> FigureSpec:
    return FigureSpec.model_validate(
        {"id": figure_id, "kind": kind, **parameters.model_dump(mode="python")}
    )


def _json_copy(value: Any) -> JsonValue:
    return json.loads(canonical_json(value))


def _freeze(value: JsonValue) -> Any:
    if isinstance(value, dict):
        return MappingProxyType({key: _freeze(item) for key, item in value.items()})
    if isinstance(value, list):
        return tuple(_freeze(item) for item in value)
    return value


def _thaw(value: Any) -> JsonValue:
    if isinstance(value, Mapping):
        return {str(key): _thaw(item) for key, item in value.items()}
    if isinstance(value, tuple | list):
        return [_thaw(item) for item in value]
    return value


def _mapping(value: Mapping[str, JsonValue]) -> Mapping[str, JsonValue]:
    copied = _json_copy(dict(value))
    if not isinstance(copied, dict):
        raise TypeError("figure evidence mapping must be a JSON object")
    return _freeze(copied)


@dataclass(frozen=True, slots=True)
class PlotDataReference:
    kind: Literal["stage", "analysis_table"]
    stage: str
    lineage_id: str
    columns: tuple[str, ...]
    source_row_ids: tuple[int, ...]
    analysis_id: str | None = None
    table_id: str | None = None

    def as_record(self) -> dict[str, JsonValue]:
        return {
            "kind": self.kind,
            "stage": self.stage,
            "lineage_id": self.lineage_id,
            "columns": list(self.columns),
            "source_row_ids": list(self.source_row_ids),
            "analysis_id": self.analysis_id,
            "table_id": self.table_id,
        }


@dataclass(frozen=True, slots=True)
class PlotEvidence:
    source_stages: tuple[tuple[str, str], ...]
    columns: tuple[str, ...]
    units: Mapping[str, JsonValue]
    input_sample_count: int
    plotted_sample_count: int
    effective_sample_count: int
    excluded_sample_count: int
    mask_counts: Mapping[str, JsonValue]
    diagnostic_codes: tuple[str, ...]
    canonical_spec: Mapping[str, JsonValue]
    data_references: tuple[PlotDataReference, ...]
    layers: tuple[Mapping[str, JsonValue], ...]

    def __post_init__(self) -> None:
        object.__setattr__(self, "units", _mapping(self.units))
        object.__setattr__(self, "mask_counts", _mapping(self.mask_counts))
        object.__setattr__(self, "canonical_spec", _mapping(self.canonical_spec))
        object.__setattr__(self, "layers", tuple(_mapping(item) for item in self.layers))

    def as_record(self) -> dict[str, JsonValue]:
        return {
            "source_stages": dict(self.source_stages),
            "columns": list(self.columns),
            "units": _thaw(self.units),
            "input_sample_count": self.input_sample_count,
            "plotted_sample_count": self.plotted_sample_count,
            "effective_sample_count": self.effective_sample_count,
            "excluded_sample_count": self.excluded_sample_count,
            "mask_counts": _thaw(self.mask_counts),
            "diagnostic_codes": list(self.diagnostic_codes),
            "canonical_spec": _thaw(self.canonical_spec),
            "data_references": [item.as_record() for item in self.data_references],
            "layers": [_thaw(item) for item in self.layers],
        }


@dataclass(frozen=True, slots=True)
class RenderedAsset:
    format: FigureFormat
    media_type: str
    data: bytes

    def __post_init__(self) -> None:
        if not self.data:
            raise ValueError("rendered asset data must not be empty")


@dataclass(frozen=True, slots=True)
class RenderedFigure:
    spec: FigureSpec
    evidence: PlotEvidence
    assets: tuple[RenderedAsset, ...]


@dataclass(frozen=True, slots=True)
class FigureRunResult:
    figures: tuple[RenderedFigure, ...]
    diagnostics: tuple[Diagnostic, ...] = field(default_factory=tuple)
    renderer: tuple[tuple[str, str], ...] = field(default_factory=tuple)
