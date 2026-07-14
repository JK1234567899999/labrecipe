"""Strict immutable Pydantic models for version 1 recipes."""

from __future__ import annotations

import math
import re
from collections.abc import Mapping
from enum import StrEnum
from pathlib import PurePosixPath
from types import MappingProxyType
from typing import Annotated, Any, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    field_serializer,
    field_validator,
    model_validator,
)

type JsonScalar = str | int | float | bool | None
type JsonValue = JsonScalar | list[JsonValue] | dict[str, JsonValue]


def _validate_json(value: Any, *, location: str = "parameters") -> JsonValue:
    if value is None or isinstance(value, str | bool | int):
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError(f"{location} must contain only finite numbers")
        return value
    if isinstance(value, Mapping):
        result: dict[str, JsonValue] = {}
        for key, item in value.items():
            if not isinstance(key, str):
                raise ValueError(f"{location} keys must be strings")
            result[key] = _validate_json(item, location=f"{location}.{key}")
        return result
    if isinstance(value, list | tuple):
        return [_validate_json(item, location=f"{location}[]") for item in value]
    raise ValueError(f"{location} contains unsupported value {type(value).__name__}")


def _freeze_json(value: JsonValue) -> Any:
    if isinstance(value, dict):
        return MappingProxyType({key: _freeze_json(item) for key, item in value.items()})
    if isinstance(value, list):
        return tuple(_freeze_json(item) for item in value)
    return value


class FrozenModel(BaseModel):
    """Base class for strict, version-stable recipe nodes."""

    model_config = ConfigDict(frozen=True, extra="forbid", validate_default=True)


class ColumnRole(StrEnum):
    AXIS = "axis"
    SIGNAL = "signal"
    GROUP = "group"
    REPLICATE = "replicate"
    METADATA = "metadata"
    IGNORED = "ignored"


class ParserConfig(FrozenModel):
    """All effective delimited-reader facts that can change interpretation."""

    encoding: str = "utf-8"
    delimiter: str | None = None
    header: int = Field(default=0, ge=0, strict=True)
    decimal: str = Field(default=".", min_length=1, max_length=1)
    thousands: str | None = Field(default=None, min_length=1, max_length=1)
    na_values: tuple[str, ...] = ()
    keep_default_na: StrictBool = False
    quoting: Literal[0, 1, 2, 3] = 0
    date_policy: Literal["none", "iso8601"] = "none"
    date_columns: tuple[str, ...] = ()
    engine: Literal["python", "c"] = "python"
    dtypes: Mapping[str, Literal["string", "float", "int", "boolean"]] = Field(
        default_factory=dict
    )

    @field_validator("dtypes", mode="after")
    @classmethod
    def freeze_dtypes(
        cls, value: Mapping[str, Literal["string", "float", "int", "boolean"]]
    ) -> Mapping[str, Literal["string", "float", "int", "boolean"]]:
        return MappingProxyType(dict(value))

    @field_serializer("dtypes")
    def serialize_dtypes(
        self, value: Mapping[str, Literal["string", "float", "int", "boolean"]]
    ) -> dict[str, Literal["string", "float", "int", "boolean"]]:
        return dict(value)


class SourceConfig(FrozenModel):
    """One local delimited source with a machine-independent logical path."""

    path: str = Field(min_length=1)
    format: Literal["csv", "tsv"]
    parser: ParserConfig = Field(default_factory=ParserConfig)

    @model_validator(mode="after")
    def resolve_format_parser_defaults(self) -> SourceConfig:
        if self.parser.delimiter is None:
            delimiter = "," if self.format == "csv" else "\t"
            resolved = self.parser.model_copy(update={"delimiter": delimiter})
            object.__setattr__(self, "parser", resolved)
        return self

    @field_validator("path")
    @classmethod
    def normalize_relative_path(cls, value: str) -> str:
        candidate = value.replace("\\", "/")
        path = PurePosixPath(candidate)
        if path.is_absolute() or (len(candidate) >= 2 and candidate[1] == ":"):
            raise ValueError("source.path must be relative to the recipe directory")
        parts = [part for part in path.parts if part not in ("", ".")]
        if not parts or ".." in parts:
            raise ValueError("source.path must stay within the recipe directory")
        return PurePosixPath(*parts).as_posix()


