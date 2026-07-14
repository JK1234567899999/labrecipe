"""Transparent polynomial and rolling-quantile baseline transforms."""

from __future__ import annotations

from typing import Literal, NoReturn

import numpy as np
import pandas as pd
from pydantic import BaseModel, ConfigDict, Field, model_validator

from ..data.models import ColumnMetadata
from ..diagnostics import Diagnostic, DiagnosticSeverity
from ..errors import TransformError
from ..recipe.models import ColumnRole
from ..registry import ColumnSchema, ColumnSchemaEffect, TransformDescriptor
from ..units import parse_unit
from .grouping import GroupContext
from .models import MethodEvidence, PointMask, TransformOutcome


class FitRange(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    minimum: float = Field(allow_inf_nan=False)
    maximum: float = Field(allow_inf_nan=False)

    @model_validator(mode="after")
    def validate_bounds(self) -> FitRange:
        if self.minimum > self.maximum:
            raise ValueError("fit range minimum must not exceed maximum")
        return self


class PolynomialBaselineParams(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    axis_column: str = Field(min_length=1)
    signal_column: str = Field(min_length=1)
    baseline_column: str = Field(min_length=1)
    corrected_column: str = Field(min_length=1)
    degree: int = Field(ge=0)
    fit_ranges: tuple[FitRange, ...] | None = None
    nan_policy: Literal["error", "omit_fit"]

    @model_validator(mode="after")
    def validate_outputs_and_ranges(self) -> PolynomialBaselineParams:
        names = (
            self.axis_column,
            self.signal_column,
            self.baseline_column,
            self.corrected_column,
        )
        if len(set(names)) != len(names):
            raise ValueError("axis, signal, baseline, and corrected columns must be distinct")
        if self.fit_ranges is not None:
            if not self.fit_ranges:
                raise ValueError("fit_ranges must not be empty when provided")
            for previous, current in zip(
                self.fit_ranges, self.fit_ranges[1:], strict=False
            ):
                if current.minimum <= previous.maximum:
                    raise ValueError("fit_ranges must be ordered and non-overlapping")
        return self


class RollingQuantileBaselineParams(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    signal_column: str = Field(min_length=1)
    baseline_column: str = Field(min_length=1)
    corrected_column: str = Field(min_length=1)
    window: int = Field(gt=0)
    quantile: float = Field(ge=0, le=1, allow_inf_nan=False)
    center: bool
    min_periods: int = Field(gt=0)
    edge_policy: Literal["partial", "nan"]
    nan_policy: Literal["error", "propagate"]

    @model_validator(mode="after")
    def validate_configuration(self) -> RollingQuantileBaselineParams:
        if self.window % 2 == 0:
            raise ValueError("window must be odd")
        if self.min_periods > self.window:
            raise ValueError("min_periods must not exceed window")
        if len({self.signal_column, self.baseline_column, self.corrected_column}) != 3:
            raise ValueError("signal, baseline, and corrected columns must be distinct")
        return self


def _fail(
    code: str,
    message: str,
    *,
    context: GroupContext,
    column: str,
    details: dict[str, object] | None = None,
) -> NoReturn:
    raise TransformError(
        diagnostics=(
            Diagnostic(
                code=code,
                severity=DiagnosticSeverity.ERROR,
                stage="transform.baseline",
                message=message,
                location=f"columns.{column}",
                count=1,
                details={"group": dict(context.key), **(details or {})},
                hint="Use explicit finite fit data, outputs, ranges, windows, and NaN policy.",
            ),
        ),
        group_key=context.key,
    )


def _metadata(
    metadata: tuple[ColumnMetadata, ...], name: str
) -> ColumnMetadata | None:
    return next((item for item in metadata if item.name == name), None)


def _numeric(frame: pd.DataFrame, column: str, context: GroupContext) -> np.ndarray:
    if column not in frame:
        _fail(
            "BASELINE_COLUMN_UNKNOWN",
            f"Column {column!r} does not exist.",
            context=context,
            column=column,
        )
    if not pd.api.types.is_numeric_dtype(frame[column].dtype):
        _fail(
            "BASELINE_COLUMN_NON_NUMERIC",
            f"Column {column!r} must be numeric.",
            context=context,
            column=column,
            details={"dtype": str(frame[column].dtype)},
        )
    return frame[column].to_numpy(dtype=float, na_value=np.nan)


def _source_ids(mask: np.ndarray, context: GroupContext) -> tuple[int, ...]:
    return tuple(context.source_row_ids[int(index)] for index in np.flatnonzero(mask))


def _output_metadata(
    metadata: tuple[ColumnMetadata, ...],
    signal: ColumnMetadata,
    baseline_column: str,
    corrected_column: str,
    dtype: str,
) -> tuple[ColumnMetadata, ...]:
    return (
        *metadata,
        ColumnMetadata(
            baseline_column,
            signal.role,
            dtype,
            signal.unit,
            signal.unitless,
            signal.compatible_with,
        ),
        ColumnMetadata(
            corrected_column,
            signal.role,
            dtype,
            signal.unit,
            signal.unitless,
            signal.compatible_with,
        ),
    )


def _check_outputs(
    frame: pd.DataFrame,
    baseline_column: str,
    corrected_column: str,
    context: GroupContext,
) -> None:
    collisions = [
        column for column in (baseline_column, corrected_column) if column in frame
    ]
    if collisions:
        _fail(
            "BASELINE_OUTPUT_COLLISION",
            "Baseline output columns must not overwrite existing data.",
            context=context,
            column=collisions[0],
            details={"columns": collisions},
        )


def _summary(values: np.ndarray, axis: np.ndarray | None) -> dict[str, float | int | None]:
    finite = np.isfinite(values)
    result: dict[str, float | int | None] = {
        "finite_count": int(finite.sum()),
        "minimum": float(np.min(values[finite])) if finite.any() else None,
        "maximum": float(np.max(values[finite])) if finite.any() else None,
        "area": None,
    }
    if axis is not None:
        paired = finite & np.isfinite(axis)
        positions = np.flatnonzero(paired)
        if positions.size >= 2:
            boundaries = np.flatnonzero(np.diff(positions) > 1) + 1
            segments = np.split(positions, boundaries)
            areas = [
                float(np.trapezoid(values[segment], axis[segment]))
                for segment in segments
                if segment.size >= 2
            ]
            result["area"] = float(sum(areas)) if areas else None
    return result


def _deltas(
    original: dict[str, float | int | None],
    corrected: dict[str, float | int | None],
) -> dict[str, float | None]:
    output: dict[str, float | None] = {}
    for key in ("minimum", "maximum", "area"):
        left = original[key]
        right = corrected[key]
        output[key] = (
            float(right) - float(left) if left is not None and right is not None else None
        )
    return output


def _residual_summary(values: np.ndarray) -> dict[str, float | int | None]:
    finite = values[np.isfinite(values)]
    if not finite.size:
        return {"count": 0, "rmse": None, "median": None, "mad": None}
    median = float(np.median(finite))
    return {
        "count": int(finite.size),
        "rmse": float(np.sqrt(np.mean(finite**2))),
        "median": median,
        "mad": float(np.median(np.abs(finite - median))),
    }


def _unit_expression(item: ColumnMetadata) -> str:
    return "dimensionless" if item.unitless else str(item.unit)


def _coefficient_units(
    signal: ColumnMetadata, axis: ColumnMetadata, degree: int
) -> list[str]:
    signal_unit = parse_unit(_unit_expression(signal))
    axis_unit = parse_unit(_unit_expression(axis))
    return [
        str(signal_unit / axis_unit**power)
        for power in range(degree, -1, -1)
    ]


def polynomial_baseline(
    frame: pd.DataFrame,
    context: GroupContext,
    parameters: BaseModel,
    metadata: tuple[ColumnMetadata, ...],
) -> TransformOutcome:
    assert isinstance(parameters, PolynomialBaselineParams)
    _check_outputs(
        frame, parameters.baseline_column, parameters.corrected_column, context
    )
    axis_metadata = _metadata(metadata, parameters.axis_column)
    signal_metadata = _metadata(metadata, parameters.signal_column)
    if axis_metadata is None or signal_metadata is None:
        missing = (
            parameters.axis_column if axis_metadata is None else parameters.signal_column
        )
        _fail(
            "BASELINE_COLUMN_UNKNOWN",
            f"Column {missing!r} has no metadata.",
            context=context,
            column=missing,
        )
    assert axis_metadata is not None and signal_metadata is not None
    axis = _numeric(frame, parameters.axis_column, context)
    signal = _numeric(frame, parameters.signal_column, context)
    finite_axis = np.isfinite(axis)
    finite_signal = np.isfinite(signal)
    finite_rows = finite_axis & finite_signal
    invalid_rows = ~finite_rows
    if parameters.nan_policy == "error" and invalid_rows.any():
        _fail(
            "BASELINE_NONFINITE",
            "Polynomial baseline axis and signal must be finite under nan_policy=error.",
            context=context,
            column=parameters.signal_column,
            details={"source_row_ids": list(_source_ids(invalid_rows, context))},
        )
    finite_axis_values = axis[finite_axis]
    if finite_axis_values.size > 1 and np.any(np.diff(finite_axis_values) <= 0):
        _fail(
            "BASELINE_AXIS_NOT_INCREASING",
            "Polynomial baseline axis must be finite, unique, and strictly increasing.",
            context=context,
            column=parameters.axis_column,
        )
    range_mask = np.ones(len(frame), dtype=bool)
    if parameters.fit_ranges is not None:
        range_mask[:] = False
        for fit_range in parameters.fit_ranges:
            range_mask |= (axis >= fit_range.minimum) & (axis <= fit_range.maximum)
    candidate_mask = range_mask
    excluded_fit = candidate_mask & invalid_rows
    fit_mask = candidate_mask & finite_rows
    fit_count = int(fit_mask.sum())
    if fit_count <= parameters.degree:
        _fail(
            "BASELINE_FIT_INSUFFICIENT",
            "Polynomial fit_count must be greater than degree.",
            context=context,
            column=parameters.signal_column,
            details={"fit_count": fit_count, "degree": parameters.degree},
        )
    design = np.vander(axis[fit_mask], N=parameters.degree + 1, increasing=False)
    coefficients, _, rank, singular_values = np.linalg.lstsq(
        design, signal[fit_mask], rcond=None
    )
    if int(rank) < parameters.degree + 1:
        _fail(
            "BASELINE_FIT_RANK_DEFICIENT",
            "Polynomial least-squares design is rank deficient.",
            context=context,
            column=parameters.axis_column,
            details={"rank": int(rank), "required_rank": parameters.degree + 1},
        )
    condition_number = float(np.linalg.cond(design))
    if not np.isfinite(condition_number):
        _fail(
            "BASELINE_FIT_RANK_DEFICIENT",
            "Polynomial least-squares condition number is non-finite.",
            context=context,
            column=parameters.axis_column,
        )
    baseline = np.full(len(frame), np.nan, dtype=float)
    baseline[finite_rows] = np.polyval(coefficients, axis[finite_rows])
    corrected = signal - baseline
    corrected[invalid_rows] = np.nan
    changed = frame.copy(deep=True)
    changed[parameters.baseline_column] = baseline
    changed[parameters.corrected_column] = corrected
    excluded_ids = _source_ids(excluded_fit, context)
    propagated_ids = _source_ids(invalid_rows, context)
    fit_residuals = signal[fit_mask] - baseline[fit_mask]
    input_summary = _summary(signal, axis)
    corrected_summary = _summary(corrected, axis)
    evidence = MethodEvidence(
        "polynomial_baseline",
        {
            "provider": "numpy",
            "provider_version": np.__version__,
            "group": dict(context.key),
            "axis_column": parameters.axis_column,
            "signal_column": parameters.signal_column,
            "baseline_column": parameters.baseline_column,
            "corrected_column": parameters.corrected_column,
            "degree": parameters.degree,
            "fit_ranges": (
                None
                if parameters.fit_ranges is None
                else [item.model_dump(mode="json") for item in parameters.fit_ranges]
            ),
            "nan_policy": parameters.nan_policy,
            "fit_count": fit_count,
            "excluded_fit_count": len(excluded_ids),
            "excluded_fit_source_row_ids": list(excluded_ids),
            "propagated_source_row_ids": list(propagated_ids),
            "coefficients_descending": [float(value) for value in coefficients],
            "coefficient_units_descending": _coefficient_units(
                signal_metadata, axis_metadata, parameters.degree
            ),
            "rank": int(rank),
            "required_rank": parameters.degree + 1,
            "singular_values": [float(value) for value in singular_values],
            "condition_number": condition_number,
            "fit_residual": _residual_summary(fit_residuals),
            "corrected_residual": _residual_summary(corrected),
            "input": input_summary,
            "corrected": corrected_summary,
            "extrema_area_delta": _deltas(input_summary, corrected_summary),
            "output_unit": _unit_expression(signal_metadata),
            "row_count": len(frame),
        },
    )
    masks: list[PointMask] = []
    if excluded_ids:
        masks.append(
            PointMask("excluded", excluded_ids, parameters.signal_column, context.key)
        )
    if propagated_ids:
        masks.extend(
            [
                PointMask(
                    "missing", propagated_ids, parameters.baseline_column, context.key
                ),
                PointMask(
                    "missing", propagated_ids, parameters.corrected_column, context.key
                ),
            ]
        )
    return TransformOutcome(
        changed,
        context.source_row_ids,
        column_metadata=_output_metadata(
            metadata,
            signal_metadata,
            parameters.baseline_column,
            parameters.corrected_column,
            str(changed[parameters.baseline_column].dtype),
        ),
        masks=tuple(masks),
        evidence=(evidence,),
    )


def _axis_for_evidence(
    frame: pd.DataFrame, metadata: tuple[ColumnMetadata, ...]
) -> np.ndarray | None:
    axes = [item.name for item in metadata if item.role is ColumnRole.AXIS]
    if len(axes) != 1 or axes[0] not in frame:
        return None
    try:
        return frame[axes[0]].to_numpy(dtype=float, na_value=np.nan)
    except (TypeError, ValueError):
        return None


def rolling_quantile_baseline(
    frame: pd.DataFrame,
    context: GroupContext,
    parameters: BaseModel,
    metadata: tuple[ColumnMetadata, ...],
) -> TransformOutcome:
    assert isinstance(parameters, RollingQuantileBaselineParams)
    _check_outputs(
        frame, parameters.baseline_column, parameters.corrected_column, context
    )
    signal_metadata = _metadata(metadata, parameters.signal_column)
    if signal_metadata is None:
        _fail(
            "BASELINE_COLUMN_UNKNOWN",
            f"Column {parameters.signal_column!r} has no metadata.",
            context=context,
            column=parameters.signal_column,
        )
    assert signal_metadata is not None
    signal = _numeric(frame, parameters.signal_column, context)
    infinities = np.isinf(signal)
    missing = np.isnan(signal)
    if infinities.any():
        _fail(
            "BASELINE_NONFINITE",
            "Rolling-quantile baseline cannot propagate infinity.",
            context=context,
            column=parameters.signal_column,
            details={"source_row_ids": list(_source_ids(infinities, context))},
        )
    if parameters.nan_policy == "error" and missing.any():
        _fail(
            "BASELINE_MISSING",
            "Rolling-quantile input contains missing values under nan_policy=error.",
            context=context,
            column=parameters.signal_column,
            details={"source_row_ids": list(_source_ids(missing, context))},
        )
    effective_min = (
        parameters.min_periods
        if parameters.edge_policy == "partial"
        else parameters.window
    )
    series = pd.Series(signal)
    baseline = (
        series.rolling(
            parameters.window,
            center=parameters.center,
            min_periods=effective_min,
        )
        .quantile(parameters.quantile)
        .to_numpy(copy=True)
    )
    counts = (
        pd.Series(np.ones(len(frame), dtype=float))
        .rolling(parameters.window, center=parameters.center, min_periods=1)
        .sum()
        .to_numpy()
    )
    edge = counts < parameters.window
    if parameters.nan_policy == "propagate" and missing.any():
        affected = (
            pd.Series(missing.astype(int))
            .rolling(parameters.window, center=parameters.center, min_periods=1)
            .sum()
            .to_numpy()
            > 0
        )
        baseline[affected] = np.nan
    corrected = signal - baseline
    changed = frame.copy(deep=True)
    changed[parameters.baseline_column] = baseline
    changed[parameters.corrected_column] = corrected
    edge_ids = _source_ids(edge, context)
    propagated = np.isnan(baseline) | np.isnan(corrected)
    propagated_ids = _source_ids(propagated, context)
    axis = _axis_for_evidence(frame, metadata)
    input_summary = _summary(signal, axis)
    corrected_summary = _summary(corrected, axis)
    evidence = MethodEvidence(
        "rolling_quantile_baseline",
        {
            "provider": "pandas",
            "provider_version": pd.__version__,
            "group": dict(context.key),
            "signal_column": parameters.signal_column,
            "baseline_column": parameters.baseline_column,
            "corrected_column": parameters.corrected_column,
            "window": parameters.window,
            "quantile": parameters.quantile,
            "center": parameters.center,
            "requested_min_periods": parameters.min_periods,
            "effective_min_periods": effective_min,
            "edge_policy": parameters.edge_policy,
            "nan_policy": parameters.nan_policy,
            "edge_source_row_ids": list(edge_ids),
            "propagated_source_row_ids": list(propagated_ids),
            "excluded_source_row_ids": [],
            "corrected_residual": _residual_summary(corrected),
            "input": input_summary,
            "corrected": corrected_summary,
            "extrema_area_delta": _deltas(input_summary, corrected_summary),
            "output_unit": _unit_expression(signal_metadata),
            "row_count": len(frame),
        },
    )
    masks: list[PointMask] = []
    if edge_ids:
        masks.extend(
            [
                PointMask(
                    "edge_affected", edge_ids, parameters.baseline_column, context.key
                ),
                PointMask(
                    "edge_affected", edge_ids, parameters.corrected_column, context.key
                ),
            ]
        )
    if propagated_ids:
        masks.extend(
            [
                PointMask(
                    "missing", propagated_ids, parameters.baseline_column, context.key
                ),
                PointMask(
                    "missing", propagated_ids, parameters.corrected_column, context.key
                ),
            ]
        )
    return TransformOutcome(
        changed,
        context.source_row_ids,
        column_metadata=_output_metadata(
            metadata,
            signal_metadata,
            parameters.baseline_column,
            parameters.corrected_column,
            str(changed[parameters.baseline_column].dtype),
        ),
        masks=tuple(masks),
        evidence=(evidence,),
    )


def _baseline_schema(
    schema: tuple[ColumnSchema, ...], parameters: BaseModel
) -> tuple[ColumnSchema, ...]:
    assert isinstance(parameters, PolynomialBaselineParams | RollingQuantileBaselineParams)
    by_name = {item.name: item for item in schema}
    signal_name = parameters.signal_column
    inputs = [signal_name]
    if isinstance(parameters, PolynomialBaselineParams):
        inputs.append(parameters.axis_column)
    missing = [name for name in inputs if name not in by_name]
    if missing:
        raise ValueError(f"input columns do not exist: {', '.join(missing)}")
    outputs = [parameters.baseline_column, parameters.corrected_column]
    collisions = [name for name in outputs if name in by_name]
    if collisions:
        raise ValueError(f"output columns already exist: {', '.join(collisions)}")
    if len(set(outputs)) != 2:
        raise ValueError("baseline output columns must be distinct")
    source = by_name[signal_name]
    return (
        *schema,
        ColumnSchema(
            parameters.baseline_column,
            source.role,
            source.unit,
            source.unitless,
        ),
        ColumnSchema(
            parameters.corrected_column,
            source.role,
            source.unit,
            source.unitless,
        ),
    )


POLYNOMIAL_BASELINE_DESCRIPTOR = TransformDescriptor(
    name="baseline.polynomial",
    parameter_model=PolynomialBaselineParams,
    callable=polynomial_baseline,
    row_semantics="preserve",
    schema_effect=ColumnSchemaEffect("add", resolver=_baseline_schema),
    provider="numpy",
    version=np.__version__,
    provider_import="numpy",
    input_parameter_fields=("axis_column", "signal_column"),
    output_parameter_fields=("baseline_column", "corrected_column"),
    preconditions=("increasing unique axis", "full-rank explicit least-squares fit"),
)

ROLLING_QUANTILE_BASELINE_DESCRIPTOR = TransformDescriptor(
    name="baseline.rolling_quantile",
    parameter_model=RollingQuantileBaselineParams,
    callable=rolling_quantile_baseline,
    row_semantics="preserve",
    schema_effect=ColumnSchemaEffect("add", resolver=_baseline_schema),
    provider="pandas",
    version=pd.__version__,
    provider_import="pandas",
    input_parameter_fields=("signal_column",),
    output_parameter_fields=("baseline_column", "corrected_column"),
    preconditions=("explicit odd rolling window", "explicit edge and NaN policies"),
)
