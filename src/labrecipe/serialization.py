"""Pure deterministic serializers and logical equivalence contracts."""

from __future__ import annotations

import csv
import json
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import fields, is_dataclass
from datetime import UTC, date, datetime
from enum import Enum
from pathlib import PurePath
from types import MappingProxyType
from typing import Any, Literal

import numpy as np
import pandas as pd
from pydantic import BaseModel, ConfigDict, Field, field_serializer, field_validator

from .diagnostics import Diagnostic, DiagnosticSeverity
from .errors import SerializationError
from .recipe.models import NumericTolerance
from .transforms.models import FrameSnapshot


def _diagnostic(code: str, message: str, *, location: str, hint: str) -> Diagnostic:
    return Diagnostic(
        code=code,
        severity=DiagnosticSeverity.ERROR,
        stage="serialization",
        message=message,
        location=location,
        count=1,
        details={},
        hint=hint,
    )


def _error(code: str, message: str, *, location: str, hint: str) -> SerializationError:
    return SerializationError(
        diagnostics=[_diagnostic(code, message, location=location, hint=hint)]
    )


def _json_value(value: Any, *, location: str = "artifact") -> Any:
    if isinstance(value, BaseModel):
        return _json_value(
            value.model_dump(mode="python", exclude_none=False, warnings="error"),
            location=location,
        )
    if isinstance(value, Enum):
        return _json_value(value.value, location=location)
    if isinstance(value, datetime):
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError(f"{location} contains a naive datetime")
        normalized = value.astimezone(UTC).isoformat(timespec="microseconds")
        return normalized.replace("+00:00", "Z")
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, PurePath):
        if value.is_absolute() or ".." in value.parts:
            raise ValueError(f"{location} contains an absolute or escaping path")
        return value.as_posix()
    if is_dataclass(value) and not isinstance(value, type):
        return {
            item.name: _json_value(getattr(value, item.name), location=f"{location}.{item.name}")
            for item in fields(value)
        }
    if isinstance(value, Mapping):
        result: dict[str, Any] = {}
        for key, item in value.items():
            if not isinstance(key, str):
                raise TypeError(f"{location} object keys must be strings")
            result[key] = _json_value(item, location=f"{location}.{key}")
        return result
    if isinstance(value, Sequence) and not isinstance(value, str | bytes | bytearray):
        return [
            _json_value(item, location=f"{location}[{index}]")
            for index, item in enumerate(value)
        ]
    if isinstance(value, np.generic):
        return _json_value(value.item(), location=location)
    if value is None or isinstance(value, str | bool | int | float):
        return value
    raise TypeError(f"{location} contains unsupported {type(value).__name__}")


def canonical_json_bytes(value: Any) -> bytes:
    """Serialize one strict logical value as canonical UTF-8 JSON plus terminal LF."""

    try:
        converted = _json_value(value)
        text = json.dumps(
            converted,
            ensure_ascii=False,
            allow_nan=False,
            sort_keys=True,
            separators=(",", ":"),
        )
    except (TypeError, ValueError, OverflowError) as exc:
        raise _error(
            "SERIALIZATION_JSON_INVALID",
            f"Value cannot be represented as strict canonical JSON: {exc}.",
            location="artifact.json",
            hint=(
                "Remove non-finite numbers, private paths, naive datetimes, "
                "or unsupported values."
            ),
        ) from exc
    return f"{text}\n".encode()


def canonical_csv_bytes(
    frame: pd.DataFrame,
    *,
    columns: Sequence[str] | None = None,
) -> bytes:
    """Serialize a dataframe without changing declared column or row order."""

    selected = (
        tuple(str(column) for column in frame.columns) if columns is None else tuple(columns)
    )
    if len(selected) != len(set(selected)) or any(
        column not in frame.columns for column in selected
    ):
        raise _error(
            "SERIALIZATION_CSV_COLUMNS_INVALID",
            "CSV columns must be unique declared dataframe columns.",
            location="artifact.csv.columns",
            hint="Provide exact columns in the required output order.",
        )
    try:
        text = frame.loc[:, list(selected)].to_csv(
            None,
            index=False,
            lineterminator="\n",
            na_rep="NaN",
            float_format="%.17g",
            quoting=csv.QUOTE_MINIMAL,
            quotechar='"',
            doublequote=True,
            escapechar=None,
        )
    except (TypeError, ValueError, UnicodeError) as exc:
        raise _error(
            "SERIALIZATION_CSV_INVALID",
            f"Dataframe cannot be represented as canonical CSV: {exc}.",
            location="artifact.csv",
            hint="Use scalar tabular values and an explicit unique column order.",
        ) from exc
    assert isinstance(text, str)
    return text.encode("utf-8")


