"""Bounded, byte-faithful adapter for one named range in an OOXML workbook."""

from __future__ import annotations

import io
import posixpath
import zipfile
from dataclasses import dataclass
from importlib import metadata
from pathlib import PurePosixPath
from typing import Any

import pandas as pd

from ..diagnostics import Diagnostic, DiagnosticSeverity
from ..errors import SourceFormatError
from ..hashing import hash_bytes
from ..recipe.models import XlsxSourceSpec
from .models import LoadedDataset, ParserFacts, SourceFacts, SourceLocation

_MAIN_NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
_DOC_REL_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_PKG_REL_NS = "http://schemas.openxmlformats.org/package/2006/relationships"


@dataclass(frozen=True, slots=True)
class _WorkbookMetadata:
    sheet_xml: bytes
    sheet_state: str
    declared_range: str | None
    merged_ranges: tuple[str, ...]
    hidden_rows: tuple[int, ...]
    hidden_columns: tuple[tuple[int, int], ...]
    sheet_count: int


def _diagnostic(
    code: str,
    message: str,
    *,
    location: str,
    hint: str,
    severity: DiagnosticSeverity = DiagnosticSeverity.ERROR,
    count: int = 1,
    details: dict[str, Any] | None = None,
) -> Diagnostic:
    return Diagnostic(
        code=code,
        severity=severity,
        stage="source",
        message=message,
        location=location,
        count=count,
        details=details or {},
        hint=hint,
    )


def _fail(
    code: str,
    message: str,
    *,
    location: str,
    hint: str,
    count: int = 1,
    details: dict[str, Any] | None = None,
) -> SourceFormatError:
    return SourceFormatError(
        diagnostics=[
            _diagnostic(
                code,
                message,
                location=location,
                hint=hint,
                count=count,
                details=details,
            )
        ]
    )


def _safe_member_name(name: str) -> bool:
    path = PurePosixPath(name)
    return not path.is_absolute() and ".." not in path.parts and "\\" not in name


def _relationship_target(target: str) -> str:
    if target.startswith("/"):
        resolved = target.removeprefix("/")
    else:
        resolved = posixpath.normpath(posixpath.join("xl", target))
    if not _safe_member_name(resolved):
        raise _fail(
            "XLSX_RELATIONSHIP_UNSAFE",
            "The worksheet relationship points outside the workbook archive.",
            location="source.sheet",
            hint="Re-export the workbook as a normal .xlsx file.",
        )
    return resolved


