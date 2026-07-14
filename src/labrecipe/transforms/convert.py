"""Explicit, metadata-checked Pint unit conversion transform."""

from __future__ import annotations

from typing import Literal

import numpy as np
import pandas as pd
import pint
from pydantic import BaseModel, ConfigDict, Field

from ..data.models import ColumnMetadata
from ..diagnostics import Diagnostic, DiagnosticSeverity
from ..errors import TransformError
from ..registry import ColumnSchema, ColumnSchemaEffect, TransformDescriptor
from ..units import UNIT_REGISTRY, parse_unit, units_compatible
from .grouping import GroupContext
from .models import MethodEvidence, PointMask, TransformOutcome


class UnitConvertParams(BaseModel):
    """Every unit fact is explicit; v1 conversions always create a new column."""

    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    input_column: str = Field(min_length=1)
    output_column: str = Field(min_length=1)
    source_unit: str = Field(min_length=1)
    target_unit: str = Field(min_length=1)
    overwrite: Literal[False] = False


def _diagnostic(
    code: str,
    message: str,
    *,
    context: GroupContext,
    column: str,
    details: dict[str, object] | None = None,
) -> Diagnostic:
    return Diagnostic(
        code=code,
        severity=DiagnosticSeverity.ERROR,
        stage="unit.convert",
        message=message,
        location=f"columns.{column}",
        count=1,
        details={"group": dict(context.key), **(details or {})},
        hint="Declare an existing numeric source column and compatible explicit units.",
    )


def _fail(
    code: str,
    message: str,
    *,
    context: GroupContext,
    column: str,
    details: dict[str, object] | None = None,
) -> None:
    raise TransformError(
        diagnostics=(
            _diagnostic(
                code,
                message,
                context=context,
                column=column,
                details=details,
            ),
        ),
        group_key=context.key,
    )


def _metadata_by_name(
    metadata: tuple[ColumnMetadata, ...], name: str
) -> ColumnMetadata | None:
    return next((item for item in metadata if item.name == name), None)


def _validate_metadata(
    metadata: tuple[ColumnMetadata, ...],
    parameters: UnitConvertParams,
    context: GroupContext,
) -> ColumnMetadata:
    source = _metadata_by_name(metadata, parameters.input_column)
    if source is None:
        _fail(
            "UNIT_COLUMN_UNKNOWN",
            f"Input column {parameters.input_column!r} does not exist.",
            context=context,
            column=parameters.input_column,
        )
    if _metadata_by_name(metadata, parameters.output_column) is not None:
        _fail(
            "UNIT_OUTPUT_COLLISION",
            f"Output column {parameters.output_column!r} already exists.",
            context=context,
            column=parameters.output_column,
        )
    assert source is not None
    if source.unitless or source.unit is None:
        _fail(
            "UNIT_SOURCE_UNDECLARED",
            f"Input column {parameters.input_column!r} has no declared physical unit.",
            context=context,
            column=parameters.input_column,
        )
    if source.unit != parameters.source_unit:
        _fail(
            "UNIT_SOURCE_MISMATCH",
            "The requested source unit does not exactly match column metadata.",
            context=context,
            column=parameters.input_column,
            details={
                "metadata_unit": source.unit,
                "requested_source_unit": parameters.source_unit,
            },
        )
    return source


def _validate_units(
    parameters: UnitConvertParams, context: GroupContext
) -> tuple[pint.Unit, pint.Unit]:
    try:
        source = parse_unit(parameters.source_unit)
    except (AttributeError, TypeError, ValueError, pint.errors.UndefinedUnitError) as exc:
        _fail(
            "UNIT_SOURCE_UNPARSEABLE",
            f"Source unit {parameters.source_unit!r} cannot be parsed.",
            context=context,
            column=parameters.input_column,
            details={"source_unit": parameters.source_unit, "error": type(exc).__name__},
        )
    try:
        target = parse_unit(parameters.target_unit)
    except (AttributeError, TypeError, ValueError, pint.errors.UndefinedUnitError) as exc:
        _fail(
            "UNIT_TARGET_UNPARSEABLE",
            f"Target unit {parameters.target_unit!r} cannot be parsed.",
            context=context,
            column=parameters.output_column,
            details={"target_unit": parameters.target_unit, "error": type(exc).__name__},
        )
    assert source is not None and target is not None
    if source.dimensionality != target.dimensionality:
        _fail(
            "UNIT_DIMENSION_MISMATCH",
            "Source and target units have incompatible dimensions.",
            context=context,
            column=parameters.output_column,
            details={
                "source_unit": parameters.source_unit,
                "target_unit": parameters.target_unit,
            },
        )
    return source, target


def _source_ids(positions: np.ndarray, context: GroupContext) -> tuple[int, ...]:
    return tuple(context.source_row_ids[int(position)] for position in positions)


