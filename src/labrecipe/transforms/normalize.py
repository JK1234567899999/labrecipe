"""Explicit denominator-aware, group-local normalization transforms."""

from __future__ import annotations

from typing import Literal, NoReturn

import numpy as np
import pandas as pd
import pint
from pydantic import BaseModel, ConfigDict, Field, model_validator

from ..data.models import ColumnMetadata
from ..diagnostics import Diagnostic, DiagnosticSeverity
from ..errors import TransformError
from ..registry import ColumnSchema, ColumnSchemaEffect, TransformDescriptor
from ..units import UNIT_REGISTRY, parse_unit, units_compatible
from .grouping import GroupContext
from .models import MethodEvidence, PointMask, TransformOutcome


class ScalarReference(BaseModel):
    """A finite scalar carrying either one explicit unit or explicit unitlessness."""

    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    magnitude: float = Field(allow_inf_nan=False)
    unit: str | None = Field(default=None, min_length=1)
    unitless: bool

    @model_validator(mode="after")
    def validate_unit_declaration(self) -> ScalarReference:
        if self.unitless == (self.unit is not None):
            raise ValueError("declare exactly one of unit or unitless=true")
        return self


class ReferenceNormalizeParams(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    input_column: str = Field(min_length=1)
    output_column: str = Field(min_length=1)
    reference: Literal["scalar", "column"]
    scalar: ScalarReference | None = None
    reference_column: str | None = Field(default=None, min_length=1)
    zero_tolerance: float = Field(ge=0, allow_inf_nan=False)
    nan_policy: Literal["error", "propagate"]

    @model_validator(mode="after")
    def validate_reference(self) -> ReferenceNormalizeParams:
        if self.input_column == self.output_column:
            raise ValueError("output_column must differ from input_column")
        if self.reference == "scalar":
            if self.scalar is None or self.reference_column is not None:
                raise ValueError("scalar reference requires scalar and no reference_column")
        elif self.reference_column is None or self.scalar is not None:
            raise ValueError("column reference requires reference_column and no scalar")
        return self


class RangeNormalizeParams(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    input_column: str = Field(min_length=1)
    output_column: str = Field(min_length=1)
    output_min: float = Field(allow_inf_nan=False)
    output_max: float = Field(allow_inf_nan=False)
    nan_policy: Literal["error", "propagate"]

    @model_validator(mode="after")
    def validate_range(self) -> RangeNormalizeParams:
        if self.input_column == self.output_column:
            raise ValueError("output_column must differ from input_column")
        if self.output_min >= self.output_max:
            raise ValueError("output_min must be smaller than output_max")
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
                stage="transform.normalize",
                message=message,
                location=f"columns.{column}",
                count=1,
                details={"group": dict(context.key), **(details or {})},
                hint="Use explicit compatible units and finite, non-zero denominators.",
            ),
        ),
        group_key=context.key,
    )


def _metadata(
    metadata: tuple[ColumnMetadata, ...], name: str
) -> ColumnMetadata | None:
    return next((item for item in metadata if item.name == name), None)


def _numeric(
    frame: pd.DataFrame, column: str, context: GroupContext
) -> np.ndarray:
    if column not in frame:
        _fail(
            "NORMALIZE_COLUMN_UNKNOWN",
            f"Column {column!r} does not exist.",
            context=context,
            column=column,
        )
    if not pd.api.types.is_numeric_dtype(frame[column].dtype):
        _fail(
            "NORMALIZE_COLUMN_NON_NUMERIC",
            f"Column {column!r} must be numeric.",
            context=context,
            column=column,
            details={"dtype": str(frame[column].dtype)},
        )
    return frame[column].to_numpy(dtype=float, na_value=np.nan)


def _declared_unit(item: ColumnMetadata, *, context: GroupContext) -> str:
    if item.unitless:
        return "dimensionless"
    if item.unit is None:
        _fail(
            "NORMALIZE_UNIT_UNDECLARED",
            f"Column {item.name!r} has no declared unit.",
            context=context,
            column=item.name,
        )
    assert item.unit is not None
    try:
        parse_unit(item.unit)
    except (AttributeError, TypeError, ValueError, pint.errors.UndefinedUnitError) as exc:
        _fail(
            "NORMALIZE_UNIT_UNPARSEABLE",
            f"Column {item.name!r} has an unparseable unit.",
            context=context,
            column=item.name,
            details={"unit": item.unit, "error": type(exc).__name__},
        )
    return item.unit