def _preflight_archive(content: bytes, source: XlsxSourceSpec) -> _WorkbookMetadata:
    if len(content) > source.max_compressed_bytes:
        raise _fail(
            "XLSX_COMPRESSED_SIZE_LIMIT",
            "Workbook bytes exceed the declared compressed-size limit.",
            location="source.max_compressed_bytes",
            hint="Export a smaller bounded workbook or lower its embedded content.",
            details={"actual": len(content), "limit": source.max_compressed_bytes},
        )
    try:
        archive = zipfile.ZipFile(io.BytesIO(content), mode="r")
    except (OSError, zipfile.BadZipFile) as exc:
        raise _fail(
            "XLSX_ZIP_INVALID",
            "The source is not a valid .xlsx ZIP archive.",
            location="source.path",
            hint="Re-export the workbook as an unencrypted .xlsx file.",
        ) from exc

    try:
        members = archive.infolist()
        if len(members) > source.max_zip_members:
            raise _fail(
                "XLSX_ZIP_MEMBER_LIMIT",
                "Workbook archive contains too many members.",
                location="source.max_zip_members",
                hint="Remove embedded objects or export a smaller workbook.",
                count=len(members),
                details={"actual": len(members), "limit": source.max_zip_members},
            )
        unsafe = tuple(info.filename for info in members if not _safe_member_name(info.filename))
        if unsafe:
            raise _fail(
                "XLSX_ZIP_MEMBER_UNSAFE",
                "Workbook archive contains an unsafe member path.",
                location="source.path",
                hint="Re-export the workbook with a standards-compliant spreadsheet tool.",
                count=len(unsafe),
                details={"members": list(unsafe)},
            )
        encrypted = tuple(info.filename for info in members if info.flag_bits & 0x1)
        if encrypted:
            raise _fail(
                "XLSX_ZIP_ENCRYPTED",
                "Encrypted workbook archive members are unsupported.",
                location="source.path",
                hint="Remove workbook encryption before analysis.",
                count=len(encrypted),
                details={"members": list(encrypted)},
            )
        uncompressed = sum(info.file_size for info in members)
        if uncompressed > source.max_uncompressed_bytes:
            raise _fail(
                "XLSX_UNCOMPRESSED_SIZE_LIMIT",
                "Workbook archive expands beyond the declared limit.",
                location="source.max_uncompressed_bytes",
                hint="Remove embedded objects or export a smaller workbook.",
                details={"actual": uncompressed, "limit": source.max_uncompressed_bytes},
            )
        names = {info.filename for info in members}
        required = {"xl/workbook.xml", "xl/_rels/workbook.xml.rels"}
        if not required <= names:
            raise _fail(
                "XLSX_WORKBOOK_INVALID",
                "Workbook archive is missing required OOXML parts.",
                location="source.path",
                hint="Re-export the source as a complete .xlsx workbook.",
            )

        from defusedxml import ElementTree

        try:
            workbook_root = ElementTree.fromstring(archive.read("xl/workbook.xml"))
            relationships_root = ElementTree.fromstring(
                archive.read("xl/_rels/workbook.xml.rels")
            )
        except Exception as exc:
            raise _fail(
                "XLSX_XML_INVALID",
                "Workbook metadata XML could not be parsed safely.",
                location="source.path",
                hint="Re-export the workbook with a standards-compliant spreadsheet tool.",
            ) from exc

        sheets = workbook_root.findall(f".//{{{_MAIN_NS}}}sheet")
        if len(sheets) > source.max_sheets:
            raise _fail(
                "XLSX_SHEET_LIMIT",
                "Workbook contains more worksheets than the declared limit.",
                location="source.max_sheets",
                hint="Remove unrelated worksheets or export only the required data.",
                count=len(sheets),
                details={"actual": len(sheets), "limit": source.max_sheets},
            )
        matches = [sheet for sheet in sheets if sheet.attrib.get("name") == source.sheet]
        if not matches:
            raise _fail(
                "XLSX_SHEET_MISSING",
                f"Named worksheet {source.sheet!r} does not exist.",
                location="source.sheet",
                hint="Use the exact worksheet name shown in the workbook.",
                details={"available": [item.attrib.get("name", "") for item in sheets]},
            )
        selected = matches[0]
        relationship_id = selected.attrib.get(f"{{{_DOC_REL_NS}}}id")
        relationships = {
            item.attrib.get("Id"): item
            for item in relationships_root.findall(f".//{{{_PKG_REL_NS}}}Relationship")
        }
        relationship = relationships.get(relationship_id)
        if relationship is None or relationship.attrib.get("TargetMode") == "External":
            raise _fail(
                "XLSX_WORKSHEET_RELATIONSHIP_INVALID",
                "Named worksheet has no safe internal workbook relationship.",
                location="source.sheet",
                hint="Re-export the workbook without external worksheet links.",
            )
        target = _relationship_target(relationship.attrib.get("Target", ""))
        if target not in names:
            raise _fail(
                "XLSX_WORKSHEET_MISSING",
                "Named worksheet XML is missing from the workbook archive.",
                location="source.sheet",
                hint="Re-export the workbook as a complete .xlsx file.",
            )
        sheet_xml = archive.read(target)
        try:
            sheet_root = ElementTree.fromstring(sheet_xml)
        except Exception as exc:
            raise _fail(
                "XLSX_XML_INVALID",
                "Worksheet XML could not be parsed safely.",
                location="source.sheet",
                hint="Re-export the worksheet as a valid .xlsx file.",
            ) from exc
    finally:
        archive.close()

    dimension = sheet_root.find(f".//{{{_MAIN_NS}}}dimension")
    declared_range = dimension.attrib.get("ref") if dimension is not None else None
    merged_ranges = tuple(
        item.attrib["ref"]
        for item in sheet_root.findall(f".//{{{_MAIN_NS}}}mergeCell")
        if "ref" in item.attrib
    )
    hidden_rows = tuple(
        int(item.attrib["r"])
        for item in sheet_root.findall(f".//{{{_MAIN_NS}}}row")
        if item.attrib.get("hidden") in {"1", "true", "True"} and "r" in item.attrib
    )
    hidden_columns = tuple(
        (int(item.attrib["min"]), int(item.attrib["max"]))
        for item in sheet_root.findall(f".//{{{_MAIN_NS}}}col")
        if item.attrib.get("hidden") in {"1", "true", "True"}
        and "min" in item.attrib
        and "max" in item.attrib
    )
    return _WorkbookMetadata(
        sheet_xml=sheet_xml,
        sheet_state=selected.attrib.get("state", "visible"),
        declared_range=declared_range,
        merged_ranges=merged_ranges,
        hidden_rows=hidden_rows,
        hidden_columns=hidden_columns,
        sheet_count=len(sheets),
    )


