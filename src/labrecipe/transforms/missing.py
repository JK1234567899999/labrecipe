"""Explicit group-local missing and non-finite handling policies."""

from __future__ import annotations

from typing import Literal

import numpy as np
import pandas as pd
from pydantic import BaseModel, ConfigDict, Field, model_validator

from ..data.models import ColumnMetadata
from ..diagnostics import Diagnostic, DiagnosticSeverity
from ..errors import TransformError
from ..registry import ColumnSchema, ColumnSchemaEffect, TransformDescriptor
from .grouping import GroupContext
from .models import MethodEvidence, PointMask, TransformOutcome


class MissingParams(BaseModel):
    """Every choice that can change missing-value handling."""

    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    columns: tuple[str, ...] = Field(min_length=1)
    policy: Literal["error", "flag", "drop", "interpolate"]
    include_infinite: bool
    axis: str | None = None
    method: Literal["linear"] = "linear"
    max_gap_samples: int | None = Field(default=None, gt=0)
    max_gap_axis: float | None = Field(default=None, gt=0, allow_inf_nan=False)
    limit_area: Literal["inside"] = "inside"

    @model_validator(mode="after")
    def validate_policy(self) -> MissingParams:
        if len(set(self.columns)) != len(self.columns):
            raise ValueError("columns must be unique")
        if self.policy == "interpolate":
            if self.axis is None:
                raise ValueError("interpolation requires an explicit axis")
            if self.max_gap_samples is None:
                raise ValueError("interpolation requires max_gap_samples")
        return self


def _diagnostic(
    code: str,
    message: str,
    *,
    context: GroupContext,
    column: str | None = None,
    details: dict[str, object] | None = None,
) -> Diagnostic:
    return Diagnostic(
        code=code,
        severity=DiagnosticSeverity.ERROR,
        stage="transform.missing",
        message=message,
        location=f"columns.{column}" if column else "transforms.missing.handle",
        count=1,
        details={"group": dict(context.key), **(details or {})},
        hint="Choose an explicit valid policy, axis, and bounded gap limits.",
    )


def _fail(
    code: str,
    message: str,
    *,
    context: GroupContext,
    column: str | None = None,
    details: dict[str, object] | None = None,
) -> None:
    raise TransformError(
        diagnostics=[
            _diagnostic(
                code,
                message,
                context=context,
                column=column,
                details=details,
            )
        ]
    )


def _row_ids(mask: np.ndarray, context: GroupContext) -> tuple[int, ...]:
    return tuple(context.source_row_ids[index] for index in np.flatnonzero(mask))