def _label_value(value: Any) -> Any:
    if pd.isna(value):
        return None
    return _json_value(value, location="stage.labels")


def stage_schema_record(snapshot: FrameSnapshot) -> dict[str, Any]:
    """Return exact structural, unit, identity, label, and non-finite stage evidence."""

    frame = snapshot.to_frame()
    metadata = {item.name: item for item in snapshot.column_metadata}
    columns = []
    nan_masks: dict[str, list[bool]] = {}
    positive_infinity_masks: dict[str, list[bool]] = {}
    negative_infinity_masks: dict[str, list[bool]] = {}
    for name in frame.columns:
        column = str(name)
        item = metadata[column]
        series = frame[column]
        columns.append(
            {
                "name": column,
                "dtype": str(series.dtype),
                "role": item.role.value,
                "unit": item.unit,
                "unitless": item.unitless,
            }
        )
        nan_masks[column] = [bool(value) for value in series.isna().tolist()]
        if pd.api.types.is_numeric_dtype(series.dtype):
            numeric = pd.to_numeric(series, errors="raise").to_numpy(
                dtype=float, na_value=np.nan
            )
            positive_infinity_masks[column] = [bool(value) for value in np.isposinf(numeric)]
            negative_infinity_masks[column] = [bool(value) for value in np.isneginf(numeric)]
        else:
            positive_infinity_masks[column] = [False] * len(series)
            negative_infinity_masks[column] = [False] * len(series)

    group_columns = tuple(
        item.name for item in snapshot.column_metadata if item.role.value == "group"
    )
    replicate_columns = tuple(
        item.name for item in snapshot.column_metadata if item.role.value == "replicate"
    )
    group_labels = [
        {column: _label_value(frame.iloc[index][column]) for column in group_columns}
        for index in range(len(frame))
    ]
    replicate_labels = [
        {column: _label_value(frame.iloc[index][column]) for column in replicate_columns}
        for index in range(len(frame))
    ]
    return {
        "stage": snapshot.stage,
        "lineage_id": snapshot.lineage_id,
        "shape": [len(frame), len(frame.columns)],
        "columns": columns,
        "source_row_ids": list(snapshot.source_row_ids),
        "group_columns": list(group_columns),
        "replicate_columns": list(replicate_columns),
        "group_labels": group_labels,
        "replicate_labels": replicate_labels,
        "masks": {
            "nan": nan_masks,
            "positive_infinity": positive_infinity_masks,
            "negative_infinity": negative_infinity_masks,
        },
    }


def stage_schema_bytes(snapshot: FrameSnapshot) -> bytes:
    return canonical_json_bytes(stage_schema_record(snapshot))


_SEVERITY_ORDER = {
    DiagnosticSeverity.ERROR: 0,
    DiagnosticSeverity.WARNING: 1,
    DiagnosticSeverity.INFO: 2,
}


def ordered_diagnostics(diagnostics: Iterable[Diagnostic]) -> tuple[Diagnostic, ...]:
    return tuple(
        sorted(
            diagnostics,
            key=lambda item: (
                _SEVERITY_ORDER[item.severity],
                item.code,
                item.stage,
                item.location or "",
                item.render(),
            ),
        )
    )


def diagnostics_json_bytes(diagnostics: Iterable[Diagnostic]) -> bytes:
    return canonical_json_bytes(
        {"diagnostics": [item.as_record() for item in ordered_diagnostics(diagnostics)]}
    )


