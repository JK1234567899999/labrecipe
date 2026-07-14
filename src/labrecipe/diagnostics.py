"""Stable structured diagnostics for machine and human consumption."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from enum import StrEnum
from types import MappingProxyType
from typing import Any

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_serializer,
    field_validator,
    model_validator,
)

type JsonScalar = str | int | float | bool | None
type JsonValue = JsonScalar | list[JsonValue] | dict[str, JsonValue]


class DiagnosticSeverity(StrEnum):
    """Portable diagnostic severity values."""

    INFO = "info"
    WARNING = "warning"
    ERROR = "error"


def _json_safe(value: Any, *, path: str = "details") -> JsonValue:
    if value is None or isinstance(value, str | bool | int):
        return value
    if isinstance(value, float):
        if not (-float("inf") < value < float("inf")):
            raise ValueError(f"{path} must contain only finite JSON numbers")
        return value
    if isinstance(value, Mapping):
        result: dict[str, JsonValue] = {}
        for key, item in value.items():
            if not isinstance(key, str):
                raise ValueError(f"{path} mapping keys must be strings")
            result[key] = _json_safe(item, path=f"{path}.{key}")
        return result
    if isinstance(value, tuple | list):
        return [_json_safe(item, path=f"{path}[]") for item in value]
    raise ValueError(f"{path} contains a non-JSON value of type {type(value).__name__}")


def _freeze_json(value: JsonValue) -> Any:
    if isinstance(value, dict):
        return MappingProxyType({key: _freeze_json(item) for key, item in value.items()})
    if isinstance(value, list):
        return tuple(_freeze_json(item) for item in value)
    return value


class Diagnostic(BaseModel):
    """An immutable, serializable finding with a stable public code."""

    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    code: str = Field(min_length=1, pattern=r"^[A-Z][A-Z0-9_]*$")
    severity: DiagnosticSeverity
    stage: str = Field(min_length=1)
    message: str = Field(min_length=1)
    location: str | None = None
    count: int | None = Field(default=None, ge=0)
    details: Mapping[str, JsonValue] = Field(default_factory=dict)
    hint: str | None = None

    @field_validator("details", mode="before")
    @classmethod
    def validate_details(cls, value: Any) -> MappingProxyType[str, JsonValue]:
        safe = _json_safe(value)
        if not isinstance(safe, dict):
            raise ValueError("details must be a JSON object")
        return MappingProxyType(safe)

    @model_validator(mode="after")
    def freeze_details(self) -> Diagnostic:
        object.__setattr__(self, "details", _freeze_json(_json_safe(self.details)))
        return self

    @field_serializer("details")
    def serialize_details(self, value: Mapping[str, JsonValue]) -> dict[str, JsonValue]:
        safe = _json_safe(value)
        assert isinstance(safe, dict)
        return safe

    def as_record(self) -> dict[str, JsonValue]:
        """Return a stable JSON-safe record in declared field order."""

        return {
            "code": self.code,
            "severity": self.severity.value,
            "stage": self.stage,
            "message": self.message,
            "location": self.location,
            "count": self.count,
            "details": _json_safe(self.details),
            "hint": self.hint,
        }

    def render(self) -> str:
        """Render a concise human-readable form without losing the stable code."""

        location = f" at {self.location}" if self.location else ""
        count = f" (count={self.count})" if self.count is not None else ""
        hint = f" Hint: {self.hint}" if self.hint else ""
        return f"[{self.severity.value.upper()} {self.code}] {self.message}{location}{count}.{hint}"


def promote_warnings(
    diagnostics: Iterable[Diagnostic], warning_codes: Iterable[str]
) -> tuple[Diagnostic, ...]:
    """Promote selected warning codes while leaving all other findings unchanged."""

    promoted_codes = frozenset(warning_codes)
    return tuple(
        diagnostic.model_copy(update={"severity": DiagnosticSeverity.ERROR})
        if diagnostic.severity is DiagnosticSeverity.WARNING and diagnostic.code in promoted_codes
        else diagnostic
        for diagnostic in diagnostics
    )


def render_diagnostics(diagnostics: Iterable[Diagnostic]) -> str:
    """Render diagnostics in deterministic input order."""

    return "\n".join(diagnostic.render() for diagnostic in diagnostics)
