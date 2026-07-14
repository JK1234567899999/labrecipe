"""Guarded, group-local rolling and Savitzky-Golay smoothing."""

from __future__ import annotations

from typing import Literal

import numpy as np
import pandas as pd
import scipy
from pydantic import BaseModel, ConfigDict, Field, model_validator
from scipy.signal import savgol_filter

from ..data.models import ColumnMetadata
from ..diagnostics import Diagnostic, DiagnosticSeverity
from ..errors import TransformError
from ..recipe.models import ColumnRole
from ..registry import ColumnSchema, ColumnSchemaEffect, TransformDescriptor
from ..units import parse_unit
from .grouping import GroupContext
from .models import MethodEvidence, PointMask, TransformOutcome


class IntervalQuantity(BaseModel):
    """A positive sampling interval with an explicit Pint unit."""

    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    magnitude: float = Field(gt=0, allow_inf_nan=False)
    unit: str = Field(min_length=1)


class RollingParams(BaseModel):
    """All choices affecting a rolling mean or median."""

    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    input_column: str = Field(min_length=1)
    output_column: str = Field(min_length=1)
    method: Literal["mean", "median"]
    window_samples: int = Field(gt=0)
    center: bool
    min_periods: int = Field(gt=0)
    edge_policy: Literal["partial", "nan"]
    nan_policy: Literal["error", "propagate"]

    @model_validator(mode="after")
    def validate_window(self) -> RollingParams:
        if self.min_periods > self.window_samples:
            raise ValueError("min_periods must not exceed window_samples")
        if self.input_column == self.output_column:
            raise ValueError("output_column must differ from input_column")
        return self


class SavgolParams(BaseModel):
    """Explicit Savitzky-Golay configuration and sampling contract."""

    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    input_column: str = Field(min_length=1)
    output_column: str = Field(min_length=1)
    axis_column: str = Field(min_length=1)
    window_length: int = Field(gt=0)
    polyorder: int = Field(ge=0)
    sampling_interval: IntervalQuantity
    sampling_rtol: float = Field(gt=0, allow_inf_nan=False)
    mode: Literal["interp", "mirror", "nearest", "constant", "wrap"]
    nan_policy: Literal["error"]

    @model_validator(mode="after")
    def validate_window(self) -> SavgolParams:
        if self.window_length % 2 == 0:
            raise ValueError("window_length must be odd")
        if self.polyorder >= self.window_length:
            raise ValueError("polyorder must be smaller than window_length")
        if self.input_column == self.output_column:
            raise ValueError("output_column must differ from input_column")
        return self


def _fail(
    code: str,
    message: str,
    *,
    context: GroupContext,
    operation: str,
    details: dict[str, object] | None = None,
) -> None:
    raise TransformError(
        diagnostics=(
            Diagnostic(
                code=code,
                severity=DiagnosticSeverity.ERROR,
                stage=operation,
                message=message,
                location=operation,
                count=1,
                details={"group": dict(context.key), **(details or {})},
                hint="Use explicit finite data, units, windows, and sampling assumptions.",
            ),
        ),
        group_key=context.key,
    )


def _metadata_with_output(
    metadata: tuple[ColumnMetadata, ...], input_column: str, output_column: str, dtype: str
) -> tuple[ColumnMetadata, ...]:
    source = next((item for item in metadata if item.name == input_column), None)
    if source is None:
        raise ValueError(f"metadata is missing input column {input_column!r}")
    return (
        *metadata,
        ColumnMetadata(
            output_column,
            source.role,
            dtype,
            source.unit,
            source.unitless,
            source.compatible_with,
        ),
    )


def _schema(schema: tuple[ColumnSchema, ...], parameters: BaseModel) -> tuple[ColumnSchema, ...]:
    assert isinstance(parameters, RollingParams | SavgolParams)
    by_name = {item.name: item for item in schema}
    inputs = [parameters.input_column]
    if isinstance(parameters, SavgolParams):
        inputs.append(parameters.axis_column)
    missing = [name for name in inputs if name not in by_name]
    if missing:
        raise ValueError(f"missing input columns: {', '.join(missing)}")
    if parameters.output_column in by_name:
        raise ValueError(f"output column already exists: {parameters.output_column}")
    source = by_name[parameters.input_column]
    return (
        *schema,
        ColumnSchema(parameters.output_column, source.role, source.unit, source.unitless),
    )


def _numeric(
    frame: pd.DataFrame,
    column: str,
    *,
    context: GroupContext,
    operation: str,
) -> np.ndarray:
    if column not in frame:
        _fail(
            "SMOOTH_COLUMN_UNKNOWN",
            f"Column {column!r} does not exist.",
            context=context,
            operation=operation,
            details={"column": column},
        )
    try:
        return frame[column].to_numpy(dtype=float, na_value=np.nan)
    except (TypeError, ValueError):
        _fail(
            "SMOOTH_COLUMN_NON_NUMERIC",
            f"Column {column!r} must be numeric.",
            context=context,
            operation=operation,
            details={"column": column},
        )