def _output_metadata(
    metadata: tuple[ColumnMetadata, ...],
    source: ColumnMetadata,
    output_column: str,
    dtype: str,
) -> tuple[ColumnMetadata, ...]:
    return (
        *metadata,
        ColumnMetadata(output_column, source.role, dtype, None, True),
    )


def _source_ids(mask: np.ndarray, context: GroupContext) -> tuple[int, ...]:
    return tuple(context.source_row_ids[int(index)] for index in np.flatnonzero(mask))


def _validate_nan_policy(
    input_values: np.ndarray,
    denominator: np.ndarray,
    *,
    nan_policy: Literal["error", "propagate"],
    context: GroupContext,
    input_column: str,
    denominator_column: str,
) -> np.ndarray:
    infinities = np.isinf(input_values) | np.isinf(denominator)
    missing = np.isnan(input_values) | np.isnan(denominator)
    if infinities.any():
        _fail(
            "NORMALIZE_NONFINITE",
            "Normalization inputs and denominators cannot contain infinity.",
            context=context,
            column=denominator_column,
            details={"source_row_ids": list(_source_ids(infinities, context))},
        )
    if nan_policy == "error" and missing.any():
        _fail(
            "NORMALIZE_MISSING",
            "Normalization input contains missing values under nan_policy=error.",
            context=context,
            column=input_column,
            details={"source_row_ids": list(_source_ids(missing, context))},
        )
    return missing


def normalize_reference(
    frame: pd.DataFrame,
    context: GroupContext,
    parameters: BaseModel,
    metadata: tuple[ColumnMetadata, ...],
) -> TransformOutcome:
    assert isinstance(parameters, ReferenceNormalizeParams)
    if parameters.output_column in frame:
        _fail(
            "NORMALIZE_OUTPUT_COLLISION",
            f"Output column {parameters.output_column!r} already exists.",
            context=context,
            column=parameters.output_column,
        )
    source_metadata = _metadata(metadata, parameters.input_column)
    if source_metadata is None:
        _fail(
            "NORMALIZE_COLUMN_UNKNOWN",
            f"Input column {parameters.input_column!r} has no metadata.",
            context=context,
            column=parameters.input_column,
        )
    assert source_metadata is not None
    source_unit = _declared_unit(source_metadata, context=context)
    values = _numeric(frame, parameters.input_column, context)

    reference_name: str
    if parameters.reference == "scalar":
        assert parameters.scalar is not None
        scalar_unit = "dimensionless" if parameters.scalar.unitless else parameters.scalar.unit
        assert scalar_unit is not None
        try:
            if not units_compatible(source_unit, scalar_unit):
                raise pint.errors.DimensionalityError(source_unit, scalar_unit)
            converted = UNIT_REGISTRY.Quantity(
                parameters.scalar.magnitude, scalar_unit
            ).to(source_unit)
        except (
            AttributeError,
            TypeError,
            ValueError,
            pint.errors.PintError,
        ) as exc:
            _fail(
                "NORMALIZE_REFERENCE_UNIT_INCOMPATIBLE",
                "Scalar reference unit is incompatible with the input column.",
                context=context,
                column=parameters.input_column,
                details={
                    "input_unit": source_unit,
                    "reference_unit": scalar_unit,
                    "error": type(exc).__name__,
                },
            )
        scalar_value = float(converted.magnitude)
        denominator = np.full(len(frame), scalar_value, dtype=float)
        reference_name = "scalar"
        submitted_unit = scalar_unit
    else:
        assert parameters.reference_column is not None
        reference_metadata = _metadata(metadata, parameters.reference_column)
        if reference_metadata is None:
            _fail(
                "NORMALIZE_REFERENCE_COLUMN_UNKNOWN",
                f"Reference column {parameters.reference_column!r} has no metadata.",
                context=context,
                column=parameters.reference_column,
            )
        assert reference_metadata is not None
        reference_unit = _declared_unit(reference_metadata, context=context)
        if not units_compatible(source_unit, reference_unit):
            _fail(
                "NORMALIZE_REFERENCE_UNIT_INCOMPATIBLE",
                "Reference column unit is incompatible with the input column.",
                context=context,
                column=parameters.reference_column,
                details={"input_unit": source_unit, "reference_unit": reference_unit},
            )
        raw_denominator = _numeric(frame, parameters.reference_column, context)
        try:
            denominator = np.asarray(
                UNIT_REGISTRY.Quantity(raw_denominator, reference_unit)
                .to(source_unit)
                .magnitude,
                dtype=float,
            )
        except pint.errors.PintError as exc:
            _fail(
                "NORMALIZE_REFERENCE_UNIT_INCOMPATIBLE",
                "Reference column cannot be converted into the input unit.",
                context=context,
                column=parameters.reference_column,
                details={"error": type(exc).__name__},
            )
        reference_name = parameters.reference_column
        submitted_unit = reference_unit

    missing = _validate_nan_policy(
        values,
        denominator,
        nan_policy=parameters.nan_policy,
        context=context,
        input_column=parameters.input_column,
        denominator_column=reference_name,
    )
    near_zero = np.isfinite(denominator) & (
        np.abs(denominator) <= parameters.zero_tolerance
    )
    if near_zero.any():
        _fail(
            "NORMALIZE_ZERO_DENOMINATOR",
            "Reference denominator is zero or within zero_tolerance.",
            context=context,
            column=(
                parameters.input_column
                if parameters.reference == "scalar"
                else reference_name
            ),
            details={
                "zero_tolerance": parameters.zero_tolerance,
                "source_row_ids": list(_source_ids(near_zero, context)),
            },
        )
    output = values / denominator
    output[missing] = np.nan
    changed = frame.copy(deep=True)
    changed[parameters.output_column] = output
    propagated_ids = _source_ids(missing, context)
    valid_denominator = denominator[np.isfinite(denominator)]
    evidence = MethodEvidence(
        "reference_normalization",
        {
            "provider": "numpy",
            "provider_version": np.__version__,
            "group": dict(context.key),
            "input_column": parameters.input_column,
            "output_column": parameters.output_column,
            "reference": parameters.reference,
            "denominator_source": reference_name,
            "submitted_denominator_unit": submitted_unit,
            "effective_denominator_unit": source_unit,
            "output_unit": "dimensionless",
            "denominator_minimum": float(np.min(valid_denominator)),
            "denominator_maximum": float(np.max(valid_denominator)),
            "denominator_count": int(valid_denominator.size),
            "zero_tolerance": parameters.zero_tolerance,
            "zero_tolerance_unit": source_unit,
            "nan_policy": parameters.nan_policy,
            "propagated_source_row_ids": list(propagated_ids),
            "excluded_source_row_ids": [],
            "row_count": len(frame),
        },
    )
    masks = (
        (PointMask("missing", propagated_ids, parameters.output_column, context.key),)
        if propagated_ids
        else ()
    )
    return TransformOutcome(
        changed,
        context.source_row_ids,
        column_metadata=_output_metadata(
            metadata,
            source_metadata,
            parameters.output_column,
            str(changed[parameters.output_column].dtype),
        ),
        masks=masks,
        evidence=(evidence,),
    )