def _masks_for_column(
    series: pd.Series, include_infinite: bool
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    missing = series.isna().to_numpy(dtype=bool)
    positive = np.zeros(len(series), dtype=bool)
    negative = np.zeros(len(series), dtype=bool)
    if include_infinite and pd.api.types.is_numeric_dtype(series):
        values = series.to_numpy(dtype=float, na_value=np.nan)
        positive = np.isposinf(values)
        negative = np.isneginf(values)
    nonfinite = positive | negative
    return missing, nonfinite, positive, negative


def _contiguous_runs(mask: np.ndarray) -> tuple[tuple[int, int], ...]:
    positions = np.flatnonzero(mask)
    if not positions.size:
        return ()
    starts = positions[np.r_[True, np.diff(positions) > 1]]
    ends = positions[np.r_[np.diff(positions) > 1, True]]
    return tuple(zip(starts.tolist(), ends.tolist(), strict=True))


def _schema(
    schema: tuple[ColumnSchema, ...], parameters: BaseModel
) -> tuple[ColumnSchema, ...]:
    assert isinstance(parameters, MissingParams)
    names = {item.name for item in schema}
    referenced = (*parameters.columns, *((parameters.axis,) if parameters.axis else ()))
    missing = [name for name in referenced if name not in names]
    if missing:
        raise ValueError(f"missing input columns: {', '.join(missing)}")
    return schema


def _row_semantics(parameters: BaseModel) -> Literal["preserve", "filter", "reorder"]:
    assert isinstance(parameters, MissingParams)
    return "filter" if parameters.policy == "drop" else "preserve"


def handle_missing(
    frame: pd.DataFrame,
    context: GroupContext,
    parameters: BaseModel,
    metadata: tuple[ColumnMetadata, ...],
) -> TransformOutcome:
    """Apply one explicit policy to one already isolated group/replicate partition."""

    del metadata
    assert isinstance(parameters, MissingParams)
    unknown = [column for column in parameters.columns if column not in frame]
    if unknown:
        _fail(
            "MISSING_COLUMN_UNKNOWN",
            f"Missing-value columns do not exist: {', '.join(unknown)}.",
            context=context,
            details={"columns": unknown},
        )
    masks: list[PointMask] = []
    bad_by_column: dict[str, np.ndarray] = {}
    before: dict[str, dict[str, int]] = {}
    for column in parameters.columns:
        missing, nonfinite, positive, negative = _masks_for_column(
            frame[column], parameters.include_infinite
        )
        bad_by_column[column] = missing | nonfinite
        before[column] = {
            "missing": int(missing.sum()),
            "nonfinite": int(nonfinite.sum()),
            "positive_infinity": int(positive.sum()),
            "negative_infinity": int(negative.sum()),
        }
        missing_ids = _row_ids(missing, context)
        nonfinite_ids = _row_ids(nonfinite, context)
        if missing_ids:
            masks.append(PointMask("missing", missing_ids, column, context.key))
        if nonfinite_ids:
            masks.append(PointMask("nonfinite", nonfinite_ids, column, context.key))
    any_bad = (
        np.logical_or.reduce(tuple(bad_by_column.values()))
        if bad_by_column
        else np.zeros(len(frame), dtype=bool)
    )
    affected_ids = _row_ids(any_bad, context)
    if parameters.policy == "error" and affected_ids:
        _fail(
            "MISSING_VALUES_PRESENT",
            "Missing or selected non-finite values are present.",
            context=context,
            details={"source_row_ids": list(affected_ids), "before": before},
        )

    changed = frame.copy(deep=True)
    output_ids = context.source_row_ids
    after = {column: dict(counts) for column, counts in before.items()}
    run_lengths: dict[str, list[int]] = {column: [] for column in parameters.columns}
    maximum_axis_gap: float | None = None
    filled_maximum_axis_gap: float | None = None
    if parameters.policy == "flag":
        for column, bad in bad_by_column.items():
            ids = _row_ids(bad, context)
            if ids:
                masks.append(PointMask("flagged", ids, column, context.key))
    elif parameters.policy == "drop":
        keep = ~any_bad
        changed = changed.loc[keep].reset_index(drop=True)
        output_ids = _row_ids(keep, context)
        if affected_ids:
            masks.append(PointMask("excluded", affected_ids, None, context.key))
        after = {
            column: {
                "missing": 0,
                "nonfinite": 0,
                "positive_infinity": 0,
                "negative_infinity": 0,
            }
            for column in parameters.columns
        }
    elif parameters.policy == "interpolate":
        assert parameters.axis is not None
        assert parameters.max_gap_samples is not None
        if parameters.axis not in frame:
            _fail(
                "MISSING_AXIS_UNKNOWN",
                f"Interpolation axis {parameters.axis!r} does not exist.",
                context=context,
                column=parameters.axis,
            )
        if not pd.api.types.is_numeric_dtype(frame[parameters.axis]):
            _fail(
                "MISSING_AXIS_NON_NUMERIC",
                "Interpolation axis must be numeric.",
                context=context,
                column=parameters.axis,
            )
        axis = frame[parameters.axis].to_numpy(dtype=float, na_value=np.nan)
        if not np.all(np.isfinite(axis)):
            _fail(
                "MISSING_AXIS_NONFINITE",
                "Interpolation axis must contain only finite values.",
                context=context,
                column=parameters.axis,
            )
        if len(axis) > 1 and not np.all(np.diff(axis) > 0):
            _fail(
                "MISSING_AXIS_NOT_INCREASING_UNIQUE",
                "Interpolation axis must be strictly increasing and unique.",
                context=context,
                column=parameters.axis,
            )
        rejected: dict[str, list[int]] = {}
        for column, bad in bad_by_column.items():
            if not bad.any():
                continue
            if not pd.api.types.is_numeric_dtype(frame[column]):
                _fail(
                    "MISSING_INTERPOLATION_NON_NUMERIC",
                    "Interpolation target must be numeric.",
                    context=context,
                    column=column,
                )
            values = frame[column].to_numpy(dtype=float, na_value=np.nan).copy()
            filled_positions: list[int] = []
            rejected_positions: list[int] = []
            for start, end in _contiguous_runs(bad):
                run_length = end - start + 1
                run_lengths[column].append(run_length)
                interior = start > 0 and end < len(values) - 1
                axis_gap = float(axis[end + 1] - axis[start - 1]) if interior else None
                if axis_gap is not None:
                    maximum_axis_gap = (
                        axis_gap
                        if maximum_axis_gap is None
                        else max(maximum_axis_gap, axis_gap)
                    )
                within_axis = (
                    parameters.max_gap_axis is None
                    or (axis_gap is not None and axis_gap <= parameters.max_gap_axis)
                )
                allowed = interior and run_length <= parameters.max_gap_samples and within_axis
                if not allowed:
                    rejected_positions.extend(range(start, end + 1))
                    continue
                target = np.arange(start, end + 1)
                values[target] = np.interp(
                    axis[target],
                    (axis[start - 1], axis[end + 1]),
                    (values[start - 1], values[end + 1]),
                )
                filled_positions.extend(target.tolist())
                if axis_gap is not None:
                    filled_maximum_axis_gap = (
                        axis_gap
                        if filled_maximum_axis_gap is None
                        else max(filled_maximum_axis_gap, axis_gap)
                    )
            if rejected_positions:
                rejected[column] = [context.source_row_ids[index] for index in rejected_positions]
            if filled_positions:
                changed[column] = values
                masks.append(
                    PointMask(
                        "imputed",
                        tuple(context.source_row_ids[index] for index in filled_positions),
                        column,
                        context.key,
                    )
                )
                after[column] = {
                    "missing": 0,
                    "nonfinite": 0,
                    "positive_infinity": 0,
                    "negative_infinity": 0,
                }
        if rejected:
            _fail(
                "MISSING_GAP_UNFILLED",
                "One or more gaps violate interpolation bounds or touch an endpoint.",
                context=context,
                details={"rejected_source_row_ids": rejected, "run_lengths": run_lengths},
            )
        for column in parameters.columns:
            values = changed[column]
            remaining_missing = values.isna().to_numpy()
            remaining_nonfinite = (
                ~np.isfinite(values.to_numpy(dtype=float, na_value=np.nan))
                & ~remaining_missing
            )
            if remaining_missing.any() or remaining_nonfinite.any():
                _fail(
                    "MISSING_OUTPUT_NONFINITE",
                    "Interpolation left missing or non-finite target values.",
                    context=context,
                    column=column,
                )

    evidence = MethodEvidence(
        "missing_handling",
        {
            "group": dict(context.key),
            "policy": parameters.policy,
            "columns": list(parameters.columns),
            "include_infinite": parameters.include_infinite,
            "before": before,
            "after": after,
            "affected_source_row_ids": list(affected_ids),
            "run_lengths": run_lengths,
            "maximum_axis_gap": maximum_axis_gap,
            "filled_maximum_axis_gap": filled_maximum_axis_gap,
            "retained_fraction": len(output_ids) / len(frame) if len(frame) else 1.0,
        },
    )
    return TransformOutcome(
        changed,
        output_ids,
        masks=tuple(masks),
        evidence=(evidence,),
    )


def missing_descriptor() -> TransformDescriptor:
    return TransformDescriptor(
        name="missing.handle",
        parameter_model=MissingParams,
        callable=handle_missing,
        row_semantics=_row_semantics,
        schema_effect=ColumnSchemaEffect("preserve", resolver=_schema),
        input_parameter_fields=(),
        preconditions=("declared columns", "bounded group-local gaps"),
    )