def _intersects(first: tuple[int, int, int, int], second: tuple[int, int, int, int]) -> bool:
    first_min_col, first_min_row, first_max_col, first_max_row = first
    second_min_col, second_min_row, second_max_col, second_max_row = second
    return not (
        first_max_col < second_min_col
        or second_max_col < first_min_col
        or first_max_row < second_min_row
        or second_max_row < first_min_row
    )


def _warning(
    code: str, message: str, *, count: int, details: dict[str, Any], hint: str
) -> Diagnostic:
    return _diagnostic(
        code,
        message,
        location="source.range",
        hint=hint,
        severity=DiagnosticSeverity.WARNING,
        count=count,
        details=details,
    )


def load_xlsx_bytes(source: XlsxSourceSpec, content: bytes) -> LoadedDataset:
    """Inspect and parse independent in-memory views of one fingerprinted bytes value."""

    workbook_metadata = _preflight_archive(content, source)

    from openpyxl import load_workbook
    from openpyxl.utils import get_column_letter, range_boundaries

    selected_bounds = range_boundaries(source.range)
    min_column, min_row, max_column, max_row = selected_bounds
    selected_rows = max_row - min_row + 1
    selected_columns = max_column - min_column + 1
    selected_cells = selected_rows * selected_columns
    if (
        selected_rows > source.max_rows
        or selected_columns > source.max_columns
        or selected_cells > source.max_cells
    ):
        raise _fail(
            "XLSX_SELECTED_DIMENSION_LIMIT",
            "Selected worksheet range exceeds its declared bounds.",
            location="source.range",
            hint="Select a smaller closed A1 range.",
            details={
                "rows": selected_rows,
                "columns": selected_columns,
                "cells": selected_cells,
            },
        )

    try:
        formula_workbook = load_workbook(
            io.BytesIO(content), read_only=True, data_only=False, keep_links=False
        )
        values_workbook = (
            load_workbook(io.BytesIO(content), read_only=True, data_only=True, keep_links=False)
            if source.formula_policy == "cached_value"
            else None
        )
    except Exception as exc:
        raise _fail(
            "XLSX_OPENPYXL_INVALID",
            "Workbook could not be opened by the declared openpyxl engine.",
            location="source.path",
            hint="Re-export the workbook as a valid, unencrypted .xlsx file.",
        ) from exc

    findings: list[Diagnostic] = []
    try:
        if source.sheet not in formula_workbook.sheetnames:
            raise _fail(
                "XLSX_SHEET_MISSING",
                f"Named worksheet {source.sheet!r} does not exist.",
                location="source.sheet",
                hint="Use the exact worksheet name shown in the workbook.",
            )
        formula_sheet = formula_workbook[source.sheet]
        values_sheet = values_workbook[source.sheet] if values_workbook is not None else None

        workbook_rows = formula_sheet.max_row
        workbook_columns = formula_sheet.max_column
        if workbook_rows > source.max_rows or workbook_columns > source.max_columns:
            raise _fail(
                "XLSX_WORKSHEET_DIMENSION_LIMIT",
                "Worksheet declared dimensions exceed the configured bounds.",
                location="source.range",
                hint="Remove stray formatting/cells or export a bounded worksheet.",
                details={"rows": workbook_rows, "columns": workbook_columns},
            )
        if workbook_rows * workbook_columns > source.max_cells:
            raise _fail(
                "XLSX_WORKSHEET_CELL_LIMIT",
                "Worksheet declared cell extent exceeds the configured bound.",
                location="source.range",
                hint="Remove stray formatting/cells or export a bounded worksheet.",
                details={"cells": workbook_rows * workbook_columns},
            )

        try:
            calculated_range = formula_sheet.calculate_dimension(force=False)
        except ValueError:
            calculated_range = None
        if (
            workbook_metadata.declared_range is not None
            and calculated_range is not None
            and workbook_metadata.declared_range != calculated_range
        ):
            findings.append(
                _warning(
                    "XLSX_DIMENSION_MISMATCH",
                    "Worksheet dimension declarations disagree between parser views.",
                    count=1,
                    details={
                        "xml": workbook_metadata.declared_range,
                        "openpyxl": calculated_range,
                    },
                    hint="Re-save the workbook to refresh its declared dimensions.",
                )
            )
        if max_row > workbook_rows or max_column > workbook_columns:
            findings.append(
                _warning(
                    "XLSX_RANGE_TRUNCATED",
                    "Selected range extends beyond the worksheet declared dimensions.",
                    count=1,
                    details={
                        "selected": source.range,
                        "declared": workbook_metadata.declared_range,
                    },
                    hint="Confirm that trailing blank selected cells are intentional.",
                )
            )

        if workbook_metadata.sheet_state != "visible":
            findings.append(
                _warning(
                    "XLSX_SHEET_HIDDEN",
                    "The selected worksheet is hidden.",
                    count=1,
                    details={"sheet": source.sheet, "state": workbook_metadata.sheet_state},
                    hint="Confirm that this hidden worksheet is the intended scientific source.",
                )
            )
        hidden_rows = tuple(
            row for row in workbook_metadata.hidden_rows if min_row <= row <= max_row
        )
        if hidden_rows:
            findings.append(
                _warning(
                    "XLSX_ROWS_HIDDEN",
                    "The selected range contains hidden rows.",
                    count=len(hidden_rows),
                    details={"rows": list(hidden_rows)},
                    hint="Unhide or explicitly confirm these source rows.",
                )
            )
        hidden_columns = tuple(
            (start, end)
            for start, end in workbook_metadata.hidden_columns
            if not (end < min_column or start > max_column)
        )
        if hidden_columns:
            findings.append(
                _warning(
                    "XLSX_COLUMNS_HIDDEN",
                    "The selected range contains hidden columns.",
                    count=len(hidden_columns),
                    details={"columns": [list(item) for item in hidden_columns]},
                    hint="Unhide or explicitly confirm these source columns.",
                )
            )

        merged = tuple(
            item
            for item in workbook_metadata.merged_ranges
            if _intersects(range_boundaries(item), selected_bounds)
        )
        if merged and source.merged_cell_policy == "error":
            raise _fail(
                "XLSX_MERGED_CELL_DISALLOWED",
                "Merged cells intersect the selected range.",
                location="source.merged_cell_policy",
                hint="Unmerge source cells or choose merged_cell_policy: blank.",
                count=len(merged),
                details={"ranges": list(merged)},
            )

        formula_rows = list(
            formula_sheet.iter_rows(
                min_row=min_row,
                max_row=max_row,
                min_col=min_column,
                max_col=max_column,
            )
        )
        cached_rows = (
            list(
                values_sheet.iter_rows(
                    min_row=min_row,
                    max_row=max_row,
                    min_col=min_column,
                    max_col=max_column,
                )
            )
            if values_sheet is not None
            else None
        )
        formulas: list[str] = []
        missing_caches: list[str] = []
        values: list[list[Any]] = []
        merged_bounds = tuple(range_boundaries(item) for item in merged)
        for row_index, formula_row in enumerate(formula_rows):
            output_row: list[Any] = []
            for column_index, cell in enumerate(formula_row):
                column = min_column + column_index
                row = min_row + row_index
                coordinate = f"{get_column_letter(column)}{row}"
                is_formula = cell.data_type == "f" or (
                    isinstance(cell.value, str) and cell.value.startswith("=")
                )
                value = cell.value
                if is_formula:
                    formulas.append(coordinate)
                    if source.formula_policy == "cached_value":
                        assert cached_rows is not None
                        value = cached_rows[row_index][column_index].value
                        if value is None:
                            missing_caches.append(coordinate)
                if source.merged_cell_policy == "blank":
                    for merge_min_col, merge_min_row, merge_max_col, merge_max_row in merged_bounds:
                        if (
                            merge_min_col <= column <= merge_max_col
                            and merge_min_row <= row <= merge_max_row
                            and (column, row) != (merge_min_col, merge_min_row)
                        ):
                            value = None
                            break
                output_row.append(value)
            values.append(output_row)

        if formulas and source.formula_policy == "error":
            raise _fail(
                "XLSX_FORMULA_DISALLOWED",
                "Formula cells intersect the selected range.",
                location="source.formula_policy",
                hint="Replace formulas with values or use formula_policy: cached_value.",
                count=len(formulas),
                details={"coordinates": formulas},
            )
        if missing_caches:
            raise _fail(
                "XLSX_FORMULA_CACHE_MISSING",
                "Formula cells are missing cached values.",
                location="source.formula_policy",
                hint="Recalculate and save the workbook before using cached values.",
                count=len(missing_caches),
                details={"coordinates": missing_caches},
            )
        if formulas:
            findings.append(
                _warning(
                    "XLSX_FORMULAS_CACHED",
                    "Cached formula results were selected without evaluating formulas.",
                    count=len(formulas),
                    details={"coordinates": formulas},
                    hint="Treat cached values as workbook evidence and verify their freshness.",
                )
            )
        if merged:
            findings.append(
                _warning(
                    "XLSX_MERGED_CELLS_BLANKED",
                    "Non-anchor merged cells were retained as missing values.",
                    count=len(merged),
                    details={"ranges": list(merged)},
                    hint="No merged anchor value was propagated.",
                )
            )

        header_values = values[source.header_row]
        if any(value is None or str(value) == "" for value in header_values):
            raise _fail(
                "XLSX_HEADER_INVALID",
                "The selected header row contains blank cells.",
                location="source.header_row",
                hint="Choose a complete header row inside the selected range.",
            )
        headers = [str(value) for value in header_values]
        duplicates = sorted({name for name in headers if headers.count(name) > 1})
        if duplicates:
            raise _fail(
                "SOURCE_HEADER_DUPLICATE",
                f"Duplicate source header(s): {', '.join(duplicates)}.",
                location="source.header_row",
                hint="Rename duplicate worksheet headers before analysis.",
                count=len(duplicates),
                details={"headers": duplicates},
            )
        data_values = values[source.header_row + 1 :]
        frame = pd.DataFrame(data_values, columns=headers)
        first_data_row = min_row + source.header_row + 1
        locations = tuple(
            SourceLocation(
                logical_record=index + 1,
                physical_start_line=row,
                physical_end_line=row,
                physical_start_cell=f"{get_column_letter(min_column)}{row}",
                physical_end_cell=f"{get_column_letter(max_column)}{row}",
            )
            for index, row in enumerate(range(first_data_row, max_row + 1))
        )
    finally:
        formula_workbook.close()
        if values_workbook is not None:
            values_workbook.close()

    limits = {
        "max_compressed_bytes": source.max_compressed_bytes,
        "max_zip_members": source.max_zip_members,
        "max_uncompressed_bytes": source.max_uncompressed_bytes,
        "max_sheets": source.max_sheets,
        "max_rows": source.max_rows,
        "max_columns": source.max_columns,
        "max_cells": source.max_cells,
    }
    parser_facts = ParserFacts(
        format="xlsx",
        encoding=None,
        delimiter=None,
        header=source.header_row,
        decimal=".",
        thousands=None,
        na_values=(),
        keep_default_na=False,
        quoting=0,
        date_policy="none",
        date_columns=(),
        engine="openpyxl",
        sheet=source.sheet,
        cell_range=source.range,
        header_row=source.header_row,
        formula_policy=source.formula_policy,
        merged_cell_policy=source.merged_cell_policy,
        openpyxl_version=metadata.version("openpyxl"),
        defusedxml_version=metadata.version("defusedxml"),
        workbook_rows=workbook_rows,
        workbook_columns=workbook_columns,
        selected_rows=selected_rows,
        selected_columns=selected_columns,
        selected_cells=selected_cells,
        limits=limits,
        findings=tuple(findings),
    )
    source_facts = SourceFacts(
        logical_name=source.path,
        format="xlsx",
        sha256=hash_bytes(content),
        byte_size=len(content),
    )
    return LoadedDataset(frame, source_facts, parser_facts, locations)