XLSX_MAX_COMPRESSED_BYTES = 67_108_864
XLSX_MAX_ZIP_MEMBERS = 10_000
XLSX_MAX_UNCOMPRESSED_BYTES = 536_870_912
XLSX_MAX_SHEETS = 128
XLSX_MAX_ROWS = 200_000
XLSX_MAX_COLUMNS = 2_048
XLSX_MAX_CELLS = 2_000_000
_CLOSED_A1_RANGE = re.compile(r"^([A-Za-z]+)([1-9][0-9]*):([A-Za-z]+)([1-9][0-9]*)$")


def _column_number(label: str) -> int:
    number = 0
    for character in label.upper():
        number = number * 26 + ord(character) - ord("A") + 1
    return number


class XlsxSourceSpec(FrozenModel):
    """One explicitly bounded named worksheet from an OOXML workbook."""

    path: str = Field(min_length=1)
    format: Literal["xlsx"]
    sheet: str = Field(min_length=1)
    range: str = Field(pattern=r"^[A-Za-z]+[1-9][0-9]*:[A-Za-z]+[1-9][0-9]*$")
    header_row: int = Field(ge=0, strict=True)
    engine: Literal["openpyxl"] = "openpyxl"
    formula_policy: Literal["error", "cached_value"]
    merged_cell_policy: Literal["error", "blank"]
    max_compressed_bytes: int = Field(
        default=XLSX_MAX_COMPRESSED_BYTES,
        ge=1,
        le=XLSX_MAX_COMPRESSED_BYTES,
        strict=True,
    )
    max_zip_members: int = Field(
        default=XLSX_MAX_ZIP_MEMBERS, ge=1, le=XLSX_MAX_ZIP_MEMBERS, strict=True
    )
    max_uncompressed_bytes: int = Field(
        default=XLSX_MAX_UNCOMPRESSED_BYTES,
        ge=1,
        le=XLSX_MAX_UNCOMPRESSED_BYTES,
        strict=True,
    )
    max_sheets: int = Field(default=XLSX_MAX_SHEETS, ge=1, le=XLSX_MAX_SHEETS, strict=True)
    max_rows: int = Field(default=XLSX_MAX_ROWS, ge=1, le=XLSX_MAX_ROWS, strict=True)
    max_columns: int = Field(
        default=XLSX_MAX_COLUMNS, ge=1, le=XLSX_MAX_COLUMNS, strict=True
    )
    max_cells: int = Field(default=XLSX_MAX_CELLS, ge=1, le=XLSX_MAX_CELLS, strict=True)

    @field_validator("path")
    @classmethod
    def normalize_xlsx_path(cls, value: str) -> str:
        candidate = SourceConfig.normalize_relative_path(value)
        if PurePosixPath(candidate).suffix.lower() != ".xlsx":
            raise ValueError("xlsx source.path must end with .xlsx; .xls and .xlsm are unsupported")
        return candidate

    @field_validator("sheet")
    @classmethod
    def require_named_sheet(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("source.sheet must be a nonempty named worksheet")
        return value

    @field_validator("range")
    @classmethod
    def normalize_closed_range(cls, value: str) -> str:
        match = _CLOSED_A1_RANGE.fullmatch(value)
        if match is None:
            raise ValueError("source.range must be one closed A1 range such as A1:F1000")
        start_column, start_row, end_column, end_row = match.groups()
        if int(start_row) > int(end_row) or _column_number(start_column) > _column_number(
            end_column
        ):
            raise ValueError("source.range coordinates must not be reversed")
        return f"{start_column.upper()}{start_row}:{end_column.upper()}{end_row}"

    @model_validator(mode="after")
    def validate_selected_bounds(self) -> XlsxSourceSpec:
        match = _CLOSED_A1_RANGE.fullmatch(self.range)
        assert match is not None
        start_column, start_row, end_column, end_row = match.groups()
        rows = int(end_row) - int(start_row) + 1
        columns = _column_number(end_column) - _column_number(start_column) + 1
        if self.header_row >= rows:
            raise ValueError("source.header_row must be inside source.range")
        if rows > self.max_rows:
            raise ValueError("source.range exceeds source.max_rows")
        if columns > self.max_columns:
            raise ValueError("source.range exceeds source.max_columns")
        if rows * columns > self.max_cells:
            raise ValueError("source.range exceeds source.max_cells")
        return self


type SourceSpec = Annotated[SourceConfig | XlsxSourceSpec, Field(discriminator="format")]


class ColumnSpec(FrozenModel):
    """A declared source column, scientific role, and physical unit."""

    name: str = Field(min_length=1)
    role: ColumnRole
    unit: str | None = Field(default=None, min_length=1)
    unitless: StrictBool = False
    compatible_with: str | None = Field(default=None, min_length=1)

    @model_validator(mode="after")
    def validate_unit_declaration(self) -> ColumnSpec:
        if self.unit is not None and self.unitless:
            raise ValueError("declare either unit or unitless, not both")
        scientific = self.role in {ColumnRole.AXIS, ColumnRole.SIGNAL}
        if scientific and self.unit is None and not self.unitless:
            raise ValueError("axis and signal columns require a unit or unitless: true")
        return self


class ValidationPolicy(FrozenModel):
    """Preflight quality policy; checks never repair data."""

    promote_warnings: tuple[str, ...] = ()
    minimum_observations: int = Field(default=2, ge=1, strict=True)
    gap_factor: float = Field(default=5.0, gt=1.0, allow_inf_nan=False, strict=True)

    @field_validator("promote_warnings")
    @classmethod
    def unique_codes(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        if len(value) != len(set(value)):
            raise ValueError("promote_warnings must contain unique diagnostic codes")
        return value


class OperationSpec(FrozenModel):
    """Common static fields for a named operation."""

    id: str = Field(min_length=1, pattern=r"^[A-Za-z][A-Za-z0-9_-]*$")
    operation: str = Field(min_length=1, pattern=r"^[a-z][a-z0-9_.-]*$")
    parameters: Mapping[str, JsonValue] = Field(default_factory=dict)

    @field_validator("parameters", mode="before")
    @classmethod
    def json_parameters(cls, value: Any) -> Mapping[str, JsonValue]:
        safe = _validate_json(value)
        if not isinstance(safe, dict):
            raise ValueError("parameters must be a JSON object")
        return safe

    @model_validator(mode="after")
    def freeze_parameters(self) -> OperationSpec:
        object.__setattr__(self, "parameters", _freeze_json(_validate_json(self.parameters)))
        return self

    @field_serializer("parameters")
    def serialize_parameters(self, value: Mapping[str, JsonValue]) -> dict[str, JsonValue]:
        serialized = _validate_json(value)
        assert isinstance(serialized, dict)
        return serialized


class TransformSpec(OperationSpec):
    input_stage: str = "raw"
    output_stage: str = Field(min_length=1)
    columns: tuple[str, ...] = ()


class AnalysisSpec(OperationSpec):
    stage: str = "raw"
    columns: tuple[str, ...] = ()


class FigureSpec(OperationSpec):
    stage: str = "raw"
    columns: tuple[str, ...] = ()
    analyses: tuple[str, ...] = ()


class NumericTolerance(FrozenModel):
    """Reference-oriented tolerance for one floating artifact column."""

    rtol: float = Field(default=1e-12, ge=0.0, allow_inf_nan=False, strict=True)
    atol: float = Field(default=0.0, ge=0.0, allow_inf_nan=False, strict=True)


class OutputsConfig(FrozenModel):
    directory: str = "labrecipe-output"
    stage_selection: Literal["all_derived"] | tuple[str, ...] = "all_derived"
    data_formats: tuple[Literal["csv"], ...] = ("csv",)
    figure_formats: tuple[Literal["png", "svg", "pdf"], ...] = ("png",)
    default_numeric_tolerance: NumericTolerance | None = Field(
        default_factory=NumericTolerance
    )
    numeric_tolerances: Mapping[str, Mapping[str, NumericTolerance]] = Field(
        default_factory=dict
    )

    @field_validator("directory")
    @classmethod
    def normalize_output_directory(cls, value: str) -> str:
        candidate = value.replace("\\", "/")
        path = PurePosixPath(candidate)
        if path.is_absolute() or (len(candidate) >= 2 and candidate[1] == ":"):
            raise ValueError("outputs.directory must be a relative logical path")
        parts = [part for part in path.parts if part not in ("", ".")]
        if not parts or ".." in parts:
            raise ValueError("outputs.directory must stay within the recipe directory")
        return PurePosixPath(*parts).as_posix()

    @field_validator("stage_selection")
    @classmethod
    def validate_stage_selection(
        cls, value: Literal["all_derived"] | tuple[str, ...]
    ) -> Literal["all_derived"] | tuple[str, ...]:
        if isinstance(value, tuple) and (
            not value or len(value) != len(set(value)) or any(not item for item in value)
        ):
            raise ValueError("outputs.stage_selection must contain unique nonempty stage IDs")
        return value

    @field_validator("data_formats", "figure_formats")
    @classmethod
    def validate_output_formats(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        if not value or len(value) != len(set(value)):
            raise ValueError("output formats must be unique and nonempty")
        return value

    @field_validator("numeric_tolerances", mode="after")
    @classmethod
    def freeze_numeric_tolerances(
        cls, value: Mapping[str, Mapping[str, NumericTolerance]]
    ) -> Mapping[str, Mapping[str, NumericTolerance]]:
        frozen: dict[str, Mapping[str, NumericTolerance]] = {}
        for artifact, columns in value.items():
            if not artifact or not columns or any(not column for column in columns):
                raise ValueError("numeric tolerance stage and column IDs must be nonempty")
            frozen[artifact] = MappingProxyType(dict(columns))
        return MappingProxyType(frozen)

    @field_serializer("numeric_tolerances")
    def serialize_numeric_tolerances(
        self, value: Mapping[str, Mapping[str, NumericTolerance]]
    ) -> dict[str, dict[str, dict[str, float]]]:
        return {
            stage: {
                column: tolerance.model_dump(mode="json")
                for column, tolerance in columns.items()
            }
            for stage, columns in value.items()
        }


class Recipe(FrozenModel):
    """Complete schema-versioned recipe resolved with every default."""

    schema_version: Literal[1]
    source: SourceSpec
    columns: tuple[ColumnSpec, ...]
    validation: ValidationPolicy = Field(default_factory=ValidationPolicy)
    transforms: tuple[TransformSpec, ...] = ()
    analyses: tuple[AnalysisSpec, ...] = ()
    figures: tuple[FigureSpec, ...] = ()
    outputs: OutputsConfig = Field(default_factory=OutputsConfig)
    random_seed: int | None = Field(default=None, ge=0, strict=True)

    @model_validator(mode="after")
    def validate_unique_declarations(self) -> Recipe:
        column_names = [column.name for column in self.columns]
        if len(column_names) != len(set(column_names)):
            raise ValueError("column names must be unique")
        if not any(column.role is ColumnRole.AXIS for column in self.columns):
            raise ValueError("at least one axis column is required")
        if not any(column.role is ColumnRole.SIGNAL for column in self.columns):
            raise ValueError("at least one signal column is required")

        operation_ids = [
            operation.id for operation in (*self.transforms, *self.analyses, *self.figures)
        ]
        if len(operation_ids) != len(set(operation_ids)):
            raise ValueError("operation IDs must be unique across the recipe")
        return self


def recipe_json_schema() -> dict[str, Any]:
    """Return the version 1 JSON Schema for authoring and tooling."""

    return Recipe.model_json_schema()