def _axis_metadata(metadata: tuple[ColumnMetadata, ...], axis_column: str) -> ColumnMetadata | None:
    return next((item for item in metadata if item.name == axis_column), None)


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
        if paired.sum() >= 2:
            result["area"] = float(np.trapezoid(values[paired], axis[paired]))
    return result


def rolling_smooth(
    frame: pd.DataFrame,
    context: GroupContext,
    parameters: BaseModel,
    metadata: tuple[ColumnMetadata, ...],
) -> TransformOutcome:
    """Apply one rolling window to an already isolated group partition."""

    assert isinstance(parameters, RollingParams)
    operation = "transform.smooth.rolling"
    if parameters.output_column in frame:
        _fail(
            "SMOOTH_OUTPUT_COLLISION",
            "The requested output column already exists.",
            context=context,
            operation=operation,
            details={"output_column": parameters.output_column},
        )
    values = _numeric(frame, parameters.input_column, context=context, operation=operation)
    finite = np.isfinite(values)
    if parameters.nan_policy == "error" and not finite.all():
        _fail(
            "SMOOTH_NONFINITE",
            "Rolling input contains missing or non-finite values.",
            context=context,
            operation=operation,
            details={
                "source_row_ids": [context.source_row_ids[i] for i in np.flatnonzero(~finite)]
            },
        )
    effective_min = (
        parameters.min_periods if parameters.edge_policy == "partial" else parameters.window_samples
    )
    clean = pd.Series(np.where(finite, values, np.nan))
    roller = clean.rolling(
        parameters.window_samples,
        center=parameters.center,
        min_periods=effective_min,
    )
    output = (
        roller.mean().to_numpy(copy=True)
        if parameters.method == "mean"
        else roller.median().to_numpy(copy=True)
    )
    counts = (
        pd.Series(np.ones(len(frame)))
        .rolling(parameters.window_samples, center=parameters.center, min_periods=1)
        .sum()
        .to_numpy()
    )
    edge = counts < parameters.window_samples
    if parameters.nan_policy == "propagate" and not finite.all():
        affected = (
            pd.Series((~finite).astype(int))
            .rolling(parameters.window_samples, center=parameters.center, min_periods=1)
            .sum()
            .to_numpy()
            > 0
        )
        output[affected] = np.nan
    changed = frame.copy(deep=True)
    changed[parameters.output_column] = output
    axis = None
    interval = None
    axis_name = None
    axes = [item.name for item in metadata if item.role is ColumnRole.AXIS]
    if len(axes) == 1 and axes[0] in frame:
        candidate = _numeric(frame, axes[0], context=context, operation=operation)
        if np.isfinite(candidate).all() and len(candidate) > 1 and np.all(np.diff(candidate) > 0):
            axis = candidate
            axis_name = axes[0]
            interval = float(np.median(np.diff(candidate)))
    edge_ids = tuple(context.source_row_ids[i] for i in np.flatnonzero(edge))
    masks = (
        (PointMask("edge_affected", edge_ids, parameters.output_column, context.key),)
        if edge_ids
        else ()
    )
    evidence = MethodEvidence(
        "rolling_smoothing",
        {
            "provider": "pandas",
            "provider_version": pd.__version__,
            "method": parameters.method,
            "window_samples": parameters.window_samples,
            "center": parameters.center,
            "requested_min_periods": parameters.min_periods,
            "effective_min_periods": effective_min,
            "edge_policy": parameters.edge_policy,
            "nan_policy": parameters.nan_policy,
            "axis_column": axis_name,
            "median_interval_axis_units": interval,
            "window_duration_axis_units": (
                None if interval is None else interval * parameters.window_samples
            ),
            "edge_source_row_ids": list(edge_ids),
            "input": _summary(values, axis),
            "output": _summary(output, axis),
            "row_count": len(frame),
        },
    )
    return TransformOutcome(
        changed,
        context.source_row_ids,
        column_metadata=_metadata_with_output(
            metadata,
            parameters.input_column,
            parameters.output_column,
            str(changed[parameters.output_column].dtype),
        ),
        masks=masks,
        evidence=(evidence,),
    )


def _converted_interval(
    parameters: SavgolParams,
    metadata: tuple[ColumnMetadata, ...],
    *,
    context: GroupContext,
    operation: str,
) -> tuple[float, str]:
    axis_meta = _axis_metadata(metadata, parameters.axis_column)
    if axis_meta is None:
        _fail(
            "SMOOTH_AXIS_METADATA_MISSING",
            "The declared axis has no column metadata.",
            context=context,
            operation=operation,
        )
    target = axis_meta.unit or "dimensionless"
    try:
        quantity = parameters.sampling_interval.magnitude * parse_unit(
            parameters.sampling_interval.unit
        )
        converted = quantity.to(parse_unit(target))
    except Exception as error:
        _fail(
            "SMOOTH_INTERVAL_UNIT_INCOMPATIBLE",
            "Sampling interval is incompatible with the declared axis unit.",
            context=context,
            operation=operation,
            details={
                "axis_unit": target,
                "interval_unit": parameters.sampling_interval.unit,
                "error": str(error),
            },
        )
    return float(converted.magnitude), str(parse_unit(target))


