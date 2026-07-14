"""Guarded group-local detrending and Butterworth SOS filtering."""

from __future__ import annotations

from typing import Literal, NoReturn

import numpy as np
import pandas as pd
import scipy
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from scipy.signal import butter, detrend, sosfilt, sosfiltfilt

from ..data.models import ColumnMetadata
from ..diagnostics import Diagnostic, DiagnosticSeverity
from ..errors import TransformError
from ..registry import ColumnSchema, ColumnSchemaEffect, TransformDescriptor
from ..units import parse_unit
from .grouping import GroupContext
from .models import MethodEvidence, PointMask, TransformOutcome


class FrequencyQuantity(BaseModel):
    """A positive frequency or cutoff with an explicit Pint unit."""

    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    magnitude: float = Field(gt=0, allow_inf_nan=False)
    unit: str = Field(min_length=1)


class DetrendParams(BaseModel):
    """Explicit SciPy detrending configuration."""

    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    input_column: str = Field(min_length=1)
    output_column: str = Field(min_length=1)
    kind: Literal["constant", "linear"]
    nan_policy: Literal["error"]

    @model_validator(mode="after")
    def validate_output(self) -> DetrendParams:
        if self.input_column == self.output_column:
            raise ValueError("output_column must differ from input_column")
        return self


class ButterworthParams(BaseModel):
    """Complete Butterworth design, sampling, phase, and padding contract."""

    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    input_column: str = Field(min_length=1)
    output_column: str = Field(min_length=1)
    axis_column: str = Field(min_length=1)
    kind: Literal["lowpass", "highpass", "bandpass", "bandstop"]
    order: int = Field(gt=0)
    cutoff: FrequencyQuantity | tuple[FrequencyQuantity, FrequencyQuantity]
    sampling_frequency: FrequencyQuantity
    sampling_rtol: float = Field(gt=0, allow_inf_nan=False)
    phase: Literal["causal", "zero"]
    padding: Literal["odd", "even", "constant", "none"]
    pad_length: int | None = Field(default=None, ge=0)
    nan_policy: Literal["error"]

    @field_validator("cutoff", mode="before")
    @classmethod
    def freeze_cutoff(cls, value: object) -> object:
        return tuple(value) if isinstance(value, list) else value

    @model_validator(mode="after")
    def validate_configuration(self) -> ButterworthParams:
        is_band = self.kind in {"bandpass", "bandstop"}
        is_pair = isinstance(self.cutoff, tuple)
        if is_band != is_pair:
            raise ValueError("band filters require two cutoffs; low/high filters require one")
        if self.input_column == self.output_column:
            raise ValueError("output_column must differ from input_column")
        if self.phase == "causal" and (self.padding != "none" or self.pad_length not in {None, 0}):
            raise ValueError("causal filtering requires padding='none' and no pad_length")
        if self.padding == "none" and self.pad_length not in {None, 0}:
            raise ValueError("padding='none' cannot have a positive pad_length")
        return self


