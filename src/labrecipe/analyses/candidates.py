"""Robust exploratory candidate scores without scientific overclaim."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Literal, NoReturn

import numpy as np
import pandas as pd
from pydantic import BaseModel, ConfigDict, Field

from ..diagnostics import Diagnostic, DiagnosticSeverity, JsonValue
from ..registry import AnalysisDescriptor
from ..transforms.grouping import GroupPartition, partition_snapshot
from ..transforms.models import FrameSnapshot, PointMask
from .common import AnalysisInvocation
from .models import AnalysisResult, AnalysisTable, MetricRecord
from .runner import AnalysisError

INTERPRETATION = "candidate_not_conclusion"


class RobustOutlierParams(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    signal: str = Field(min_length=1)
    threshold: float = Field(gt=0, allow_inf_nan=False)
    missing_policy: Literal["error", "exclude"]


class RobustChangeCandidateParams(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    signal: str = Field(min_length=1)
    axis: str = Field(min_length=1)
    threshold: float = Field(gt=0, allow_inf_nan=False)
    min_segment_size: int = Field(gt=0)
    missing_policy: Literal["error", "exclude"]


def outlier_columns(parameters: BaseModel) -> tuple[str, ...]:
    if not isinstance(parameters, RobustOutlierParams):
        raise TypeError("outlier columns require validated parameters")
    return (parameters.signal,)


def change_columns(parameters: BaseModel) -> tuple[str, ...]:
    if not isinstance(parameters, RobustChangeCandidateParams):
        raise TypeError("change columns require validated parameters")
    return (parameters.signal, parameters.axis)


def _diagnostic(
    code: str,
    message: str,
    invocation: AnalysisInvocation,
    partition: GroupPartition,
    *,
    severity: DiagnosticSeverity = DiagnosticSeverity.ERROR,
    details: Mapping[str, JsonValue] = {},
) -> Diagnostic:
    return Diagnostic(
        code=code,
        severity=severity,
        stage="analysis.candidates",
        message=message,
        location=invocation.location,
        count=1,
        details={
            "analysis_id": invocation.spec.id,
            "group": dict(partition.context.group_labels),
            "replicate": dict(partition.context.replicate_labels),
            **dict(details),
        },
        hint="Review candidate parameters, valid samples, and experimental context.",
    )


def _fail(
    code: str,
    message: str,
    invocation: AnalysisInvocation,
    partition: GroupPartition,
    *,
    details: Mapping[str, JsonValue] = {},
) -> NoReturn:
    raise AnalysisError(
        diagnostics=(_diagnostic(code, message, invocation, partition, details=details),),
        analysis_id=invocation.spec.id,
    )


def _mask_ids(
    masks: Sequence[PointMask], partition: GroupPartition, columns: set[str]
) -> tuple[int, ...]:
    result: list[int] = []
    allowed = frozenset(partition.context.source_row_ids)
    for mask in masks:
        if mask.kind not in {"missing", "nonfinite", "excluded"}:
            continue
        if mask.group_key and mask.group_key != partition.context.key:
            continue
        if mask.column is not None and mask.column not in columns:
            continue
        result.extend(row_id for row_id in mask.source_row_ids if row_id in allowed)
    return tuple(dict.fromkeys(result))


def _selection(
    snapshot: FrameSnapshot,
    partition: GroupPartition,
    columns: tuple[str, ...],
    policy: str,
    invocation: AnalysisInvocation,
) -> tuple[dict[str, np.ndarray], np.ndarray, tuple[int, ...], tuple[int, ...]]:
    frame = partition.to_frame()
    arrays: dict[str, np.ndarray] = {}
    invalid = np.zeros(len(frame), dtype=bool)
    for column in columns:
        if not pd.api.types.is_numeric_dtype(frame[column]):
            _fail(
                "CANDIDATE_COLUMN_NOT_NUMERIC",
                f"Candidate column {column!r} must be numeric.",
                invocation,
                partition,
                details={"column": column, "dtype": str(frame[column].dtype)},
            )
        arrays[column] = frame[column].to_numpy(dtype=float, na_value=np.nan)
        invalid |= ~np.isfinite(arrays[column])
    masked = _mask_ids(snapshot.masks, partition, set(columns))
    positions = {row_id: index for index, row_id in enumerate(partition.context.source_row_ids)}
    for row_id in masked:
        if row_id in positions:
            invalid[positions[row_id]] = True
    excluded = tuple(
        dict.fromkeys(
            (*masked, *(partition.context.source_row_ids[i] for i in np.flatnonzero(invalid)))
        )
    )
    if excluded and policy == "error":
        _fail(
            "CANDIDATE_SELECTED_VALUES_INVALID",
            "Selected candidate inputs contain missing, non-finite, or masked points.",
            invocation,
            partition,
            details={"source_row_ids": list(excluded), "columns": list(columns)},
        )
    valid = np.flatnonzero(~invalid)
    if not len(valid):
        _fail(
            "CANDIDATE_NO_VALID_VALUES",
            "No valid candidate inputs remain.",
            invocation,
            partition,
            details={"source_row_ids": list(excluded), "columns": list(columns)},
        )
    retained = tuple(partition.context.source_row_ids[index] for index in valid)
    return arrays, valid, retained, excluded


def _metric(
    snapshot: FrameSnapshot,
    invocation: AnalysisInvocation,
    partition: GroupPartition,
    *,
    method: str,
    columns: tuple[str, ...],
    units: Mapping[str, JsonValue],
    policy: str,
    retained: tuple[int, ...],
    excluded: tuple[int, ...],
    metric: str,
    value: JsonValue,
    details: Mapping[str, JsonValue],
    diagnostic_codes: tuple[str, ...],
) -> MetricRecord:
    return MetricRecord(
        analysis_id=invocation.spec.id,
        method=method,
        source_stage=snapshot.stage,
        source_lineage_id=snapshot.lineage_id,
        columns=columns,
        units=units,
        missing_policy=policy,
        exclusion_policy="selected_missing_nonfinite_masked",
        effective_n=len(retained),
        experimental_unit="row",
        aggregation="rows",
        assumptions=(
            "scores are exploratory candidates",
            "group and replicate boundaries are independent",
        ),
        diagnostic_codes=diagnostic_codes,
        group_key=partition.context.group_labels,
        replicate_key=partition.context.replicate_labels,
        source_row_ids=retained,
        excluded_source_row_ids=excluded,
        metric=metric,
        value=value,
        details=details,
    )


def _result(
    snapshot: FrameSnapshot,
    invocation: AnalysisInvocation,
    partition: GroupPartition,
    *,
    method: str,
    columns: tuple[str, ...],
    units: Mapping[str, JsonValue],
    policy: str,
    retained: tuple[int, ...],
    excluded: tuple[int, ...],
    records: tuple[MetricRecord, ...],
    tables: tuple[AnalysisTable, ...],
    diagnostic_codes: tuple[str, ...],
    diagnostics: tuple[Diagnostic, ...] = (),
) -> AnalysisResult:
    return AnalysisResult(
        analysis_id=invocation.spec.id,
        method=method,
        source_stage=snapshot.stage,
        source_lineage_id=snapshot.lineage_id,
        columns=columns,
        units=units,
        group_key=partition.context.group_labels,
        replicate_key=partition.context.replicate_labels,
        missing_policy=policy,
        exclusion_policy="selected_missing_nonfinite_masked",
        effective_n=len(retained),
        experimental_unit="row",
        aggregation="rows",
        assumptions=(
            "scores are exploratory candidates",
            "group and replicate boundaries are independent",
        ),
        diagnostic_codes=diagnostic_codes,
        source_row_ids=retained,
        excluded_source_row_ids=excluded,
        records=records,
        tables=tables,
        diagnostics=diagnostics,
    )


def robust_outlier_analysis(
    snapshot: FrameSnapshot, invocation: AnalysisInvocation, parameters: BaseModel
) -> tuple[AnalysisResult, ...]:
    assert isinstance(parameters, RobustOutlierParams)
    metadata = {item.name: item for item in snapshot.column_metadata}
    results: list[AnalysisResult] = []
    for partition in partition_snapshot(snapshot):
        arrays, valid, retained, excluded = _selection(
            snapshot,
            partition,
            (parameters.signal,),
            parameters.missing_policy,
            invocation,
        )
        values = arrays[parameters.signal][valid]
        median = float(np.median(values))
        mad = float(np.median(np.abs(values - median)))
        if mad == 0.0:
            _fail(
                "CANDIDATE_OUTLIER_ZERO_MAD",
                "Robust outlier score is undefined when MAD is zero.",
                invocation,
                partition,
                details={"signal": parameters.signal, "effective_n": len(values)},
            )
        scores = 0.67448975 * (values - median) / mad
        flags = np.abs(scores) >= parameters.threshold
        table = AnalysisTable(
            "robust_outlier_scores",
            ("source_row_id", "value", "score", "candidate"),
            tuple(
                {
                    "source_row_id": row_id,
                    "value": float(value),
                    "score": float(score),
                    "candidate": bool(flag),
                }
                for row_id, value, score, flag in zip(retained, values, scores, flags, strict=True)
            ),
        )
        diagnostic_codes = ("CANDIDATE_ROWS_EXCLUDED",) if excluded else ()
        details: dict[str, JsonValue] = {
            "interpretation": INTERPRETATION,
            "formula": "0.67448975 * (x - median) / MAD",
            "threshold": parameters.threshold,
            "median": median,
            "mad": mad,
            "candidate_source_row_ids": [
                row_id for row_id, flag in zip(retained, flags, strict=True) if flag
            ],
            "excluded_count": len(excluded),
        }
        record = _metric(
            snapshot,
            invocation,
            partition,
            method="robust_outlier",
            columns=(parameters.signal,),
            units={"signal": metadata[parameters.signal].unit, "score": "dimensionless"},
            policy=parameters.missing_policy,
            retained=retained,
            excluded=excluded,
            metric="robust_outlier_candidates",
            value=int(flags.sum()),
            details=details,
            diagnostic_codes=diagnostic_codes,
        )
        results.append(
            _result(
                snapshot,
                invocation,
                partition,
                method="robust_outlier",
                columns=(parameters.signal,),
                units={parameters.signal: metadata[parameters.signal].unit},
                policy=parameters.missing_policy,
                retained=retained,
                excluded=excluded,
                records=(record,),
                tables=(table,),
                diagnostic_codes=diagnostic_codes,
            )
        )
    return tuple(results)


def _contiguous_segments(valid: np.ndarray) -> tuple[np.ndarray, ...]:
    if not len(valid):
        return ()
    breaks = np.flatnonzero(np.diff(valid) > 1) + 1
    return tuple(part for part in np.split(valid, breaks) if len(part))


def robust_change_candidate_analysis(
    snapshot: FrameSnapshot, invocation: AnalysisInvocation, parameters: BaseModel
) -> tuple[AnalysisResult, ...]:
    assert isinstance(parameters, RobustChangeCandidateParams)
    metadata = {item.name: item for item in snapshot.column_metadata}
    results: list[AnalysisResult] = []
    for partition in partition_snapshot(snapshot):
        columns = (parameters.signal, parameters.axis)
        arrays, valid, retained, excluded = _selection(
            snapshot, partition, columns, parameters.missing_policy, invocation
        )
        retained_axis = arrays[parameters.axis][valid]
        differences = np.diff(retained_axis)
        if np.any(differences == 0.0):
            _fail(
                "CANDIDATE_AXIS_DUPLICATE",
                "Change-candidate axis values must be unique.",
                invocation,
                partition,
            )
        if np.any(differences < 0.0):
            _fail(
                "CANDIDATE_AXIS_NONMONOTONIC",
                "Change-candidate axis must be strictly increasing.",
                invocation,
                partition,
            )
        segments = _contiguous_segments(valid)
        eligible = tuple(
            segment for segment in segments if len(segment) >= 2 * parameters.min_segment_size
        )
        if not eligible:
            _fail(
                "CANDIDATE_CHANGE_TOO_SHORT",
                "No contiguous segment is long enough for the requested split size.",
                invocation,
                partition,
                details={
                    "effective_n": len(valid),
                    "min_segment_size": parameters.min_segment_size,
                    "segment_lengths": [len(segment) for segment in segments],
                },
            )
        score_rows: list[dict[str, JsonValue]] = []
        for segment_index, segment in enumerate(eligible):
            signal = arrays[parameters.signal][segment]
            full_mad = float(np.median(np.abs(signal - np.median(signal))))
            if full_mad == 0.0:
                _fail(
                    "CANDIDATE_CHANGE_ZERO_MAD",
                    "Change-candidate score is undefined when a segment MAD is zero.",
                    invocation,
                    partition,
                    details={"segment": segment_index, "segment_size": len(segment)},
                )
            scale = 1.4826 * full_mad
            for split in range(
                parameters.min_segment_size,
                len(segment) - parameters.min_segment_size + 1,
            ):
                left = signal[:split]
                right = signal[split:]
                score = (
                    np.sqrt(len(left) * len(right) / len(signal))
                    * abs(float(np.median(left) - np.median(right)))
                    / scale
                )
                left_position = int(segment[split - 1])
                right_position = int(segment[split])
                score_rows.append(
                    {
                        "segment": segment_index,
                        "left_source_row_id": partition.context.source_row_ids[left_position],
                        "right_source_row_id": partition.context.source_row_ids[right_position],
                        "axis_position": float(
                            (
                                arrays[parameters.axis][left_position]
                                + arrays[parameters.axis][right_position]
                            )
                            / 2.0
                        ),
                        "score": float(score),
                    }
                )
        best = max(score_rows, key=lambda row: float(row["score"]))
        best_score = float(best["score"])
        candidate = best_score >= parameters.threshold
        sensitivity = {
            "0.8": best_score >= parameters.threshold * 0.8,
            "1.0": candidate,
            "1.2": best_score >= parameters.threshold * 1.2,
        }
        diagnostics: tuple[Diagnostic, ...] = ()
        diagnostic_codes: tuple[str, ...] = ("CANDIDATE_ROWS_EXCLUDED",) if excluded else ()
        if not candidate:
            diagnostic_codes = (*diagnostic_codes, "CHANGE_NO_CANDIDATE")
            diagnostics = (
                _diagnostic(
                    "CHANGE_NO_CANDIDATE",
                    "No change candidate met the requested score threshold.",
                    invocation,
                    partition,
                    severity=DiagnosticSeverity.INFO,
                    details={"best_score": best_score, "threshold": parameters.threshold},
                ),
            )
        details: dict[str, JsonValue] = {
            "interpretation": INTERPRETATION,
            "formula": (
                "sqrt(n_left*n_right/n) * abs(median(left)-median(right)) / (1.4826*MAD(full))"
            ),
            "threshold": parameters.threshold,
            "min_segment_size": parameters.min_segment_size,
            "candidate": candidate,
            "candidate_split": dict(best) if candidate else None,
            "sensitivity_threshold_multipliers": sensitivity,
            "retained_source_row_ids": list(retained),
            "excluded_source_row_ids": list(excluded),
            "excluded_count": len(excluded),
            "contiguous_segment_source_rows": [
                [partition.context.source_row_ids[int(position)] for position in segment]
                for segment in segments
            ],
        }
        record = _metric(
            snapshot,
            invocation,
            partition,
            method="robust_change_candidate",
            columns=columns,
            units={
                "signal": metadata[parameters.signal].unit,
                "axis": metadata[parameters.axis].unit,
                "score": "dimensionless",
            },
            policy=parameters.missing_policy,
            retained=retained,
            excluded=excluded,
            metric="robust_change_candidate",
            value={"candidate": candidate, "best_score": best_score},
            details=details,
            diagnostic_codes=diagnostic_codes,
        )
        table = AnalysisTable(
            "change_candidate_scores",
            (
                "segment",
                "left_source_row_id",
                "right_source_row_id",
                "axis_position",
                "score",
            ),
            tuple(score_rows),
        )
        results.append(
            _result(
                snapshot,
                invocation,
                partition,
                method="robust_change_candidate",
                columns=columns,
                units={
                    parameters.signal: metadata[parameters.signal].unit,
                    parameters.axis: metadata[parameters.axis].unit,
                },
                policy=parameters.missing_policy,
                retained=retained,
                excluded=excluded,
                records=(record,),
                tables=(table,),
                diagnostic_codes=diagnostic_codes,
                diagnostics=diagnostics,
            )
        )
    return tuple(results)


ROBUST_OUTLIER_DESCRIPTOR = AnalysisDescriptor(
    "robust_outlier",
    RobustOutlierParams,
    robust_outlier_analysis,
    outlier_columns,
)

ROBUST_CHANGE_CANDIDATE_DESCRIPTOR = AnalysisDescriptor(
    "robust_change_candidate",
    RobustChangeCandidateParams,
    robust_change_candidate_analysis,
    change_columns,
)
