"""Dimensionally valid, group-safe, evidence-bearing summary analyses."""

from __future__ import annotations

from collections import OrderedDict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from itertools import pairwise
from typing import Literal

import numpy as np
import pandas as pd
from pydantic import BaseModel, ConfigDict, field_validator, model_validator

from ..diagnostics import Diagnostic, DiagnosticSeverity, JsonValue
from ..recipe.models import ColumnRole
from ..registry import AnalysisDescriptor
from ..transforms.grouping import GroupPartition, partition_snapshot
from ..transforms.models import FrameSnapshot, PointMask
from ..units import parse_unit
from .common import AnalysisInvocation, ordered_union
from .models import AnalysisResult, AnalysisTable, MetricRecord
from .runner import AnalysisError

SummaryMetric = Literal[
    "count",
    "min",
    "max",
    "range",
    "mean",
    "median",
    "sample_std",
    "mad",
    "quantiles",
    "extrema",
    "area",
    "gradient",
]
QuantileMethod = Literal[
    "linear",
    "lower",
    "higher",
    "midpoint",
    "nearest",
]


class SummaryParams(BaseModel):
    """Every scientifically meaningful summary choice is explicit and frozen."""

    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    signals: tuple[str, ...]
    axis: str | None
    metrics: tuple[SummaryMetric, ...]
    quantiles: tuple[float, ...]
    quantile_method: QuantileMethod
    mad_scale: Literal["raw", "normal"]
    missing_policy: Literal["error", "exclude"]
    gap_policy: Literal["error", "segment"]
    group_columns: tuple[str, ...]
    replicate_columns: tuple[str, ...]
    aggregation: Literal["rows", "replicate_then_group"]
    replicate_reducer: Literal["mean", "median"] | None = None
    group_dispersion: Literal["sample_std", "mad_raw", "mad_normal"] | None = None

    @field_validator("signals", "metrics", "group_columns", "replicate_columns")
    @classmethod
    def unique_nonempty_items(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        if len(value) != len(set(value)):
            raise ValueError("summary tuple choices must be unique")
        if any(not item for item in value):
            raise ValueError("summary tuple choices must not contain empty strings")
        return value

    @field_validator("quantiles")
    @classmethod
    def valid_quantiles(cls, value: tuple[float, ...]) -> tuple[float, ...]:
        if len(value) != len(set(value)):
            raise ValueError("quantiles must be unique")
        if any(not np.isfinite(item) or item < 0.0 or item > 1.0 for item in value):
            raise ValueError("quantiles must be finite values in [0, 1]")
        return value

    @model_validator(mode="after")
    def complete_policy(self) -> SummaryParams:
        if not self.signals:
            raise ValueError("summary requires at least one signal")
        if not self.metrics:
            raise ValueError("summary requires at least one metric")
        if ("quantiles" in self.metrics) != bool(self.quantiles):
            raise ValueError("quantiles must be supplied exactly when requested")
        axis_metrics = {"extrema", "area", "gradient"}
        if axis_metrics.intersection(self.metrics) and self.axis is None:
            raise ValueError("extrema, area, and gradient require an axis")
        if self.aggregation == "replicate_then_group":
            if not self.replicate_columns:
                raise ValueError("replicate aggregation requires replicate columns")
            if self.replicate_reducer is None or self.group_dispersion is None:
                raise ValueError(
                    "replicate aggregation requires a reducer and group dispersion"
                )
        elif self.replicate_reducer is not None or self.group_dispersion is not None:
            raise ValueError("row aggregation must not declare replicate reducers")
        return self


@dataclass(frozen=True, slots=True)
class _MetricValue:
    metric: str
    value: JsonValue
    unit: str
    details: Mapping[str, JsonValue]


@dataclass(frozen=True, slots=True)
class _SignalCalculation:
    signal: str
    values: tuple[_MetricValue, ...]
    tables: tuple[AnalysisTable, ...]
    source_row_ids: tuple[int, ...]
    excluded_source_row_ids: tuple[int, ...]
    diagnostic_codes: tuple[str, ...]
    segment_boundaries: tuple[tuple[int, int], ...]
    contributing_row_count: int


def summary_columns(parameters: BaseModel) -> tuple[str, ...]:
    if not isinstance(parameters, SummaryParams):
        raise TypeError("summary columns require validated summary parameters")
    axis = () if parameters.axis is None else (parameters.axis,)
    return ordered_union(
        parameters.signals,
        axis,
        parameters.group_columns,
        parameters.replicate_columns,
    )


def _diagnostic(
    code: str,
    message: str,
    invocation: AnalysisInvocation,
    *,
    partition: GroupPartition | None = None,
    details: Mapping[str, JsonValue] = {},
) -> Diagnostic:
    return Diagnostic(
        code=code,
        severity=DiagnosticSeverity.ERROR,
        stage="analysis.summary",
        message=message,
        location=invocation.location,
        count=1,
        details={
            "analysis_id": invocation.spec.id,
            "group": {} if partition is None else dict(partition.context.group_labels),
            "replicate": (
                {} if partition is None else dict(partition.context.replicate_labels)
            ),
            **dict(details),
        },
        hint="Correct summary policies, grouping, units, or method-specific input data.",
    )


def _fail(
    code: str,
    message: str,
    invocation: AnalysisInvocation,
    *,
    partition: GroupPartition | None = None,
    details: Mapping[str, JsonValue] = {},
) -> None:
    raise AnalysisError(
        diagnostics=(
            _diagnostic(
                code,
                message,
                invocation,
                partition=partition,
                details=details,
            ),
        ),
        analysis_id=invocation.spec.id,
    )


def _metadata(snapshot: FrameSnapshot) -> dict[str, object]:
    return {item.name: item for item in snapshot.column_metadata}


def _unit_text(unit: str | None) -> str:
    return "dimensionless" if unit is None else unit


def _derived_unit(
    signal_unit: str | None,
    axis_unit: str | None,
    operator: Literal["multiply", "divide"],
    invocation: AnalysisInvocation,
    partition: GroupPartition,
) -> str:
    try:
        signal = parse_unit(_unit_text(signal_unit))
        axis = parse_unit(_unit_text(axis_unit))
        return str(signal * axis if operator == "multiply" else signal / axis)
    except Exception as exc:
        _fail(
            "SUMMARY_UNIT_DERIVATION_INVALID",
            f"Could not derive {operator} unit: {exc}.",
            invocation,
            partition=partition,
            details={"signal_unit": signal_unit, "axis_unit": axis_unit},
        )
    raise AssertionError("unreachable")


def _mask_applies(mask: PointMask, partition: GroupPartition, columns: set[str]) -> bool:
    group_matches = not mask.group_key or mask.group_key == partition.context.key
    column_matches = mask.column is None or mask.column in columns
    return group_matches and column_matches


def _masked_ids(
    masks: Sequence[PointMask],
    partition: GroupPartition,
    columns: set[str],
) -> tuple[int, ...]:
    excluded: list[int] = []
    for mask in masks:
        if mask.kind not in {"missing", "nonfinite", "excluded"}:
            continue
        if _mask_applies(mask, partition, columns):
            excluded.extend(mask.source_row_ids)
    return tuple(dict.fromkeys(excluded))


def _numeric(
    series: pd.Series,
    *,
    column: str,
    kind: Literal["signal", "axis"],
    invocation: AnalysisInvocation,
    partition: GroupPartition,
) -> np.ndarray:
    if not pd.api.types.is_numeric_dtype(series):
        _fail(
            f"SUMMARY_{kind.upper()}_NOT_NUMERIC",
            f"Summary {kind} column {column!r} must be numeric.",
            invocation,
            partition=partition,
            details={"column": column, "dtype": str(series.dtype)},
        )
    return series.to_numpy(dtype=float, na_value=np.nan)


def _validate_axis(
    values: np.ndarray,
    invocation: AnalysisInvocation,
    partition: GroupPartition,
) -> None:
    differences = np.diff(values)
    if np.any(differences == 0.0):
        _fail(
            "SUMMARY_AXIS_DUPLICATE",
            "Summary axis contains duplicate values.",
            invocation,
            partition=partition,
        )
    if differences.size and not (np.all(differences > 0.0) or np.all(differences < 0.0)):
        _fail(
            "SUMMARY_AXIS_NONMONOTONIC",
            "Summary axis must be strictly monotonic within each partition.",
            invocation,
            partition=partition,
        )


def _segments(
    valid_positions: np.ndarray,
    axis_values: np.ndarray | None,
    gap_factor: float,
    source_row_ids: tuple[int, ...],
    excluded_source_row_ids: tuple[int, ...],
) -> tuple[
    tuple[np.ndarray, ...],
    tuple[tuple[int, int], ...],
    tuple[tuple[int, int], ...],
]:
    acquisition_breaks: set[int] = set()
    boundaries: list[tuple[int, int]] = []
    if axis_values is not None and len(valid_positions) >= 3:
        valid_axis = axis_values[valid_positions]
        intervals = np.abs(np.diff(valid_axis))
        median_interval = float(np.median(intervals))
        if median_interval > 0.0:
            gap_indices = np.flatnonzero(intervals > median_interval * gap_factor)
            for index in gap_indices:
                left = int(valid_positions[index])
                right = int(valid_positions[index + 1])
                acquisition_breaks.add(left)
                boundaries.append((left, right))
    masked_breaks: set[int] = set()
    masked_boundaries: list[tuple[int, int]] = []
    current_ids = frozenset(source_row_ids)
    absent_excluded = tuple(
        row_id for row_id in excluded_source_row_ids if row_id not in current_ids
    )
    for left, right in pairwise(valid_positions):
        left_id = source_row_ids[int(left)]
        right_id = source_row_ids[int(right)]
        lower, upper = sorted((left_id, right_id))
        if any(lower < row_id < upper for row_id in absent_excluded):
            masked_breaks.add(int(left))
            masked_boundaries.append((int(left), int(right)))
    segments: list[list[int]] = []
    for position in valid_positions.tolist():
        if (
            not segments
            or position != segments[-1][-1] + 1
            or segments[-1][-1] in acquisition_breaks
            or segments[-1][-1] in masked_breaks
        ):
            segments.append([position])
        else:
            segments[-1].append(position)
    return (
        tuple(np.asarray(item, dtype=int) for item in segments),
        tuple(boundaries),
        tuple(masked_boundaries),
    )


def _metric_values(
    signal_values: np.ndarray,
    axis_values: np.ndarray | None,
    row_ids: tuple[int, ...],
    valid_positions: np.ndarray,
    segments: tuple[np.ndarray, ...],
    acquisition_positions: tuple[tuple[int, int], ...],
    masked_gap_positions: tuple[tuple[int, int], ...],
    *,
    signal_unit: str | None,
    axis_unit: str | None,
    parameters: SummaryParams,
    invocation: AnalysisInvocation,
    partition: GroupPartition,
) -> tuple[tuple[_MetricValue, ...], tuple[AnalysisTable, ...]]:
    valid_signal = signal_values[valid_positions]
    valid_axis = None if axis_values is None else axis_values[valid_positions]
    signal_unit_text = _unit_text(signal_unit)
    metric_values: list[_MetricValue] = []
    tables: list[AnalysisTable] = []
    boundaries = [
        {"left_source_row_id": row_ids[left], "right_source_row_id": row_ids[right]}
        for left, right in acquisition_positions
    ]
    masked_boundaries = [
        {"left_source_row_id": row_ids[left], "right_source_row_id": row_ids[right]}
        for left, right in masked_gap_positions
    ]
    segment_rows = [
        {
            "start_source_row_id": row_ids[int(segment[0])],
            "end_source_row_id": row_ids[int(segment[-1])],
            "point_count": len(segment),
        }
        for segment in segments
    ]
    common_details: dict[str, JsonValue] = {
        "segments": segment_rows,
        "acquisition_gap_boundaries": boundaries,
        "transform_excluded_gap_boundaries": masked_boundaries,
        "gap_factor": invocation.gap_factor,
        "quantile_method": parameters.quantile_method,
        "mad_scale": parameters.mad_scale,
    }
    for metric in parameters.metrics:
        if metric == "count":
            metric_values.append(
                _MetricValue("count", len(valid_signal), "dimensionless", common_details)
            )
        elif metric == "min":
            metric_values.append(
                _MetricValue(
                    "min", float(np.min(valid_signal)), signal_unit_text, common_details
                )
            )
        elif metric == "max":
            metric_values.append(
                _MetricValue(
                    "max", float(np.max(valid_signal)), signal_unit_text, common_details
                )
            )
        elif metric == "range":
            value = float(np.max(valid_signal) - np.min(valid_signal))
            metric_values.append(_MetricValue("range", value, signal_unit_text, common_details))
        elif metric == "mean":
            metric_values.append(
                _MetricValue(
                    "mean", float(np.mean(valid_signal)), signal_unit_text, common_details
                )
            )
        elif metric == "median":
            metric_values.append(
                _MetricValue(
                    "median",
                    float(np.median(valid_signal)),
                    signal_unit_text,
                    common_details,
                )
            )
        elif metric == "sample_std":
            if len(valid_signal) < 2:
                _fail(
                    "SUMMARY_SAMPLE_STD_TOO_SHORT",
                    "Sample standard deviation requires at least two values.",
                    invocation,
                    partition=partition,
                )
            metric_values.append(
                _MetricValue(
                    "sample_std",
                    float(np.std(valid_signal, ddof=1)),
                    signal_unit_text,
                    {**common_details, "ddof": 1},
                )
            )
        elif metric == "mad":
            raw = float(np.median(np.abs(valid_signal - np.median(valid_signal))))
            factor = 1.0 if parameters.mad_scale == "raw" else 1.4826
            metric_values.append(
                _MetricValue(
                    "mad",
                    raw * factor,
                    signal_unit_text,
                    {**common_details, "scale_factor": factor},
                )
            )
        elif metric == "quantiles":
            for quantile in parameters.quantiles:
                value = float(
                    np.quantile(
                        valid_signal,
                        quantile,
                        method=parameters.quantile_method,
                    )
                )
                metric_values.append(
                    _MetricValue(
                        f"quantile_{quantile:g}",
                        value,
                        signal_unit_text,
                        {**common_details, "quantile": quantile},
                    )
                )
        elif metric == "extrema":
            assert valid_axis is not None
            for name, index in (
                ("extrema_min", int(np.argmin(valid_signal))),
                ("extrema_max", int(np.argmax(valid_signal))),
            ):
                position = int(valid_positions[index])
                metric_values.append(
                    _MetricValue(
                        name,
                        {
                            "signal_value": float(valid_signal[index]),
                            "axis_value": float(valid_axis[index]),
                            "source_row_id": row_ids[position],
                        },
                        signal_unit_text,
                        {**common_details, "axis_unit": _unit_text(axis_unit)},
                    )
                )
        elif metric == "area":
            if any(len(segment) < 2 for segment in segments):
                _fail(
                    "SUMMARY_SEGMENT_TOO_SHORT",
                    "Every area segment requires at least two values.",
                    invocation,
                    partition=partition,
                )
            assert axis_values is not None
            areas = [
                float(np.trapezoid(signal_values[segment], axis_values[segment]))
                for segment in segments
            ]
            area_unit = _derived_unit(
                signal_unit, axis_unit, "multiply", invocation, partition
            )
            metric_values.append(
                _MetricValue(
                    "area",
                    float(np.sum(areas)),
                    area_unit,
                    {**common_details, "segment_areas": areas},
                )
            )
        elif metric == "gradient":
            if any(len(segment) < 2 for segment in segments):
                _fail(
                    "SUMMARY_SEGMENT_TOO_SHORT",
                    "Every gradient segment requires at least two values.",
                    invocation,
                    partition=partition,
                )
            assert axis_values is not None
            gradient_rows: list[dict[str, JsonValue]] = []
            gradients: list[float] = []
            for segment_index, segment in enumerate(segments):
                values = np.gradient(signal_values[segment], axis_values[segment])
                for position, value in zip(segment, values, strict=True):
                    gradient = float(value)
                    gradients.append(gradient)
                    gradient_rows.append(
                        {
                            "source_row_id": row_ids[int(position)],
                            "axis": float(axis_values[int(position)]),
                            "gradient": gradient,
                            "segment": segment_index,
                        }
                    )
            gradient_unit = _derived_unit(
                signal_unit, axis_unit, "divide", invocation, partition
            )
            metric_values.append(
                _MetricValue(
                    "gradient",
                    gradients,
                    gradient_unit,
                    {
                        **common_details,
                        "mean": float(np.mean(gradients)),
                        "min": float(np.min(gradients)),
                        "max": float(np.max(gradients)),
                    },
                )
            )
            tables.append(
                AnalysisTable(
                    "gradient_values",
                    ("source_row_id", "axis", "gradient", "segment"),
                    tuple(gradient_rows),
                )
            )
    return tuple(metric_values), tuple(tables)


def _calculate_signal(
    snapshot: FrameSnapshot,
    partition: GroupPartition,
    signal: str,
    parameters: SummaryParams,
    invocation: AnalysisInvocation,
) -> _SignalCalculation:
    frame = partition.to_frame()
    metadata = {item.name: item for item in snapshot.column_metadata}
    signal_values = _numeric(
        frame[signal],
        column=signal,
        kind="signal",
        invocation=invocation,
        partition=partition,
    )
    axis_values = (
        None
        if parameters.axis is None
        else _numeric(
            frame[parameters.axis],
            column=parameters.axis,
            kind="axis",
            invocation=invocation,
            partition=partition,
        )
    )
    relevant_columns = {signal}
    if parameters.axis is not None:
        relevant_columns.add(parameters.axis)
    masked_ids = _masked_ids(snapshot.masks, partition, relevant_columns)
    id_to_position = {
        row_id: position for position, row_id in enumerate(partition.context.source_row_ids)
    }
    invalid = ~np.isfinite(signal_values)
    if axis_values is not None:
        invalid |= ~np.isfinite(axis_values)
    for row_id in masked_ids:
        if row_id in id_to_position:
            invalid[id_to_position[row_id]] = True
    current_invalid_ids = tuple(
        partition.context.source_row_ids[index] for index in np.flatnonzero(invalid)
    )
    excluded_ids = tuple(dict.fromkeys((*masked_ids, *current_invalid_ids)))
    if current_invalid_ids and parameters.missing_policy == "error":
        _fail(
            "SUMMARY_MISSING_VALUES",
            "Summary input contains missing, non-finite, or excluded values.",
            invocation,
            partition=partition,
            details={"source_row_ids": list(current_invalid_ids), "signal": signal},
        )
    valid_positions = np.flatnonzero(~invalid)
    if not len(valid_positions):
        _fail(
            "SUMMARY_NO_VALID_VALUES",
            "No valid values remain for summary calculation.",
            invocation,
            partition=partition,
            details={"signal": signal, "source_row_ids": list(excluded_ids)},
        )
    axis_metrics = {"extrema", "area", "gradient"}.intersection(parameters.metrics)
    if axis_metrics:
        assert axis_values is not None
        _validate_axis(axis_values[valid_positions], invocation, partition)
    calculus = bool({"area", "gradient"}.intersection(parameters.metrics))
    segment_axis = axis_values if calculus else None
    segments, acquisition_positions, masked_gap_positions = _segments(
        valid_positions,
        segment_axis,
        invocation.gap_factor,
        partition.context.source_row_ids,
        excluded_ids,
    )
    internal_missing_gap = len(segments) > 1
    if calculus and parameters.gap_policy == "error" and internal_missing_gap:
        boundary_rows = [
            [partition.context.source_row_ids[left], partition.context.source_row_ids[right]]
            for left, right in acquisition_positions
        ]
        _fail(
            "SUMMARY_INTERNAL_GAP",
            "Summary calculus would cross an internal missing or acquisition gap.",
            invocation,
            partition=partition,
            details={
                "excluded_source_row_ids": list(excluded_ids),
                "acquisition_gap_boundaries": boundary_rows,
                "transform_excluded_gap_boundaries": [
                    [
                        partition.context.source_row_ids[left],
                        partition.context.source_row_ids[right],
                    ]
                    for left, right in masked_gap_positions
                ],
            },
        )
    signal_meta = metadata[signal]
    axis_meta = None if parameters.axis is None else metadata[parameters.axis]
    values, tables = _metric_values(
        signal_values,
        axis_values,
        partition.context.source_row_ids,
        valid_positions,
        segments,
        acquisition_positions,
        masked_gap_positions,
        signal_unit=signal_meta.unit,
        axis_unit=None if axis_meta is None else axis_meta.unit,
        parameters=parameters,
        invocation=invocation,
        partition=partition,
    )
    segment_boundaries = tuple(
        (
            partition.context.source_row_ids[int(segment[0])],
            partition.context.source_row_ids[int(segment[-1])],
        )
        for segment in segments
    )
    return _SignalCalculation(
        signal,
        values,
        tables,
        tuple(partition.context.source_row_ids[index] for index in valid_positions),
        excluded_ids,
        ("SUMMARY_ROWS_EXCLUDED",) if excluded_ids else (),
        segment_boundaries,
        len(valid_positions),
    )


def _record(
    calculation: _SignalCalculation,
    metric: _MetricValue,
    snapshot: FrameSnapshot,
    invocation: AnalysisInvocation,
    parameters: SummaryParams,
    partition: GroupPartition,
    *,
    effective_n: int,
    experimental_unit: str,
    aggregation: str,
    group_key: tuple[tuple[str, str], ...] | None = None,
    replicate_key: tuple[tuple[str, str], ...] | None = None,
    value: JsonValue | None = None,
    details: Mapping[str, JsonValue] | None = None,
) -> MetricRecord:
    metadata = {item.name: item for item in snapshot.column_metadata}
    columns = (calculation.signal,) + (() if parameters.axis is None else (parameters.axis,))
    return MetricRecord(
        analysis_id=invocation.spec.id,
        method="summary",
        source_stage=snapshot.stage,
        source_lineage_id=snapshot.lineage_id,
        columns=columns,
        units={
            "signal": metadata[calculation.signal].unit,
            "axis": None if parameters.axis is None else metadata[parameters.axis].unit,
            "value": metric.unit,
        },
        missing_policy=parameters.missing_policy,
        exclusion_policy="missing_nonfinite_transform_excluded",
        effective_n=effective_n,
        experimental_unit=experimental_unit,
        aggregation=aggregation,
        assumptions=(
            "group and replicate boundaries are independent",
            "axis calculus is segment-local",
        ),
        diagnostic_codes=calculation.diagnostic_codes,
        group_key=(
            partition.context.group_labels if group_key is None else group_key
        ),
        replicate_key=(
            partition.context.replicate_labels if replicate_key is None else replicate_key
        ),
        source_row_ids=calculation.source_row_ids,
        excluded_source_row_ids=calculation.excluded_source_row_ids,
        metric=metric.metric,
        value=metric.value if value is None else value,
        details=metric.details if details is None else details,
    )


def _row_results(
    snapshot: FrameSnapshot,
    partitions: tuple[GroupPartition, ...],
    parameters: SummaryParams,
    invocation: AnalysisInvocation,
) -> tuple[AnalysisResult, ...]:
    results: list[AnalysisResult] = []
    metadata = _metadata(snapshot)
    for partition in partitions:
        for signal in parameters.signals:
            calculation = _calculate_signal(
                snapshot, partition, signal, parameters, invocation
            )
            records = tuple(
                _record(
                    calculation,
                    metric,
                    snapshot,
                    invocation,
                    parameters,
                    partition,
                    effective_n=calculation.contributing_row_count,
                    experimental_unit="row",
                    aggregation="rows",
                )
                for metric in calculation.values
            )
            columns = (signal,) + (() if parameters.axis is None else (parameters.axis,))
            results.append(
                AnalysisResult(
                    analysis_id=invocation.spec.id,
                    method="summary",
                    source_stage=snapshot.stage,
                    source_lineage_id=snapshot.lineage_id,
                    columns=columns,
                    units={column: metadata[column].unit for column in columns},
                    group_key=partition.context.group_labels,
                    replicate_key=partition.context.replicate_labels,
                    missing_policy=parameters.missing_policy,
                    exclusion_policy="missing_nonfinite_transform_excluded",
                    effective_n=calculation.contributing_row_count,
                    experimental_unit="row",
                    aggregation="rows",
                    assumptions=(
                        "group and replicate boundaries are independent",
                        "axis calculus is segment-local",
                    ),
                    diagnostic_codes=calculation.diagnostic_codes,
                    source_row_ids=calculation.source_row_ids,
                    excluded_source_row_ids=calculation.excluded_source_row_ids,
                    records=records,
                    tables=calculation.tables,
                )
            )
    return tuple(results)


def _reduced_value(metric: _MetricValue) -> float:
    if isinstance(metric.value, int | float):
        return float(metric.value)
    if metric.metric.startswith("extrema_") and isinstance(metric.value, Mapping):
        value = metric.value["signal_value"]
        assert isinstance(value, int | float)
        return float(value)
    if metric.metric == "gradient" and isinstance(metric.value, Sequence):
        return float(np.mean(np.asarray(metric.value, dtype=float)))
    raise TypeError(f"metric {metric.metric!r} cannot be aggregated across replicates")


def _dispersion(values: np.ndarray, method: str) -> float:
    if method == "sample_std":
        return float(np.std(values, ddof=1))
    raw = float(np.median(np.abs(values - np.median(values))))
    return raw if method == "mad_raw" else raw * 1.4826


def _replicate_results(
    snapshot: FrameSnapshot,
    partitions: tuple[GroupPartition, ...],
    parameters: SummaryParams,
    invocation: AnalysisInvocation,
) -> tuple[AnalysisResult, ...]:
    grouped: OrderedDict[tuple[tuple[str, str], ...], list[GroupPartition]] = OrderedDict()
    for partition in partitions:
        grouped.setdefault(partition.context.group_labels, []).append(partition)
    metadata = _metadata(snapshot)
    results: list[AnalysisResult] = []
    assert parameters.replicate_reducer is not None
    assert parameters.group_dispersion is not None
    for group_key, group_partitions in grouped.items():
        if len(group_partitions) < 2 and parameters.group_dispersion == "sample_std":
            _fail(
                "SUMMARY_REPLICATE_DISPERSION_TOO_SHORT",
                "Sample standard deviation across replicates requires at least two replicates.",
                invocation,
                partition=group_partitions[0],
            )
        for signal in parameters.signals:
            calculations = tuple(
                _calculate_signal(snapshot, partition, signal, parameters, invocation)
                for partition in group_partitions
            )
            records: list[MetricRecord] = []
            for metric_index, first_metric in enumerate(calculations[0].values):
                replicate_values = np.asarray(
                    [
                        _reduced_value(calculation.values[metric_index])
                        for calculation in calculations
                    ],
                    dtype=float,
                )
                center = (
                    float(np.mean(replicate_values))
                    if parameters.replicate_reducer == "mean"
                    else float(np.median(replicate_values))
                )
                dispersion = _dispersion(replicate_values, parameters.group_dispersion)
                combined = _SignalCalculation(
                    signal=signal,
                    values=(first_metric,),
                    tables=(),
                    source_row_ids=tuple(
                        dict.fromkeys(
                            row_id
                            for calculation in calculations
                            for row_id in calculation.source_row_ids
                        )
                    ),
                    excluded_source_row_ids=tuple(
                        dict.fromkeys(
                            row_id
                            for calculation in calculations
                            for row_id in calculation.excluded_source_row_ids
                        )
                    ),
                    diagnostic_codes=tuple(
                        dict.fromkeys(
                            code
                            for calculation in calculations
                            for code in calculation.diagnostic_codes
                        )
                    ),
                    segment_boundaries=tuple(
                        boundary
                        for calculation in calculations
                        for boundary in calculation.segment_boundaries
                    ),
                    contributing_row_count=sum(
                        item.contributing_row_count for item in calculations
                    ),
                )
                details = {
                    **dict(first_metric.details),
                    "replicate_reducer": parameters.replicate_reducer,
                    "group_dispersion": parameters.group_dispersion,
                    "group_dispersion_value": dispersion,
                    "replicate_values": replicate_values.tolist(),
                    "replicate_keys": [
                        dict(partition.context.replicate_labels)
                        for partition in group_partitions
                    ],
                    "contributing_row_count": combined.contributing_row_count,
                }
                records.append(
                    _record(
                        combined,
                        first_metric,
                        snapshot,
                        invocation,
                        parameters,
                        group_partitions[0],
                        effective_n=len(calculations),
                        experimental_unit="replicate",
                        aggregation="replicate_then_group",
                        group_key=group_key,
                        replicate_key=(),
                        value=center,
                        details=details,
                    )
                )
            source_row_ids = tuple(
                dict.fromkeys(row_id for item in calculations for row_id in item.source_row_ids)
            )
            excluded_ids = tuple(
                dict.fromkeys(
                    row_id
                    for item in calculations
                    for row_id in item.excluded_source_row_ids
                )
            )
            codes = tuple(
                dict.fromkeys(code for item in calculations for code in item.diagnostic_codes)
            )
            columns = (signal,) + (() if parameters.axis is None else (parameters.axis,))
            results.append(
                AnalysisResult(
                    analysis_id=invocation.spec.id,
                    method="summary",
                    source_stage=snapshot.stage,
                    source_lineage_id=snapshot.lineage_id,
                    columns=columns,
                    units={column: metadata[column].unit for column in columns},
                    group_key=group_key,
                    replicate_key=(),
                    missing_policy=parameters.missing_policy,
                    exclusion_policy="missing_nonfinite_transform_excluded",
                    effective_n=len(calculations),
                    experimental_unit="replicate",
                    aggregation="replicate_then_group",
                    assumptions=(
                        "replicates are equally weighted experimental units",
                        "row summaries are calculated inside each replicate first",
                    ),
                    diagnostic_codes=codes,
                    source_row_ids=source_row_ids,
                    excluded_source_row_ids=excluded_ids,
                    records=tuple(records),
                )
            )
    return tuple(results)


def summary_analysis(
    snapshot: FrameSnapshot,
    invocation: AnalysisInvocation,
    parameters: BaseModel,
) -> tuple[AnalysisResult, ...]:
    """Calculate explicit summaries without pooling declared experimental units."""

    if not isinstance(parameters, SummaryParams):
        raise TypeError("summary analysis requires SummaryParams")
    declared_groups = tuple(
        item.name for item in snapshot.column_metadata if item.role is ColumnRole.GROUP
    )
    declared_replicates = tuple(
        item.name
        for item in snapshot.column_metadata
        if item.role is ColumnRole.REPLICATE
    )
    if parameters.group_columns != declared_groups:
        _fail(
            "SUMMARY_GROUP_COLUMNS_MISMATCH",
            "Summary group columns must exactly match the source-stage roles.",
            invocation,
            details={
                "submitted": list(parameters.group_columns),
                "declared": list(declared_groups),
            },
        )
    if parameters.replicate_columns != declared_replicates:
        _fail(
            "SUMMARY_REPLICATE_COLUMNS_MISMATCH",
            "Summary replicate columns must exactly match the source-stage roles.",
            invocation,
            details={
                "submitted": list(parameters.replicate_columns),
                "declared": list(declared_replicates),
            },
        )
    partitions = partition_snapshot(snapshot)
    if parameters.aggregation == "rows":
        return _row_results(snapshot, partitions, parameters, invocation)
    return _replicate_results(snapshot, partitions, parameters, invocation)


SUMMARY_DESCRIPTOR = AnalysisDescriptor(
    name="summary",
    parameter_model=SummaryParams,
    callable=summary_analysis,
    column_resolver=summary_columns,
)
