"""Deterministic, non-mutating whole-dataset and group-local inspection."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

import numpy as np
import pandas as pd

from ..diagnostics import Diagnostic, DiagnosticSeverity, promote_warnings
from ..recipe.models import ColumnRole, ValidationPolicy
from .models import LoadedDataset


@dataclass(frozen=True, slots=True)
class ColumnInspection:
    name: str
    dtype: str
    missing_count: int
    missing_fraction: float
    nonfinite_count: int
    constant: bool

    def as_record(self) -> dict[str, str | int | float | bool]:
        return {
            "name": self.name,
            "dtype": self.dtype,
            "missing_count": self.missing_count,
            "missing_fraction": self.missing_fraction,
            "nonfinite_count": self.nonfinite_count,
            "constant": self.constant,
        }


@dataclass(frozen=True, slots=True)
class SamplingFacts:
    group: tuple[tuple[str, str], ...]
    axis: str
    count: int
    direction: Literal["ascending", "descending", "mixed", "insufficient"]
    monotonic: bool
    duplicate_count: int
    reset_count: int
    median_interval: float | None
    interval_mad: float | None
    gap_count: int

    def as_record(self) -> dict[str, Any]:
        return {
            "group": dict(self.group),
            "axis": self.axis,
            "count": self.count,
            "direction": self.direction,
            "monotonic": self.monotonic,
            "duplicate_count": self.duplicate_count,
            "reset_count": self.reset_count,
            "median_interval": self.median_interval,
            "interval_mad": self.interval_mad,
            "gap_count": self.gap_count,
        }


@dataclass(frozen=True, slots=True)
class InspectionReport:
    shape: tuple[int, int]
    column_order: tuple[str, ...]
    columns: tuple[ColumnInspection, ...]
    sampling: tuple[SamplingFacts, ...]
    group_cardinality: tuple[tuple[str, int], ...]
    diagnostics: tuple[Diagnostic, ...]

    def as_record(self) -> dict[str, Any]:
        return {
            "shape": list(self.shape),
            "column_order": list(self.column_order),
            "columns": [column.as_record() for column in self.columns],
            "sampling": [facts.as_record() for facts in self.sampling],
            "group_cardinality": dict(self.group_cardinality),
            "diagnostics": [diagnostic.as_record() for diagnostic in self.diagnostics],
        }


def _warning(
    code: str,
    message: str,
    *,
    location: str,
    count: int,
    details: dict[str, Any],
    hint: str,
) -> Diagnostic:
    return Diagnostic(
        code=code,
        severity=DiagnosticSeverity.WARNING,
        stage="inspect",
        message=message,
        location=location,
        count=count,
        details=details,
        hint=hint,
    )


def _source_rows(dataset: LoadedDataset, mask: pd.Series, limit: int = 5) -> list[int]:
    positions = np.flatnonzero(mask.to_numpy())[:limit]
    return [dataset.source_rows[int(position)] for position in positions]


def _group_label(names: tuple[str, ...], key: Any) -> tuple[tuple[str, str], ...]:
    values = key if isinstance(key, tuple) else (key,)
    return tuple(
        (name, "<missing>" if pd.isna(value) else str(value))
        for name, value in zip(names, values, strict=True)
    )


def _sampling(
    frame: pd.DataFrame,
    *,
    axis: str,
    group: tuple[tuple[str, str], ...],
    gap_factor: float,
) -> SamplingFacts:
    series = pd.to_numeric(frame[axis], errors="coerce")
    finite = series[np.isfinite(series.to_numpy(dtype=float, na_value=np.nan))]
    values = finite.to_numpy(dtype=float)
    duplicate_count = int(finite.duplicated(keep=False).sum())
    if len(values) < 2:
        return SamplingFacts(
            group, axis, len(values), "insufficient", False, duplicate_count, 0, None, None, 0
        )
    differences = np.diff(values)
    increasing = bool(np.all(differences > 0))
    decreasing = bool(np.all(differences < 0))
    if increasing:
        direction: Literal["ascending", "descending", "mixed", "insufficient"] = "ascending"
        reset_count = 0
    elif decreasing:
        direction = "descending"
        reset_count = 0
    else:
        direction = "mixed"
        trend = float(np.nanmedian(differences))
        reset_count = int(np.sum(differences < 0 if trend >= 0 else differences > 0))
    intervals = np.abs(differences[differences != 0])
    median = float(np.median(intervals)) if intervals.size else None
    mad = float(np.median(np.abs(intervals - median))) if median is not None else None
    gaps = int(np.sum(intervals > median * gap_factor)) if median and intervals.size else 0
    return SamplingFacts(
        group=group,
        axis=axis,
        count=len(values),
        direction=direction,
        monotonic=increasing or decreasing,
        duplicate_count=duplicate_count,
        reset_count=reset_count,
        median_interval=median,
        interval_mad=mad,
        gap_count=gaps,
    )


def inspect_dataset(
    dataset: LoadedDataset,
    policy: ValidationPolicy | None = None,
) -> InspectionReport:
    """Describe data quality and sampling while leaving values, order, and dtypes untouched."""

    policy = policy or ValidationPolicy()
    frame = dataset.frame
    diagnostics: list[Diagnostic] = []
    column_reports: list[ColumnInspection] = []
    for column in frame.columns:
        series = frame[column]
        missing = series.isna()
        missing_count = int(missing.sum())
        nonfinite_count = 0
        if pd.api.types.is_numeric_dtype(series):
            values = series.to_numpy(dtype=float, na_value=np.nan)
            nonfinite_count = int(np.sum(np.isinf(values)))
        constant = bool(series.nunique(dropna=False) <= 1)
        column_reports.append(
            ColumnInspection(
                name=str(column),
                dtype=str(series.dtype),
                missing_count=missing_count,
                missing_fraction=(missing_count / len(frame) if len(frame) else 0.0),
                nonfinite_count=nonfinite_count,
                constant=constant,
            )
        )
        if missing_count:
            diagnostics.append(
                _warning(
                    "COLUMN_MISSING_VALUES",
                    f"Column {column!r} contains missing values.",
                    location=f"columns.{column}",
                    count=missing_count,
                    details={"source_rows": _source_rows(dataset, missing)},
                    hint="Declare an explicit missing-data transform before analysis.",
                )
            )
        if nonfinite_count:
            infinite = pd.Series(np.isinf(series.to_numpy(dtype=float, na_value=np.nan)))
            diagnostics.append(
                _warning(
                    "COLUMN_NONFINITE_VALUES",
                    f"Column {column!r} contains infinite values.",
                    location=f"columns.{column}",
                    count=nonfinite_count,
                    details={"source_rows": _source_rows(dataset, infinite)},
                    hint="Declare an explicit non-finite handling policy.",
                )
            )
        if constant:
            diagnostics.append(
                _warning(
                    "COLUMN_CONSTANT",
                    f"Column {column!r} is constant.",
                    location=f"columns.{column}",
                    count=len(frame),
                    details={},
                    hint="Confirm this column carries useful experimental information.",
                )
            )

    duplicate_rows = frame.duplicated(keep=False)
    duplicate_count = int(duplicate_rows.sum())
    if duplicate_count:
        diagnostics.append(
            _warning(
                "ROW_DUPLICATE",
                "Duplicate rows were found.",
                location="rows",
                count=duplicate_count,
                details={"source_rows": _source_rows(dataset, duplicate_rows)},
                hint="Use an explicit duplicate-handling transform if removal is intended.",
            )
        )

    metadata = dataset.column_metadata
    axis_columns = tuple(item.name for item in metadata if item.role is ColumnRole.AXIS)
    group_columns = tuple(item.name for item in metadata if item.role is ColumnRole.GROUP)
    cardinality = tuple((name, int(frame[name].nunique(dropna=False))) for name in group_columns)
    if group_columns:
        grouper: str | list[str] = (
            group_columns[0] if len(group_columns) == 1 else list(group_columns)
        )
        groups = (
            (_group_label(group_columns, key), subset)
            for key, subset in frame.groupby(grouper, sort=False, dropna=False)
        )
    else:
        groups = (((), frame),)

    sampling: list[SamplingFacts] = []
    for group, subset in groups:
        group_location = ",".join(f"{name}={value}" for name, value in group) or "all"
        if len(subset) < policy.minimum_observations:
            diagnostics.append(
                _warning(
                    "OBSERVATIONS_INSUFFICIENT",
                    f"Group {group_location!r} has too few observations.",
                    location=f"groups.{group_location}",
                    count=len(subset),
                    details={"minimum": policy.minimum_observations},
                    hint="Acquire more observations or lower the explicit minimum.",
                )
            )
        for axis in axis_columns:
            facts = _sampling(subset, axis=axis, group=group, gap_factor=policy.gap_factor)
            sampling.append(facts)
            location = f"groups.{group_location}.{axis}"
            if facts.duplicate_count:
                diagnostics.append(
                    _warning(
                        "AXIS_DUPLICATE",
                        f"Axis {axis!r} contains duplicate coordinates.",
                        location=location,
                        count=facts.duplicate_count,
                        details={"group": dict(group)},
                        hint="Declare an explicit duplicate-axis policy.",
                    )
                )
            if facts.reset_count:
                diagnostics.append(
                    _warning(
                        "AXIS_NON_MONOTONIC",
                        f"Axis {axis!r} changes direction.",
                        location=location,
                        count=facts.reset_count,
                        details={"group": dict(group)},
                        hint="Inspect acquisition order or declare an explicit stable sort.",
                    )
                )
            if facts.interval_mad and facts.interval_mad > 0:
                diagnostics.append(
                    _warning(
                        "AXIS_IRREGULAR_SAMPLING",
                        f"Axis {axis!r} has irregular sampling intervals.",
                        location=location,
                        count=max(facts.count - 1, 0),
                        details={
                            "median_interval": facts.median_interval,
                            "interval_mad": facts.interval_mad,
                        },
                        hint="Use methods that support irregular sampling or resample explicitly.",
                    )
                )
            if facts.gap_count:
                diagnostics.append(
                    _warning(
                        "AXIS_GAP",
                        f"Axis {axis!r} contains large acquisition gaps.",
                        location=location,
                        count=facts.gap_count,
                        details={"gap_factor": policy.gap_factor},
                        hint="Review acquisition continuity before filtering or integration.",
                    )
                )

    promoted = promote_warnings(diagnostics, policy.promote_warnings)
    return InspectionReport(
        shape=(len(frame), len(frame.columns)),
        column_order=tuple(str(column) for column in frame.columns),
        columns=tuple(column_reports),
        sampling=tuple(sampling),
        group_cardinality=cardinality,
        diagnostics=promoted,
    )