def savgol_smooth(
    frame: pd.DataFrame,
    context: GroupContext,
    parameters: BaseModel,
    metadata: tuple[ColumnMetadata, ...],
) -> TransformOutcome:
    """Apply guarded SciPy Savitzky-Golay smoothing to one group."""

    assert isinstance(parameters, SavgolParams)
    operation = "transform.smooth.savgol"
    if parameters.output_column in frame:
        _fail(
            "SMOOTH_OUTPUT_COLLISION",
            "The requested output column already exists.",
            context=context,
            operation=operation,
        )
    values = _numeric(frame, parameters.input_column, context=context, operation=operation)
    axis = _numeric(frame, parameters.axis_column, context=context, operation=operation)
    if not np.isfinite(values).all() or not np.isfinite(axis).all():
        _fail(
            "SMOOTH_NONFINITE",
            "Savitzky-Golay input and axis must be finite.",
            context=context,
            operation=operation,
        )
    if len(values) < parameters.window_length:
        _fail(
            "SMOOTH_GROUP_TOO_SHORT",
            "Group length is smaller than the Savitzky-Golay window.",
            context=context,
            operation=operation,
            details={"row_count": len(values), "window_length": parameters.window_length},
        )
    differences = np.diff(axis)
    if np.any(differences == 0):
        _fail(
            "SMOOTH_AXIS_DUPLICATE",
            "Savitzky-Golay axis values must be unique.",
            context=context,
            operation=operation,
        )
    if np.any(differences < 0):
        _fail(
            "SMOOTH_AXIS_NOT_INCREASING",
            "Savitzky-Golay axis must be strictly increasing.",
            context=context,
            operation=operation,
        )
    interval, interval_unit = _converted_interval(
        parameters, metadata, context=context, operation=operation
    )
    median = float(np.median(differences))
    relative_jitter = float(np.max(np.abs(differences - interval)) / interval)
    if not np.allclose(differences, interval, rtol=parameters.sampling_rtol, atol=0.0):
        _fail(
            "SMOOTH_SAMPLING_MISMATCH",
            "Axis intervals do not match the declared sampling interval.",
            context=context,
            operation=operation,
            details={
                "declared_interval": interval,
                "median_interval": median,
                "max_relative_jitter": relative_jitter,
            },
        )
    output = savgol_filter(
        values,
        window_length=parameters.window_length,
        polyorder=parameters.polyorder,
        delta=interval,
        mode=parameters.mode,
    )
    changed = frame.copy(deep=True)
    changed[parameters.output_column] = output
    radius = parameters.window_length // 2
    edge_positions = tuple(range(radius)) + tuple(range(len(frame) - radius, len(frame)))
    edge_ids = tuple(dict.fromkeys(context.source_row_ids[i] for i in edge_positions))
    evidence = MethodEvidence(
        "savgol_smoothing",
        {
            "provider": "scipy",
            "provider_version": scipy.__version__,
            "window_samples": parameters.window_length,
            "polyorder": parameters.polyorder,
            "mode": parameters.mode,
            "nan_policy": parameters.nan_policy,
            "submitted_interval": parameters.sampling_interval.model_dump(mode="json"),
            "effective_interval": {"magnitude": interval, "unit": interval_unit},
            "actual_median_interval": median,
            "max_relative_jitter": relative_jitter,
            "window_duration": {
                "magnitude": interval * parameters.window_length,
                "unit": interval_unit,
            },
            "edge_source_row_ids": list(edge_ids),
            "input": _summary(values, axis),
            "output": _summary(output, axis),
            "row_count": len(frame),
        },
    )
    return TransformOutcome(
        changed,
        context.source_row_ids,
        column_metadata=_metadata_with_output(
            metadata,
            parameters.input_column,
            parameters.output_column,
            str(changed[parameters.output_column].dtype),
        ),
        masks=(PointMask("edge_affected", edge_ids, parameters.output_column, context.key),),
        evidence=(evidence,),
    )


ROLLING_DESCRIPTOR = TransformDescriptor(
    name="smooth.rolling",
    parameter_model=RollingParams,
    callable=rolling_smooth,
    row_semantics="preserve",
    schema_effect=ColumnSchemaEffect("add", resolver=_schema),
    provider="pandas",
    version=pd.__version__,
    provider_import="pandas",
    input_parameter_fields=("input_column",),
    output_parameter_fields=("output_column",),
    preconditions=("numeric input", "explicit window", "explicit edge and NaN policies"),
)

SAVGOL_DESCRIPTOR = TransformDescriptor(
    name="smooth.savgol",
    parameter_model=SavgolParams,
    callable=savgol_smooth,
    row_semantics="preserve",
    schema_effect=ColumnSchemaEffect("add", resolver=_schema),
    provider="scipy",
    version=scipy.__version__,
    provider_import="scipy",
    input_parameter_fields=("input_column", "axis_column"),
    output_parameter_fields=("output_column",),
    preconditions=("finite input", "increasing regular axis", "unit-compatible interval"),
)