def normalize_range(
    frame: pd.DataFrame,
    context: GroupContext,
    parameters: BaseModel,
    metadata: tuple[ColumnMetadata, ...],
) -> TransformOutcome:
    assert isinstance(parameters, RangeNormalizeParams)
    if parameters.output_column in frame:
        _fail(
            "NORMALIZE_OUTPUT_COLLISION",
            f"Output column {parameters.output_column!r} already exists.",
            context=context,
            column=parameters.output_column,
        )
    source_metadata = _metadata(metadata, parameters.input_column)
    if source_metadata is None:
        _fail(
            "NORMALIZE_COLUMN_UNKNOWN",
            f"Input column {parameters.input_column!r} has no metadata.",
            context=context,
            column=parameters.input_column,
        )
    assert source_metadata is not None
    values = _numeric(frame, parameters.input_column, context)
    infinities = np.isinf(values)
    missing = np.isnan(values)
    if infinities.any():
        _fail(
            "NORMALIZE_NONFINITE",
            "Range normalization cannot propagate infinity.",
            context=context,
            column=parameters.input_column,
            details={"source_row_ids": list(_source_ids(infinities, context))},
        )
    if parameters.nan_policy == "error" and missing.any():
        _fail(
            "NORMALIZE_MISSING",
            "Range input contains missing values under nan_policy=error.",
            context=context,
            column=parameters.input_column,
            details={"source_row_ids": list(_source_ids(missing, context))},
        )
    finite = np.isfinite(values)
    if not finite.any():
        _fail(
            "NORMALIZE_ALL_MISSING",
            "Range normalization has no finite group observations.",
            context=context,
            column=parameters.input_column,
        )
    observed_min = float(np.min(values[finite]))
    observed_max = float(np.max(values[finite]))
    denominator = observed_max - observed_min
    if denominator == 0.0:
        _fail(
            "NORMALIZE_CONSTANT_RANGE",
            "Range normalization requires a non-constant group.",
            context=context,
            column=parameters.input_column,
            details={"observed_value": observed_min},
        )
    scale = (parameters.output_max - parameters.output_min) / denominator
    output = parameters.output_min + (values - observed_min) * scale
    output[missing] = np.nan
    changed = frame.copy(deep=True)
    changed[parameters.output_column] = output
    propagated_ids = _source_ids(missing, context)
    evidence = MethodEvidence(
        "range_normalization",
        {
            "provider": "numpy",
            "provider_version": np.__version__,
            "group": dict(context.key),
            "input_column": parameters.input_column,
            "output_column": parameters.output_column,
            "denominator_source": "group_observed_range",
            "denominator_minimum": observed_min,
            "denominator_maximum": observed_max,
            "denominator": denominator,
            "denominator_count": int(finite.sum()),
            "input_range": [observed_min, observed_max],
            "output_range": [parameters.output_min, parameters.output_max],
            "effective_input_unit": (
                "dimensionless" if source_metadata.unitless else source_metadata.unit
            ),
            "output_unit": "dimensionless",
            "nan_policy": parameters.nan_policy,
            "propagated_source_row_ids": list(propagated_ids),
            "excluded_source_row_ids": [],
            "row_count": len(frame),
        },
    )
    masks = (
        (PointMask("missing", propagated_ids, parameters.output_column, context.key),)
        if propagated_ids
        else ()
    )
    return TransformOutcome(
        changed,
        context.source_row_ids,
        column_metadata=_output_metadata(
            metadata,
            source_metadata,
            parameters.output_column,
            str(changed[parameters.output_column].dtype),
        ),
        masks=masks,
        evidence=(evidence,),
    )


