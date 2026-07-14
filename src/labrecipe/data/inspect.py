"""Deterministic, non-mutating whole-dataset and group-local inspection."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

import numpy as np
import pandas as pd

from ..diagnostics import Diagnostic, DiagnosticSeverity, promote_warnings
from ..recipe.models import ColumnRole, ValidationPolicy
from .models import LoadedDataset, SourceLocation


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
    interval_unit: str
    interval_mad: float | None
    irregular_count: int
    gap_count: int
    duplicate_locations: tuple[SourceLocation, ...]
    reset_locations: tuple[SourceLocation, ...]
    irregular_locations: tuple[SourceLocation, ...]
    gap_locations: tuple[SourceLocation, ...]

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
            "interval_unit": self.interval_unit,
            "interval_mad": self.interval_mad,
            "irregular_count": self.irregular_count,
            "gap_count": self.gap_count,
            "duplicate_locations": [item.as_record() for item in self.duplicate_locations],
            "reset_locations": [item.as_record() for item in self.reset_locations],
            "irregular_locations": [item.as_record() for item in self.irregular_locations],
            "gap_locations": [item.as_record() for item in self.gap_locations],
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


def _source_locations(
    dataset: LoadedDataset, mask: pd.Series, limit: int = 5
) -> list[SourceLocation]:
    positions = np.flatnonzero(mask.to_numpy())[:limit]
    return [dataset.source_locations[int(position)] for position in positions]


def _location_details(locations: list[SourceLocation]) -> dict[str, Any]:
    return {
        "source_rows": [item.physical_start_line for item in locations],
        "source_locations": [item.as_record() for item in locations],
    }


def _representative_locations(
    indices: pd.Index,
    location_by_index: dict[Any, SourceLocation],
    *,
    limit: int = 5,
) -> tuple[SourceLocation, ...]:
    return tuple(location_by_index[index] for index in indices[:limit])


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
    interval_unit: str,
    group: tuple[tuple[str, str], ...],
    gap_factor: float,
    location_by_index: dict[Any, SourceLocation],
) -> SamplingFacts:
    source = frame[axis]
    if pd.api.types.is_datetime64_any_dtype(source):
        finite = source[source.notna()]
        nanoseconds = np.asarray([pd.Timestamp(value).value for value in finite], dtype=np.int64)
        values = (
            (nanoseconds - nanoseconds[0]) / 1_000_000_000
            if nanoseconds.size
            else np.asarray([], dtype=float)
        )
    else:
        numeric = pd.to_numeric(source, errors="coerce")
        finite = numeric[np.isfinite(numeric.to_numpy(dtype=float, na_value=np.nan))]
        values = finite.to_numpy(dtype=float)
    duplicate_count = int(finite.duplicated(keep=False).sum())
    duplicate_locations = _representative_locations(
        finite.index[finite.duplicated(keep=False)], location_by_index
    )
    if len(values) < 2:
        return SamplingFacts(
            group=group,
            axis=axis,
            count=len(values),
            direction="insufficient",
            monotonic=False,
            duplicate_count=duplicate_count,
            reset_count=0,
            median_interval=None,
            interval_unit=interval_unit,
            interval_mad=None,
            irregular_count=0,
            gap_count=0,
            duplicate_locations=duplicate_locations,
            reset_locations=(),
            irregular_locations=(),
            gap_locations=(),
        )
    differences = np.diff(values)
    increasing = bool(np.all(differences > 0))
    decreasing = bool(np.all(differences < 0))
    if increasing:
        direction: Literal["ascending", "descending", "mixed", "insufficient"] = "ascending"
        reset_mask = np.zeros(len(differences), dtype=bool)
    elif decreasing:
        direction = "descending"
        reset_mask = np.zeros(len(differences), dtype=bool)
    else:
        direction = "mixed"
        trend = float(np.nanmedian(differences))
        reset_mask = differences < 0 if trend >= 0 else differences > 0
    reset_count = int(np.sum(reset_mask))
    reset_locations = _representative_locations(
        finite.index[1:][reset_mask], location_by_index
    )
    nonzero = differences != 0
    intervals = np.abs(differences[nonzero])
    interval_indices = finite.index[1:][nonzero]
    median = float(np.median(intervals)) if intervals.size else None
    mad = float(np.median(np.abs(intervals - median))) if median is not None else None
    irregular_mask = (
        ~np.isclose(intervals, median, rtol=1e-12, atol=0.0)
        if median is not None
        else np.zeros(len(intervals), dtype=bool)
    )
    irregular_count = int(np.sum(irregular_mask))
    gap_mask = (
        intervals > median * gap_factor
        if median and intervals.size
        else np.zeros(len(intervals), dtype=bool)
    )
    gaps = int(np.sum(gap_mask))
    return SamplingFacts(
        group=group,
        axis=axis,
        count=len(values),
        direction=direction,
        monotonic=increasing or decreasing,
        duplicate_count=duplicate_count,
        reset_count=reset_count,
        median_interval=median,
        interval_unit=interval_unit,
        interval_mad=mad,
        irregular_count=irregular_count,
        gap_count=gaps,
        duplicate_locations=duplicate_locations,
        reset_locations=reset_locations,
        irregular_locations=_representative_locations(
            interval_indices[irregular_mask], location_by_index
        ),
        gap_locations=_representative_locations(interval_indices[gap_mask], location_by_index),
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
            locations = _source_locations(dataset, missing)
            diagnostics.append(
                _warning(
                    "COLUMN_MISSING_VALUES",
                    f"Column {column!r} contains missing values.",
                    location=f"columns.{column}",
                    count=missing_count,
                    details=_location_details(locations),
                    hint="Declare an explicit missing-data transform before analysis.",
                )
            )
        if nonfinite_count:
            infinite = pd.Series(np.isinf(series.to_numpy(dtype=float, na_value=np.nan)))
            locations = _source_locations(dataset, infinite)
            diagnostics.append(
                _warning(
                    "COLUMN_NONFINITE_VALUES",
                    f"Column {column!r} contains infinite values.",
                    location=f"columns.{column}",
                    count=nonfinite_count,
                    details=_location_details(locations),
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
        locations = _source_locations(dataset, duplicate_rows)
        diagnostics.append(
            _warning(
                "ROW_DUPLICATE",
                "Duplicate rows were found.",
                location="rows",
                count=duplicate_count,
                details=_location_details(locations),
                hint="Use an explicit duplicate-handling transform if removal is intended.",
            )
        )

    metadata = dataset.column_metadata
    metadata_by_name = {item.name: item for item in metadata}
    location_by_index = dict(zip(frame.index, dataset.source_locations, strict=True))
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
            axis_metadata = metadata_by_name[axis]
            interval_unit = (
                "s"
                if pd.api.types.is_datetime64_any_dtype(subset[axis])
                else axis_metadata.unit or "1"
            )
            facts = _sampling(
                subset,
                axis=axis,
                interval_unit=interval_unit,
                group=group,
                gap_factor=policy.gap_factor,
                location_by_index=location_by_index,
            )
            sampling.append(facts)
            location = f"groups.{group_location}.{axis}"
            if facts.duplicate_count:
                diagnostics.append(
                    _warning(
                        "AXIS_DUPLICATE",
                        f"Axis {axis!r} contains duplicate coordinates.",
                        location=location,
                        count=facts.duplicate_count,
                        details={
                            "group": dict(group),
                            "source_locations": [
                                item.as_record() for item in facts.duplicate_locations
                            ],
                        },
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
                        details={
                            "group": dict(group),
                            "source_locations": [
                                item.as_record() for item in facts.reset_locations
                            ],
                        },
                        hint="Inspect acquisition order or declare an explicit stable sort.",
                    )
                )
            if facts.irregular_count:
                diagnostics.append(
                    _warning(
                        "AXIS_IRREGULAR_SAMPLING",
                        f"Axis {axis!r} has irregular sampling intervals.",
                        location=location,
                        count=facts.irregular_count,
                        details={
                            "median_interval": facts.median_interval,
                            "interval_unit": facts.interval_unit,
                            "interval_mad": facts.interval_mad,
                            "source_locations": [
                                item.as_record() for item in facts.irregular_locations
                            ],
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
                        details={
                            "gap_factor": policy.gap_factor,
                            "interval_unit": facts.interval_unit,
                            "source_locations": [
                                item.as_record() for item in facts.gap_locations
                            ],
                        },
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