def _fail(
    code: str,
    message: str,
    *,
    context: GroupContext,
    operation: str,
    details: dict[str, object] | None = None,
) -> NoReturn:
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
                hint="Correct units, sampling, cutoff, phase, padding, or group length.",
            ),
        ),
        group_key=context.key,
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
            "SIGNAL_COLUMN_UNKNOWN",
            f"Column {column!r} does not exist.",
            context=context,
            operation=operation,
            details={"column": column},
        )
    try:
        return frame[column].to_numpy(dtype=float, na_value=np.nan)
    except (TypeError, ValueError):
        _fail(
            "SIGNAL_COLUMN_NON_NUMERIC",
            f"Column {column!r} must be numeric.",
            context=context,
            operation=operation,
            details={"column": column},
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
    assert isinstance(parameters, DetrendParams | ButterworthParams)
    by_name = {item.name: item for item in schema}
    inputs = [parameters.input_column]
    if isinstance(parameters, ButterworthParams):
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


def _summary(values: np.ndarray, axis: np.ndarray) -> dict[str, float | int]:
    return {
        "finite_count": int(np.isfinite(values).sum()),
        "minimum": float(np.min(values)),
        "maximum": float(np.max(values)),
        "area": float(np.trapezoid(values, axis)) if len(values) > 1 else 0.0,
        "energy": float(np.trapezoid(values * values, axis)) if len(values) > 1 else 0.0,
    }


def detrend_signal(
    frame: pd.DataFrame,
    context: GroupContext,
    parameters: BaseModel,
    metadata: tuple[ColumnMetadata, ...],
) -> TransformOutcome:
    """Detrend one isolated group and expose the removed component."""

    assert isinstance(parameters, DetrendParams)
    operation = "transform.signal.detrend"
    if parameters.output_column in frame:
        _fail(
            "SIGNAL_OUTPUT_COLLISION",
            "The requested output column already exists.",
            context=context,
            operation=operation,
        )
    values = _numeric(frame, parameters.input_column, context=context, operation=operation)
    if not np.isfinite(values).all():
        _fail(
            "SIGNAL_NONFINITE",
            "Detrend input must contain only finite values.",
            context=context,
            operation=operation,
        )
    if parameters.kind == "linear" and len(values) < 2:
        _fail(
            "SIGNAL_GROUP_TOO_SHORT",
            "Linear detrending requires at least two samples.",
            context=context,
            operation=operation,
        )
    output = detrend(values, type=parameters.kind)
    removed = values - output
    positions = np.arange(len(values), dtype=float)
    removed_slope = float(np.polyfit(positions, removed, 1)[0]) if len(values) > 1 else 0.0
    residual_slope = float(np.polyfit(positions, output, 1)[0]) if len(values) > 1 else 0.0
    changed = frame.copy(deep=True)
    changed[parameters.output_column] = output
    evidence = MethodEvidence(
        "signal_detrend",
        {
            "provider": "scipy",
            "provider_version": scipy.__version__,
            "kind": parameters.kind,
            "nan_policy": parameters.nan_policy,
            "effective_sample_count": len(values),
            "removed_mean": float(np.mean(removed)),
            "removed_slope_per_sample": removed_slope,
            "residual_mean": float(np.mean(output)),
            "residual_slope_per_sample": residual_slope,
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
        evidence=(evidence,),
    )


def _convert_frequency(
    quantity: FrequencyQuantity,
    inverse_axis_unit: object,
    *,
    context: GroupContext,
    operation: str,
    label: str,
) -> float:
    try:
        converted = (quantity.magnitude * parse_unit(quantity.unit)).to(inverse_axis_unit)
    except Exception as error:
        _fail(
            "SIGNAL_FREQUENCY_UNIT_INCOMPATIBLE",
            f"{label} is incompatible with the inverse axis unit.",
            context=context,
            operation=operation,
            details={"label": label, "unit": quantity.unit, "error": str(error)},
        )
    return float(converted.magnitude)


def _sampling_facts(
    axis: np.ndarray,
    expected_interval: float,
    rtol: float,
    *,
    context: GroupContext,
    operation: str,
) -> tuple[float, float, float]:
    differences = np.diff(axis)
    if np.any(differences == 0):
        _fail(
            "SIGNAL_AXIS_DUPLICATE",
            "Filter axis values must be unique.",
            context=context,
            operation=operation,
        )
    if np.any(differences < 0):
        _fail(
            "SIGNAL_AXIS_NOT_INCREASING",
            "Filter axis must be strictly increasing.",
            context=context,
            operation=operation,
        )
    median = float(np.median(differences))
    maximum = float(np.max(differences))
    jitter = float(np.max(np.abs(differences - expected_interval)) / expected_interval)
    if not np.allclose(differences, expected_interval, rtol=rtol, atol=0.0):
        _fail(
            "SIGNAL_SAMPLING_MISMATCH",
            "Axis intervals do not match the declared sampling frequency.",
            context=context,
            operation=operation,
            details={
                "expected_interval": expected_interval,
                "median_interval": median,
                "maximum_interval": maximum,
                "max_relative_jitter": jitter,
            },
        )
    return median, maximum, jitter


def butterworth_filter(
    frame: pd.DataFrame,
    context: GroupContext,
    parameters: BaseModel,
    metadata: tuple[ColumnMetadata, ...],
) -> TransformOutcome:
    """Design and execute one explicit Butterworth SOS filter per group."""

    assert isinstance(parameters, ButterworthParams)
    operation = "transform.signal.butterworth"
    if parameters.output_column in frame:
        _fail(
            "SIGNAL_OUTPUT_COLLISION",
            "The requested output column already exists.",
            context=context,
            operation=operation,
        )
    values = _numeric(frame, parameters.input_column, context=context, operation=operation)
    axis = _numeric(frame, parameters.axis_column, context=context, operation=operation)
    if not np.isfinite(values).all() or not np.isfinite(axis).all():
        _fail(
            "SIGNAL_NONFINITE",
            "Filter input and axis must contain only finite values.",
            context=context,
            operation=operation,
        )
    if len(values) < 2:
        _fail(
            "SIGNAL_GROUP_TOO_SHORT",
            "Filtering requires at least two samples.",
            context=context,
            operation=operation,
        )
    axis_meta = next((item for item in metadata if item.name == parameters.axis_column), None)
    if axis_meta is None:
        _fail(
            "SIGNAL_AXIS_METADATA_MISSING",
            "The filter axis has no column metadata.",
            context=context,
            operation=operation,
        )
    try:
        axis_unit = parse_unit(axis_meta.unit or "dimensionless")
        inverse_axis_unit = 1 / axis_unit
    except Exception as error:
        _fail(
            "SIGNAL_AXIS_UNIT_INVALID",
            "The declared axis unit cannot define a frequency unit.",
            context=context,
            operation=operation,
            details={"error": str(error)},
        )
    effective_fs = _convert_frequency(
        parameters.sampling_frequency,
        inverse_axis_unit,
        context=context,
        operation=operation,
        label="sampling_frequency",
    )
    submitted_cutoffs = (
        parameters.cutoff if isinstance(parameters.cutoff, tuple) else (parameters.cutoff,)
    )
    effective_cutoffs = tuple(
        _convert_frequency(
            item,
            inverse_axis_unit,
            context=context,
            operation=operation,
            label="cutoff",
        )
        for item in submitted_cutoffs
    )
    nyquist = effective_fs / 2.0
    if any(item >= nyquist for item in effective_cutoffs):
        _fail(
            "SIGNAL_CUTOFF_NYQUIST",
            "Every cutoff must be strictly below Nyquist.",
            context=context,
            operation=operation,
            details={"cutoffs": list(effective_cutoffs), "nyquist": nyquist},
        )
    if len(effective_cutoffs) == 2 and effective_cutoffs[0] >= effective_cutoffs[1]:
        _fail(
            "SIGNAL_CUTOFF_ORDER",
            "Band cutoffs must be strictly increasing.",
            context=context,
            operation=operation,
            details={"cutoffs": list(effective_cutoffs)},
        )
    expected_interval = 1.0 / effective_fs
    median, maximum, jitter = _sampling_facts(
        axis,
        expected_interval,
        parameters.sampling_rtol,
        context=context,
        operation=operation,
    )
    cutoff_argument: float | tuple[float, float] = (
        effective_cutoffs[0]
        if len(effective_cutoffs) == 1
        else (effective_cutoffs[0], effective_cutoffs[1])
    )
    sos = butter(
        parameters.order,
        cutoff_argument,
        btype=parameters.kind,
        output="sos",
        fs=effective_fs,
    )
    default_pad_length = 3 * (
        2 * len(sos) + 1 - min(int((sos[:, 2] == 0).sum()), int((sos[:, 5] == 0).sum()))
    )
    if parameters.phase == "causal":
        effective_pad_length = 0
        output = sosfilt(sos, values)
        edge_count = min(len(values), max(1, 3 * len(sos)))
        edge_positions = tuple(range(edge_count))
    else:
        effective_pad_length = (
            0
            if parameters.padding == "none"
            else (
                parameters.pad_length if parameters.pad_length is not None else default_pad_length
            )
        )
        if effective_pad_length >= len(values):
            _fail(
                "SIGNAL_PADDING_TOO_LONG",
                "Group length must exceed the resolved zero-phase pad length.",
                context=context,
                operation=operation,
                details={"row_count": len(values), "pad_length": effective_pad_length},
            )
        pad_type = None if parameters.padding == "none" else parameters.padding
        output = sosfiltfilt(
            sos,
            values,
            padtype=pad_type,
            padlen=effective_pad_length,
        )
        edge_positions = tuple(range(effective_pad_length)) + tuple(
            range(len(values) - effective_pad_length, len(values))
        )
    changed = frame.copy(deep=True)
    changed[parameters.output_column] = output
    edge_ids = tuple(dict.fromkeys(context.source_row_ids[i] for i in edge_positions))
    evidence = MethodEvidence(
        "butterworth_filter",
        {
            "provider": "scipy",
            "provider_version": scipy.__version__,
            "kind": parameters.kind,
            "order": parameters.order,
            "submitted_sampling_frequency": parameters.sampling_frequency.model_dump(mode="json"),
            "submitted_cutoff": [item.model_dump(mode="json") for item in submitted_cutoffs],
            "effective_frequency_unit": str(inverse_axis_unit),
            "effective_sampling_frequency": effective_fs,
            "effective_cutoffs": list(effective_cutoffs),
            "nyquist": nyquist,
            "expected_interval_axis_units": expected_interval,
            "actual_median_interval": median,
            "maximum_interval": maximum,
            "max_relative_jitter": jitter,
            "phase": parameters.phase,
            "padding": parameters.padding,
            "effective_pad_length": effective_pad_length,
            "sos": sos.tolist(),
            "edge_source_row_ids": list(edge_ids),
            "input": _summary(values, axis),
            "output": _summary(output, axis),
            "row_count": len(values),
        },
    )
    masks = (
        (PointMask("edge_affected", edge_ids, parameters.output_column, context.key),)
        if edge_ids
        else ()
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


DETREND_DESCRIPTOR = TransformDescriptor(
    name="signal.detrend",
    parameter_model=DetrendParams,
    callable=detrend_signal,
    row_semantics="preserve",
    schema_effect=ColumnSchemaEffect("add", resolver=_schema),
    provider="scipy",
    version=scipy.__version__,
    provider_import="scipy",
    input_parameter_fields=("input_column",),
    output_parameter_fields=("output_column",),
    preconditions=("finite numeric input", "group-local execution"),
)

BUTTERWORTH_DESCRIPTOR = TransformDescriptor(
    name="filter.butterworth",
    parameter_model=ButterworthParams,
    callable=butterworth_filter,
    row_semantics="preserve",
    schema_effect=ColumnSchemaEffect("add", resolver=_schema),
    provider="scipy",
    version=scipy.__version__,
    provider_import="scipy",
    input_parameter_fields=("input_column", "axis_column"),
    output_parameter_fields=("output_column",),
    preconditions=(
        "finite input",
        "increasing regular axis",
        "unit-compatible sampling and cutoff",
        "valid Nyquist and padding bounds",
    ),
)