def _schema_source(
    schema: tuple[ColumnSchema, ...], input_column: str, output_column: str
) -> tuple[dict[str, ColumnSchema], ColumnSchema]:
    by_name = {item.name: item for item in schema}
    if input_column not in by_name:
        raise ValueError(f"input column does not exist: {input_column}")
    if output_column in by_name:
        raise ValueError(f"output column already exists: {output_column}")
    return by_name, by_name[input_column]


def _reference_schema(
    schema: tuple[ColumnSchema, ...], parameters: BaseModel
) -> tuple[ColumnSchema, ...]:
    assert isinstance(parameters, ReferenceNormalizeParams)
    by_name, source = _schema_source(
        schema, parameters.input_column, parameters.output_column
    )
    source_unit = "dimensionless" if source.unitless else source.unit
    if source_unit is None:
        raise ValueError(f"input column unit is undeclared: {parameters.input_column}")
    if parameters.reference == "scalar":
        assert parameters.scalar is not None
        reference_unit = (
            "dimensionless" if parameters.scalar.unitless else parameters.scalar.unit
        )
    else:
        assert parameters.reference_column is not None
        if parameters.reference_column not in by_name:
            raise ValueError(
                f"reference column does not exist: {parameters.reference_column}"
            )
        reference = by_name[parameters.reference_column]
        reference_unit = "dimensionless" if reference.unitless else reference.unit
    if reference_unit is None or not units_compatible(source_unit, reference_unit):
        raise ValueError(
            f"reference unit {reference_unit!r} is incompatible with {source_unit!r}"
        )
    return (*schema, ColumnSchema(parameters.output_column, source.role, None, True))


def _range_schema(
    schema: tuple[ColumnSchema, ...], parameters: BaseModel
) -> tuple[ColumnSchema, ...]:
    assert isinstance(parameters, RangeNormalizeParams)
    _, source = _schema_source(schema, parameters.input_column, parameters.output_column)
    return (*schema, ColumnSchema(parameters.output_column, source.role, None, True))


REFERENCE_NORMALIZE_DESCRIPTOR = TransformDescriptor(
    name="normalize.reference",
    parameter_model=ReferenceNormalizeParams,
    callable=normalize_reference,
    row_semantics="preserve",
    schema_effect=ColumnSchemaEffect("add", resolver=_reference_schema),
    provider="numpy",
    version=np.__version__,
    provider_import="numpy",
    input_parameter_fields=("input_column",),
    output_parameter_fields=("output_column",),
    preconditions=("compatible explicit units", "finite non-zero denominator"),
)

RANGE_NORMALIZE_DESCRIPTOR = TransformDescriptor(
    name="normalize.range",
    parameter_model=RangeNormalizeParams,
    callable=normalize_range,
    row_semantics="preserve",
    schema_effect=ColumnSchemaEffect("add", resolver=_range_schema),
    provider="numpy",
    version=np.__version__,
    provider_import="numpy",
    input_parameter_fields=("input_column",),
    output_parameter_fields=("output_column",),
    preconditions=("finite non-constant group range", "explicit output range"),
)
