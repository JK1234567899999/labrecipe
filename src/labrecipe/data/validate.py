"""Declared column role and physical-unit validation without data repair."""

from __future__ import annotations

from collections.abc import Iterable

import pandas as pd
import pint

from ..diagnostics import Diagnostic, DiagnosticSeverity
from ..errors import DataValidationError
from ..recipe.models import ColumnRole, ColumnSpec
from ..units import parse_unit, units_compatible
from .models import ColumnMetadata, LoadedDataset


def _error(
    code: str,
    message: str,
    *,
    location: str,
    hint: str,
    details: dict[str, str | list[str]] | None = None,
) -> Diagnostic:
    return Diagnostic(
        code=code,
        severity=DiagnosticSeverity.ERROR,
        stage="validate",
        message=message,
        location=location,
        count=1,
        details=details or {},
        hint=hint,
    )


def validate_columns(
    dataset: LoadedDataset,
    columns: Iterable[ColumnSpec],
) -> LoadedDataset:
    """Validate exact declarations and return a new dataset carrying immutable metadata."""

    declarations = tuple(columns)
    frame = dataset.frame
    actual = tuple(str(name) for name in frame.columns)
    declared = tuple(column.name for column in declarations)
    diagnostics: list[Diagnostic] = []

    missing = [name for name in declared if name not in actual]
    undeclared = [name for name in actual if name not in declared]
    if missing:
        diagnostics.append(
            _error(
                "COLUMN_MISSING",
                f"Declared column(s) are absent: {', '.join(missing)}.",
                location="columns",
                hint="Correct column names to exactly match the parsed source header.",
                details={"columns": missing},
            )
        )
    if undeclared:
        diagnostics.append(
            _error(
                "COLUMN_UNDECLARED",
                f"Source column(s) lack declarations: {', '.join(undeclared)}.",
                location="columns",
                hint="Declare every source column, including metadata or ignored columns.",
                details={"columns": undeclared},
            )
        )

    roles = {column.role for column in declarations}
    if ColumnRole.AXIS not in roles:
        diagnostics.append(
            _error(
                "ROLE_AXIS_MISSING",
                "At least one axis column is required.",
                location="columns",
                hint="Declare the independent coordinate with role: axis.",
            )
        )
    if ColumnRole.SIGNAL not in roles:
        diagnostics.append(
            _error(
                "ROLE_SIGNAL_MISSING",
                "At least one signal column is required.",
                location="columns",
                hint="Declare at least one measured value with role: signal.",
            )
        )

    by_name = {column.name: column for column in declarations}
    valid_units: dict[str, str] = {}
    metadata: list[ColumnMetadata] = []
    for index, column in enumerate(declarations):
        location = f"columns.{index}"
        dtype = str(frame[column.name].dtype) if column.name in frame.columns else "missing"
        scientific = column.role in {ColumnRole.AXIS, ColumnRole.SIGNAL}
        if scientific and column.name in frame.columns:
            series = frame[column.name]
            numeric = pd.api.types.is_numeric_dtype(series)
            datetime = pd.api.types.is_datetime64_any_dtype(series)
            if not (numeric or datetime):
                diagnostics.append(
                    _error(
                        "COLUMN_NON_NUMERIC",
                        f"Scientific column {column.name!r} is not numeric or datetime.",
                        location=f"{location}.name",
                        hint="Declare an explicit parser dtype or correct invalid source tokens.",
                    )
                )
        if column.unit is not None:
            try:
                parse_unit(column.unit)
            except (pint.errors.UndefinedUnitError, pint.errors.DefinitionSyntaxError) as exc:
                diagnostics.append(
                    _error(
                        "UNIT_INVALID",
                        f"Column {column.name!r} has invalid unit {column.unit!r}: {exc}.",
                        location=f"{location}.unit",
                        hint="Use a Pint-compatible unit expression such as V/s or A/m^2.",
                    )
                )
            else:
                valid_units[column.name] = column.unit
        elif scientific and not column.unitless:
            diagnostics.append(
                _error(
                    "UNIT_MISSING",
                    f"Scientific column {column.name!r} lacks a unit declaration.",
                    location=f"{location}.unit",
                    hint="Declare a physical unit or set unitless: true explicitly.",
                )
            )
        metadata.append(
            ColumnMetadata(
                name=column.name,
                role=column.role,
                dtype=dtype,
                unit=column.unit,
                unitless=column.unitless,
                compatible_with=column.compatible_with,
            )
        )

    for index, column in enumerate(declarations):
        if column.compatible_with is None or column.name not in valid_units:
            continue
        target = column.compatible_with
        if target in by_name:
            target_unit = valid_units.get(target)
            if target_unit is None:
                diagnostics.append(
                    _error(
                        "UNIT_REFERENCE_INVALID",
                        f"Compatibility target {target!r} has no valid physical unit.",
                        location=f"columns.{index}.compatible_with",
                        hint="Reference a column with a valid unit or use a unit expression.",
                    )
                )
                continue
        else:
            target_unit = target
        try:
            compatible = units_compatible(valid_units[column.name], target_unit)
        except (pint.errors.UndefinedUnitError, pint.errors.DefinitionSyntaxError) as exc:
            diagnostics.append(
                _error(
                    "UNIT_REFERENCE_INVALID",
                    f"Invalid compatibility unit {target_unit!r}: {exc}.",
                    location=f"columns.{index}.compatible_with",
                    hint="Use a declared column name or Pint-compatible unit expression.",
                )
            )
            continue
        if not compatible:
            diagnostics.append(
                _error(
                    "UNIT_INCOMPATIBLE",
                    f"Unit {valid_units[column.name]!r} is incompatible with {target_unit!r}.",
                    location=f"columns.{index}.compatible_with",
                    hint="Use units with the same physical dimensionality.",
                )
            )

    if diagnostics:
        raise DataValidationError(diagnostics=diagnostics)
    return dataset.with_column_metadata(tuple(metadata))
