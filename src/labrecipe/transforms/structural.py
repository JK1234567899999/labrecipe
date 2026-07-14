"""Explicit crop/select, stable sort, duplicate, and rename transforms."""

from __future__ import annotations

from collections.abc import Mapping
from types import MappingProxyType
from typing import Literal

import numpy as np
import pandas as pd
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_serializer,
    field_validator,
    model_validator,
)

from ..data.models import ColumnMetadata
from ..diagnostics import Diagnostic, DiagnosticSeverity
from ..errors import TransformError
from ..recipe.models import ColumnRole
from ..registry import ColumnSchema, ColumnSchemaEffect, TransformDescriptor
from .grouping import GroupContext
from .models import MethodEvidence, PointMask, TransformOutcome


class CropParams(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    axis: str = Field(min_length=1)
    minimum: float | None = Field(default=None, allow_inf_nan=False)
    maximum: float | None = Field(default=None, allow_inf_nan=False)
    retained_columns: tuple[str, ...] | None = None

    @model_validator(mode="after")
    def validate_bounds_and_columns(self) -> CropParams:
        if (
            self.minimum is not None
            and self.maximum is not None
            and self.minimum > self.maximum
        ):
            raise ValueError("minimum must be less than or equal to maximum")
        if self.retained_columns is not None:
            if not self.retained_columns:
                raise ValueError("retained_columns must not be empty when provided")
            if len(set(self.retained_columns)) != len(self.retained_columns):
                raise ValueError("retained_columns must be unique")
        return self


class SortParams(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    keys: tuple[str, ...] = Field(min_length=1)
    ascending: tuple[bool, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_sort(self) -> SortParams:
        if len(set(self.keys)) != len(self.keys):
            raise ValueError("sort keys must be unique")
        if len(self.keys) != len(self.ascending):
            raise ValueError("ascending must match the number of sort keys")
        return self


class DuplicateParams(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    subset: tuple[str, ...] = Field(min_length=1)
    policy: Literal["error", "flag", "drop_first", "drop_last"]

    @field_validator("subset")
    @classmethod
    def unique_subset(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        if len(set(value)) != len(value):
            raise ValueError("duplicate subset columns must be unique")
        return value


class RenameParams(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    mapping: Mapping[str, str]

    @field_validator("mapping", mode="after")
    @classmethod
    def validate_mapping(cls, value: Mapping[str, str]) -> Mapping[str, str]:
        copied = dict(value)
        if not copied:
            raise ValueError("rename mapping must not be empty")
        if any(not old or not new for old, new in copied.items()):
            raise ValueError("rename names must not be empty")
        if len(set(copied.values())) != len(copied):
            raise ValueError("rename outputs must be unique")
        return MappingProxyType(copied)

    @field_serializer("mapping")
    def serialize_mapping(self, value: Mapping[str, str]) -> dict[str, str]:
        return dict(value)


def _diagnostic(
    code: str,
    message: str,
    *,
    context: GroupContext,
    details: dict[str, object] | None = None,
    column: str | None = None,
) -> Diagnostic:
    return Diagnostic(
        code=code,
        severity=DiagnosticSeverity.ERROR,
        stage="transform.structural",
        message=message,
        location=f"columns.{column}" if column else "transforms",
        count=1,
        details={"group": dict(context.key), **(details or {})},
        hint="Use existing collision-free columns and an explicit structural policy.",
    )


def _fail(
    code: str,
    message: str,
    *,
    context: GroupContext,
    details: dict[str, object] | None = None,
    column: str | None = None,
) -> None:
    raise TransformError(
        diagnostics=[
            _diagnostic(
                code,
                message,
                context=context,
                details=details,
                column=column,
            )
        ]
    )


def _protected(metadata: tuple[ColumnMetadata, ...]) -> tuple[str, ...]:
    return tuple(
        item.name
        for item in metadata
        if item.role in {ColumnRole.GROUP, ColumnRole.REPLICATE}
    )


def _ids(positions: np.ndarray, context: GroupContext) -> tuple[int, ...]:
    return tuple(context.source_row_ids[int(index)] for index in positions)


def _column_metadata(
    metadata: tuple[ColumnMetadata, ...], names: tuple[str, ...]
) -> tuple[ColumnMetadata, ...]:
    by_name = {item.name: item for item in metadata}
    return tuple(by_name[name] for name in names)


def _crop_columns(
    metadata: tuple[ColumnMetadata, ...], retained: tuple[str, ...] | None
) -> tuple[str, ...]:
    if retained is None:
        return tuple(item.name for item in metadata)
    available = {item.name for item in metadata}
    missing = [name for name in retained if name not in available]
    if missing:
        raise ValueError(f"retained columns do not exist: {', '.join(missing)}")
    ordered = list(retained)
    for name in _protected(metadata):
        if name not in ordered:
            ordered.append(name)
    return tuple(ordered)


def crop_select(
    frame: pd.DataFrame,
    context: GroupContext,
    parameters: BaseModel,
    metadata: tuple[ColumnMetadata, ...],
) -> TransformOutcome:
    assert isinstance(parameters, CropParams)
    if parameters.axis not in frame:
        _fail(
            "CROP_AXIS_UNKNOWN",
            f"Crop axis {parameters.axis!r} does not exist.",
            context=context,
            column=parameters.axis,
        )
    if not pd.api.types.is_numeric_dtype(frame[parameters.axis]):
        _fail(
            "CROP_AXIS_NON_NUMERIC",
            "Crop axis must be numeric.",
            context=context,
            column=parameters.axis,
        )
    axis = frame[parameters.axis].to_numpy(dtype=float, na_value=np.nan)
    if not np.all(np.isfinite(axis)):
        _fail(
            "CROP_AXIS_NONFINITE",
            "Crop axis must contain only finite values.",
            context=context,
            column=parameters.axis,
        )
    keep = np.ones(len(frame), dtype=bool)
    if parameters.minimum is not None:
        keep &= axis >= parameters.minimum
    if parameters.maximum is not None:
        keep &= axis <= parameters.maximum
    output_columns = _crop_columns(metadata, parameters.retained_columns)
    retained_positions = np.flatnonzero(keep)
    removed_positions = np.flatnonzero(~keep)
    output_ids = _ids(retained_positions, context)
    removed_ids = _ids(removed_positions, context)
    masks = (
        (PointMask("excluded", removed_ids, parameters.axis, context.key),)
        if removed_ids
        else ()
    )
    evidence = MethodEvidence(
        "select_crop",
        {
            "group": dict(context.key),
            "axis": parameters.axis,
            "minimum": parameters.minimum,
            "maximum": parameters.maximum,
            "input_columns": [str(column) for column in frame.columns],
            "output_columns": list(output_columns),
            "input_row_count": len(frame),
            "output_row_count": len(output_ids),
            "row_delta": len(output_ids) - len(frame),
            "column_delta": len(output_columns) - len(frame.columns),
            "removed_source_row_ids": list(removed_ids),
        },
    )
    return TransformOutcome(
        frame.iloc[retained_positions].loc[:, list(output_columns)].reset_index(drop=True),
        output_ids,
        column_metadata=_column_metadata(metadata, output_columns),
        masks=masks,
        evidence=(evidence,),
    )


def stable_sort(
    frame: pd.DataFrame,
    context: GroupContext,
    parameters: BaseModel,
    metadata: tuple[ColumnMetadata, ...],
) -> TransformOutcome:
    del metadata
    assert isinstance(parameters, SortParams)
    missing = [name for name in parameters.keys if name not in frame]
    if missing:
        _fail(
            "SORT_COLUMN_UNKNOWN",
            f"Sort columns do not exist: {', '.join(missing)}.",
            context=context,
            details={"columns": missing},
        )
    sorted_frame = frame.sort_values(
        list(parameters.keys),
        ascending=list(parameters.ascending),
        kind="mergesort",
        na_position="last",
    )
    positions = sorted_frame.index.to_numpy(dtype=int)
    output_ids = _ids(positions, context)
    evidence = MethodEvidence(
        "stable_sort",
        {
            "group": dict(context.key),
            "keys": list(parameters.keys),
            "ascending": list(parameters.ascending),
            "algorithm": "mergesort",
            "input_source_row_ids": list(context.source_row_ids),
            "output_source_row_ids": list(output_ids),
            "row_delta": 0,
            "column_delta": 0,
        },
    )
    return TransformOutcome(
        sorted_frame.reset_index(drop=True),
        output_ids,
        evidence=(evidence,),
    )


def handle_duplicates(
    frame: pd.DataFrame,
    context: GroupContext,
    parameters: BaseModel,
    metadata: tuple[ColumnMetadata, ...],
) -> TransformOutcome:
    del metadata
    assert isinstance(parameters, DuplicateParams)
    missing = [name for name in parameters.subset if name not in frame]
    if missing:
        _fail(
            "DUPLICATE_COLUMN_UNKNOWN",
            f"Duplicate subset columns do not exist: {', '.join(missing)}.",
            context=context,
            details={"columns": missing},
        )
    all_duplicates = frame.duplicated(subset=list(parameters.subset), keep=False).to_numpy()
    duplicate_ids = _ids(np.flatnonzero(all_duplicates), context)
    if parameters.policy == "error" and duplicate_ids:
        _fail(
            "DUPLICATE_VALUES_PRESENT",
            "Duplicate rows exist for the declared subset.",
            context=context,
            details={"source_row_ids": list(duplicate_ids)},
        )
    masks: tuple[PointMask, ...] = ()
    output = frame.copy(deep=True)
    output_ids = context.source_row_ids
    removed_ids: tuple[int, ...] = ()
    if parameters.policy == "flag" and duplicate_ids:
        masks = (PointMask("flagged", duplicate_ids, None, context.key),)
    elif parameters.policy in {"drop_first", "drop_last"}:
        keep_choice = "last" if parameters.policy == "drop_first" else "first"
        remove = frame.duplicated(
            subset=list(parameters.subset), keep=keep_choice
        ).to_numpy()
        keep = ~remove
        removed_ids = _ids(np.flatnonzero(remove), context)
        output_ids = _ids(np.flatnonzero(keep), context)
        output = frame.loc[keep].reset_index(drop=True)
        if removed_ids:
            masks = (PointMask("excluded", removed_ids, None, context.key),)
    evidence = MethodEvidence(
        "duplicate_handling",
        {
            "group": dict(context.key),
            "subset": list(parameters.subset),
            "policy": parameters.policy,
            "duplicate_source_row_ids": list(duplicate_ids),
            "removed_source_row_ids": list(removed_ids),
            "input_row_count": len(frame),
            "output_row_count": len(output),
            "row_delta": len(output) - len(frame),
            "column_delta": 0,
        },
    )
    return TransformOutcome(
        output,
        output_ids,
        masks=masks,
        evidence=(evidence,),
    )


def rename_columns(
    frame: pd.DataFrame,
    context: GroupContext,
    parameters: BaseModel,
    metadata: tuple[ColumnMetadata, ...],
) -> TransformOutcome:
    assert isinstance(parameters, RenameParams)
    mapping = dict(parameters.mapping)
    available = set(frame.columns)
    missing = [name for name in mapping if name not in available]
    if missing:
        _fail(
            "RENAME_COLUMN_UNKNOWN",
            f"Rename source columns do not exist: {', '.join(missing)}.",
            context=context,
            details={"columns": missing},
        )
    protected = set(_protected(metadata))
    protected_renames = sorted(protected & mapping.keys())
    if protected_renames:
        _fail(
            "RENAME_GROUP_KEY_PROTECTED",
            "Group and replicate columns cannot be renamed in v1.",
            context=context,
            details={"columns": protected_renames},
        )
    resulting = [mapping.get(str(name), str(name)) for name in frame.columns]
    if len(set(resulting)) != len(resulting):
        _fail(
            "RENAME_OUTPUT_COLLISION",
            "Rename mapping would overwrite an existing column.",
            context=context,
            details={"output_columns": resulting},
        )
    output_metadata = tuple(
        ColumnMetadata(
            mapping.get(item.name, item.name),
            item.role,
            item.dtype,
            item.unit,
            item.unitless,
            mapping.get(item.compatible_with, item.compatible_with)
            if item.compatible_with is not None
            else None,
        )
        for item in metadata
    )
    evidence = MethodEvidence(
        "column_rename",
        {
            "group": dict(context.key),
            "mapping": mapping,
            "input_columns": [str(column) for column in frame.columns],
            "output_columns": resulting,
            "row_delta": 0,
            "column_delta": 0,
            "units": {item.name: item.unit for item in output_metadata},
        },
    )
    return TransformOutcome(
        frame.rename(columns=mapping),
        context.source_row_ids,
        column_metadata=output_metadata,
        evidence=(evidence,),
    )


def _crop_schema(
    schema: tuple[ColumnSchema, ...], parameters: BaseModel
) -> tuple[ColumnSchema, ...]:
    assert isinstance(parameters, CropParams)
    by_name = {item.name: item for item in schema}
    if parameters.axis not in by_name:
        raise ValueError(f"crop axis does not exist: {parameters.axis}")
    if parameters.retained_columns is None:
        return schema
    missing = [name for name in parameters.retained_columns if name not in by_name]
    if missing:
        raise ValueError(f"retained columns do not exist: {', '.join(missing)}")
    output = list(parameters.retained_columns)
    for item in schema:
        if item.role in {ColumnRole.GROUP, ColumnRole.REPLICATE} and item.name not in output:
            output.append(item.name)
    return tuple(by_name[name] for name in output)


def _reference_schema(
    schema: tuple[ColumnSchema, ...], names: tuple[str, ...]
) -> tuple[ColumnSchema, ...]:
    available = {item.name for item in schema}
    missing = [name for name in names if name not in available]
    if missing:
        raise ValueError(f"input columns do not exist: {', '.join(missing)}")
    return schema


def _sort_schema(
    schema: tuple[ColumnSchema, ...], parameters: BaseModel
) -> tuple[ColumnSchema, ...]:
    assert isinstance(parameters, SortParams)
    return _reference_schema(schema, parameters.keys)


def _duplicate_schema(
    schema: tuple[ColumnSchema, ...], parameters: BaseModel
) -> tuple[ColumnSchema, ...]:
    assert isinstance(parameters, DuplicateParams)
    return _reference_schema(schema, parameters.subset)


def _duplicate_semantics(
    parameters: BaseModel,
) -> Literal["preserve", "filter", "reorder"]:
    assert isinstance(parameters, DuplicateParams)
    return "filter" if parameters.policy in {"drop_first", "drop_last"} else "preserve"


def _rename_schema(
    schema: tuple[ColumnSchema, ...], parameters: BaseModel
) -> tuple[ColumnSchema, ...]:
    assert isinstance(parameters, RenameParams)
    mapping = dict(parameters.mapping)
    names = [item.name for item in schema]
    missing = [name for name in mapping if name not in names]
    if missing:
        raise ValueError(f"rename columns do not exist: {', '.join(missing)}")
    protected = [
        item.name
        for item in schema
        if item.role in {ColumnRole.GROUP, ColumnRole.REPLICATE} and item.name in mapping
    ]
    if protected:
        raise ValueError(f"group/replicate columns are protected: {', '.join(protected)}")
    output_names = [mapping.get(name, name) for name in names]
    if len(set(output_names)) != len(output_names):
        raise ValueError("rename effect creates duplicate output columns")
    return tuple(
        ColumnSchema(mapping.get(item.name, item.name), item.role, item.unit, item.unitless)
        for item in schema
    )


def crop_descriptor() -> TransformDescriptor:
    return TransformDescriptor(
        name="select.crop",
        parameter_model=CropParams,
        callable=crop_select,
        row_semantics="filter",
        schema_effect=ColumnSchemaEffect("drop", resolver=_crop_schema),
        preconditions=("finite numeric axis", "protected grouping columns"),
    )


def sort_descriptor() -> TransformDescriptor:
    return TransformDescriptor(
        name="sort.stable",
        parameter_model=SortParams,
        callable=stable_sort,
        row_semantics="reorder",
        schema_effect=ColumnSchemaEffect("preserve", resolver=_sort_schema),
        preconditions=("declared sort keys",),
    )


def duplicate_descriptor() -> TransformDescriptor:
    return TransformDescriptor(
        name="duplicates.handle",
        parameter_model=DuplicateParams,
        callable=handle_duplicates,
        row_semantics=_duplicate_semantics,
        schema_effect=ColumnSchemaEffect("preserve", resolver=_duplicate_schema),
        preconditions=("declared duplicate subset",),
    )


def rename_descriptor() -> TransformDescriptor:
    return TransformDescriptor(
        name="column.rename",
        parameter_model=RenameParams,
        callable=rename_columns,
        row_semantics="preserve",
        schema_effect=ColumnSchemaEffect("rename", resolver=_rename_schema),
        input_parameter_fields=("mapping",),
        output_parameter_fields=("mapping",),
        preconditions=("collision-free mapping", "protected grouping columns"),
    )