def quality_markdown_bytes(
    diagnostics: Iterable[Diagnostic],
    *,
    title: str = "LabRecipe Quality Report",
) -> bytes:
    ordered = ordered_diagnostics(diagnostics)
    lines = [f"# {title}", "", f"Diagnostics: {len(ordered)}", ""]
    if not ordered:
        lines.extend(["No diagnostics.", ""])
    else:
        for item in ordered:
            lines.extend(
                [
                    f"## {item.severity.value.upper()} {item.code}",
                    "",
                    item.message,
                    "",
                    f"- Stage: {item.stage}",
                    f"- Location: {item.location or 'not specified'}",
                    f"- Count: {item.count if item.count is not None else 'not specified'}",
                    f"- Hint: {item.hint or 'none'}",
                    "",
                ]
            )
    return "\n".join(lines).encode("utf-8")


class EquivalencePolicy(BaseModel):
    """Exact logical checks plus reference-oriented floating tolerances."""

    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    artifact_id: str = Field(min_length=1)
    numeric_tolerances: Mapping[str, NumericTolerance]
    exact_schema: Literal[True] = True
    exact_order: Literal[True] = True
    exact_shape: Literal[True] = True
    exact_units: Literal[True] = True
    exact_groups: Literal[True] = True
    exact_masks: Literal[True] = True

    @field_validator("numeric_tolerances", mode="after")
    @classmethod
    def freeze_tolerances(
        cls, value: Mapping[str, NumericTolerance]
    ) -> Mapping[str, NumericTolerance]:
        return MappingProxyType(dict(value))

    @field_serializer("numeric_tolerances")
    def serialize_tolerances(
        self, value: Mapping[str, NumericTolerance]
    ) -> dict[str, dict[str, float]]:
        return {
            column: tolerance.model_dump(mode="json")
            for column, tolerance in value.items()
        }

    def as_record(self) -> dict[str, Any]:
        return self.model_dump(mode="json")


def _equivalence_failure(code: str, message: str, location: str) -> None:
    raise _error(
        code,
        message,
        location=location,
        hint="Regenerate the artifact from the same raw data, resolved recipe, and policy.",
    )


def validate_equivalence(
    reference: pd.DataFrame,
    candidate: pd.DataFrame,
    policy: EquivalencePolicy,
    *,
    reference_schema: Mapping[str, Any],
    candidate_schema: Mapping[str, Any],
) -> None:
    """Reject structural drift before applying per-column numerical tolerances."""

    if reference.shape != candidate.shape:
        _equivalence_failure(
            "EQUIVALENCE_SHAPE_MISMATCH",
            "Artifact shapes differ; broadcasting is forbidden.",
            policy.artifact_id,
        )
    if tuple(reference.columns) != tuple(candidate.columns):
        _equivalence_failure(
            "EQUIVALENCE_COLUMN_ORDER_MISMATCH",
            "Artifact column names or ordering differ.",
            policy.artifact_id,
        )
    if _json_value(reference_schema) != _json_value(candidate_schema):
        _equivalence_failure(
            "EQUIVALENCE_SCHEMA_MISMATCH",
            "Artifact dtype, unit, source-row, group, or non-finite mask evidence differs.",
            policy.artifact_id,
        )

    for column in reference.columns:
        reference_series = reference[column]
        candidate_series = candidate[column]
        if pd.api.types.is_float_dtype(reference_series.dtype) or pd.api.types.is_float_dtype(
            candidate_series.dtype
        ):
            tolerance = policy.numeric_tolerances.get(str(column))
            if tolerance is None:
                _equivalence_failure(
                    "EQUIVALENCE_TOLERANCE_MISSING",
                    f"Floating column {column!r} has no numeric tolerance.",
                    f"{policy.artifact_id}.{column}",
                )
            reference_values = reference_series.to_numpy(dtype=float)
            candidate_values = candidate_series.to_numpy(dtype=float)
            finite = np.isfinite(reference_values) & np.isfinite(candidate_values)
            if not np.all(
                np.isclose(
                    candidate_values[finite],
                    reference_values[finite],
                    rtol=tolerance.rtol,
                    atol=tolerance.atol,
                    equal_nan=False,
                )
            ):
                _equivalence_failure(
                    "EQUIVALENCE_NUMERIC_MISMATCH",
                    f"Floating column {column!r} exceeds its declared tolerance.",
                    f"{policy.artifact_id}.{column}",
                )
        elif not reference_series.equals(candidate_series):
            _equivalence_failure(
                "EQUIVALENCE_VALUE_MISMATCH",
                f"Exact column {column!r} differs.",
                f"{policy.artifact_id}.{column}",
            )