def convert_units(
    frame: pd.DataFrame,
    context: GroupContext,
    parameters: BaseModel,
    metadata: tuple[ColumnMetadata, ...],
) -> TransformOutcome:
    """Create one converted column while preserving source values and row identity."""

    assert isinstance(parameters, UnitConvertParams)
    source_metadata = _validate_metadata(metadata, parameters, context)
    _validate_units(parameters, context)
    if parameters.input_column not in frame:
        _fail(
            "UNIT_COLUMN_UNKNOWN",
            f"Input column {parameters.input_column!r} does not exist.",
            context=context,
            column=parameters.input_column,
        )
    if not pd.api.types.is_numeric_dtype(frame[parameters.input_column].dtype):
        _fail(
            "UNIT_COLUMN_NON_NUMERIC",
            f"Input column {parameters.input_column!r} must be numeric.",
            context=context,
            column=parameters.input_column,
            details={"dtype": str(frame[parameters.input_column].dtype)},
        )
    try:
        values = frame[parameters.input_column].to_numpy(dtype=float, na_value=np.nan)
    except (TypeError, ValueError) as exc:
        _fail(
            "UNIT_COLUMN_NON_NUMERIC",
            f"Input column {parameters.input_column!r} must be numeric.",
            context=context,
            column=parameters.input_column,
            details={
                "dtype": str(frame[parameters.input_column].dtype),
                "error": type(exc).__name__,
            },
        )

    finite = np.isfinite(values)
    converted = values.copy()
    try:
        converted[finite] = np.asarray(
            UNIT_REGISTRY.Quantity(values[finite], parameters.source_unit)
            .to(parameters.target_unit)
            .magnitude,
            dtype=float,
        )
        zero = float(
            UNIT_REGISTRY.Quantity(0.0, parameters.source_unit)
            .to(parameters.target_unit)
            .magnitude
        )
        one = float(
            UNIT_REGISTRY.Quantity(1.0, parameters.source_unit)
            .to(parameters.target_unit)
            .magnitude
        )
    except (TypeError, ValueError, pint.errors.PintError) as exc:
        _fail(
            "UNIT_CONVERSION_FAILED",
            "Pint could not perform the declared conversion.",
            context=context,
            column=parameters.output_column,
            details={"error": type(exc).__name__},
        )

    result = frame.copy(deep=True)
    result[parameters.output_column] = converted
    output_metadata = (
        *metadata,
        ColumnMetadata(
            parameters.output_column,
            source_metadata.role,
            str(result[parameters.output_column].dtype),
            parameters.target_unit,
            False,
            source_metadata.compatible_with,
        ),
    )
    missing_ids = _source_ids(np.flatnonzero(np.isnan(values)), context)
    nonfinite_ids = _source_ids(np.flatnonzero(np.isinf(values)), context)
    masks = (
        *(
            (PointMask("missing", missing_ids, parameters.output_column, context.key),)
            if missing_ids
            else ()
        ),
        *(
            (PointMask("nonfinite", nonfinite_ids, parameters.output_column, context.key),)
            if nonfinite_ids
            else ()
        ),
    )
    evidence = MethodEvidence(
        "unit_conversion",
        {
            "group": dict(context.key),
            "provider": "pint",
            "provider_version": pint.__version__,
            "input_column": parameters.input_column,
            "output_column": parameters.output_column,
            "source_unit": parameters.source_unit,
            "target_unit": parameters.target_unit,
            "scale": one - zero,
            "offset": zero,
            "input_row_count": len(frame),
            "output_row_count": len(result),
            "row_delta": 0,
            "missing_source_row_ids": list(missing_ids),
            "nonfinite_source_row_ids": list(nonfinite_ids),
        },
    )
    return TransformOutcome(
        result,
        context.source_row_ids,
        column_metadata=output_metadata,
        masks=masks,
        evidence=(evidence,),
    )


def _unit_schema(
    schema: tuple[ColumnSchema, ...], parameters: BaseModel
) -> tuple[ColumnSchema, ...]:
    assert isinstance(parameters, UnitConvertParams)
    by_name = {item.name: item for item in schema}
    source = by_name.get(parameters.input_column)
    if source is None:
        raise ValueError(f"input column does not exist: {parameters.input_column}")
    if parameters.output_column in by_name:
        raise ValueError(f"output column already exists: {parameters.output_column}")
    if source.unitless or source.unit is None:
        raise ValueError(f"input column is unitless: {parameters.input_column}")
    if source.unit != parameters.source_unit:
        raise ValueError(
            f"source unit {parameters.source_unit!r} does not exactly match {source.unit!r}"
        )
    try:
        parse_unit(parameters.source_unit)
        parse_unit(parameters.target_unit)
    except (AttributeError, TypeError, ValueError, pint.errors.UndefinedUnitError) as exc:
        raise ValueError(f"unit expression cannot be parsed: {exc}") from exc
    if not units_compatible(parameters.source_unit, parameters.target_unit):
        raise ValueError(
            f"unit {parameters.target_unit!r} is incompatible with {parameters.source_unit!r}"
        )
    return (
        *schema,
        ColumnSchema(parameters.output_column, source.role, parameters.target_unit, False),
    )


def unit_convert_descriptor() -> TransformDescriptor:
    return TransformDescriptor(
        name="unit.convert",
        parameter_model=UnitConvertParams,
        callable=convert_units,
        row_semantics="preserve",
        schema_effect=ColumnSchemaEffect("add", resolver=_unit_schema),
        input_parameter_fields=("input_column",),
        output_parameter_fields=("output_column",),
        preconditions=(
            "declared source unit exact match",
            "compatible Pint dimensions",
            "numeric input column",
            "collision-free output column",
        ),
    )
