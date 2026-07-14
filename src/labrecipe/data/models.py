"""Immutable data-ingestion and inspection value objects."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any, Literal

import pandas as pd

from ..diagnostics import Diagnostic
from ..recipe.models import ColumnRole


@dataclass(frozen=True, slots=True)
class SourceFacts:
    logical_name: str
    format: Literal["csv", "tsv", "xlsx"]
    sha256: str
    byte_size: int

    def as_record(self) -> dict[str, str | int]:
        return {
            "logical_name": self.logical_name,
            "format": self.format,
            "sha256": self.sha256,
            "byte_size": self.byte_size,
        }


@dataclass(frozen=True, slots=True)
class ParserFacts:
    format: Literal["csv", "tsv", "xlsx"]
    encoding: str | None
    delimiter: str | None
    header: int
    decimal: str
    thousands: str | None
    na_values: tuple[str, ...]
    keep_default_na: bool
    quoting: int
    date_policy: Literal["none", "iso8601"]
    date_columns: tuple[str, ...]
    engine: Literal["python", "c", "openpyxl"]
    dtypes: Mapping[str, str] = field(default_factory=dict)
    sheet: str | None = None
    cell_range: str | None = None
    header_row: int | None = None
    formula_policy: Literal["error", "cached_value"] | None = None
    merged_cell_policy: Literal["error", "blank"] | None = None
    openpyxl_version: str | None = None
    defusedxml_version: str | None = None
    workbook_rows: int | None = None
    workbook_columns: int | None = None
    selected_rows: int | None = None
    selected_columns: int | None = None
    selected_cells: int | None = None
    limits: Mapping[str, int] = field(default_factory=dict)
    findings: tuple[Diagnostic, ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(self, "dtypes", MappingProxyType(dict(self.dtypes)))
        object.__setattr__(self, "limits", MappingProxyType(dict(self.limits)))

    def as_record(self) -> dict[str, Any]:
        record: dict[str, Any] = {
            "format": self.format,
            "encoding": self.encoding,
            "delimiter": self.delimiter,
            "header": self.header,
            "decimal": self.decimal,
            "thousands": self.thousands,
            "na_values": list(self.na_values),
            "keep_default_na": self.keep_default_na,
            "quoting": self.quoting,
            "date_policy": self.date_policy,
            "date_columns": list(self.date_columns),
            "engine": self.engine,
            "dtypes": dict(self.dtypes),
        }
        if self.format == "xlsx":
            record.update(
                {
                    "sheet": self.sheet,
                    "range": self.cell_range,
                    "header_row": self.header_row,
                    "formula_policy": self.formula_policy,
                    "merged_cell_policy": self.merged_cell_policy,
                    "openpyxl_version": self.openpyxl_version,
                    "defusedxml_version": self.defusedxml_version,
                    "workbook_rows": self.workbook_rows,
                    "workbook_columns": self.workbook_columns,
                    "selected_rows": self.selected_rows,
                    "selected_columns": self.selected_columns,
                    "selected_cells": self.selected_cells,
                    "limits": dict(self.limits),
                    "findings": [finding.as_record() for finding in self.findings],
                }
            )
        return record


@dataclass(frozen=True, slots=True)
class ColumnMetadata:
    name: str
    role: ColumnRole
    dtype: str
    unit: str | None
    unitless: bool
    compatible_with: str | None = None


@dataclass(frozen=True, slots=True)
class SourceLocation:
    logical_record: int
    physical_start_line: int
    physical_end_line: int
    physical_start_cell: str | None = None
    physical_end_cell: str | None = None

    def as_record(self) -> dict[str, int | str]:
        record: dict[str, int | str] = {
            "logical_record": self.logical_record,
            "physical_start_line": self.physical_start_line,
            "physical_end_line": self.physical_end_line,
        }
        if self.physical_start_cell is not None:
            record["physical_start_cell"] = self.physical_start_cell
        if self.physical_end_cell is not None:
            record["physical_end_cell"] = self.physical_end_cell
        return record


@dataclass(frozen=True, slots=True, init=False)
class LoadedDataset:
    """Frozen container returning defensive dataframe copies to prevent source-stage mutation."""

    _frame: pd.DataFrame
    source_facts: SourceFacts
    parser_facts: ParserFacts
    source_locations: tuple[SourceLocation, ...]
    column_metadata: tuple[ColumnMetadata, ...]

    def __init__(
        self,
        frame: pd.DataFrame,
        source_facts: SourceFacts,
        parser_facts: ParserFacts,
        source_rows: tuple[int | SourceLocation, ...],
        column_metadata: tuple[ColumnMetadata, ...] = (),
    ) -> None:
        object.__setattr__(self, "_frame", frame.copy(deep=True))
        object.__setattr__(self, "source_facts", source_facts)
        object.__setattr__(self, "parser_facts", parser_facts)
        locations = tuple(
            row
            if isinstance(row, SourceLocation)
            else SourceLocation(index + 1, row, row)
            for index, row in enumerate(source_rows)
        )
        object.__setattr__(self, "source_locations", locations)
        object.__setattr__(self, "column_metadata", tuple(column_metadata))

    @property
    def frame(self) -> pd.DataFrame:
        return self._frame.copy(deep=True)

    @property
    def source_rows(self) -> tuple[int, ...]:
        """Compatibility view returning each record's physical start line."""

        return tuple(location.physical_start_line for location in self.source_locations)

    def with_column_metadata(self, metadata: tuple[ColumnMetadata, ...]) -> LoadedDataset:
        return LoadedDataset(
            self._frame,
            self.source_facts,
            self.parser_facts,
            self.source_locations,
            metadata,
        )
