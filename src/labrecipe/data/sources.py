"""Single-read, byte-faithful CSV and TSV ingestion."""

from __future__ import annotations

import csv
import io
from pathlib import Path
from typing import Any

import pandas as pd

from ..diagnostics import Diagnostic, DiagnosticSeverity
from ..errors import SourceFormatError, SourceNotFoundError
from ..hashing import hash_bytes
from ..recipe.models import ParserConfig, SourceConfig
from .models import LoadedDataset, ParserFacts, SourceFacts

_DTYPES: dict[str, str] = {
    "string": "string",
    "float": "Float64",
    "int": "Int64",
    "boolean": "boolean",
}


def _finding(code: str, message: str, *, location: str, hint: str) -> Diagnostic:
    return Diagnostic(
        code=code,
        severity=DiagnosticSeverity.ERROR,
        stage="source",
        message=message,
        location=location,
        count=1,
        details={},
        hint=hint,
    )


def _delimiter(source: SourceConfig) -> str:
    return source.parser.delimiter or ("," if source.format == "csv" else "\t")


def _check_duplicate_headers(content: bytes, parser: ParserConfig, delimiter: str) -> None:
    try:
        text = content.decode(parser.encoding)
        rows = csv.reader(io.StringIO(text), delimiter=delimiter, quoting=parser.quoting)
        header = next(row for index, row in enumerate(rows) if index == parser.header)
    except (UnicodeError, csv.Error, StopIteration) as exc:
        raise SourceFormatError(
            diagnostics=[
                _finding(
                    "SOURCE_HEADER_INVALID",
                    "The declared header row could not be decoded or parsed.",
                    location="source.parser.header",
                    hint="Check encoding, delimiter, quoting, and header index.",
                )
            ]
        ) from exc
    duplicates = sorted({name for name in header if header.count(name) > 1})
    if duplicates:
        diagnostic = Diagnostic(
            code="SOURCE_HEADER_DUPLICATE",
            severity=DiagnosticSeverity.ERROR,
            stage="source",
            message=f"Duplicate source header(s): {', '.join(duplicates)}.",
            location="source.header",
            count=len(duplicates),
            details={"headers": duplicates},
            hint="Rename duplicate columns in the source export before analysis.",
        )
        raise SourceFormatError(diagnostics=[diagnostic])


def _parser_facts(source: SourceConfig, delimiter: str) -> ParserFacts:
    parser = source.parser
    return ParserFacts(
        format=source.format,
        encoding=parser.encoding,
        delimiter=delimiter,
        header=parser.header,
        decimal=parser.decimal,
        thousands=parser.thousands,
        na_values=parser.na_values,
        keep_default_na=parser.keep_default_na,
        quoting=parser.quoting,
        date_policy=parser.date_policy,
        date_columns=parser.date_columns,
        engine=parser.engine,
        dtypes=dict(parser.dtypes),
    )


def _read_options(parser: ParserConfig, delimiter: str) -> dict[str, Any]:
    options: dict[str, Any] = {
        "sep": delimiter,
        "encoding": parser.encoding,
        "header": parser.header,
        "decimal": parser.decimal,
        "thousands": parser.thousands,
        "na_values": list(parser.na_values),
        "keep_default_na": parser.keep_default_na,
        "quoting": parser.quoting,
        "engine": parser.engine,
        "dtype": {name: _DTYPES[dtype] for name, dtype in parser.dtypes.items()},
    }
    if parser.date_policy == "iso8601" and parser.date_columns:
        options["parse_dates"] = list(parser.date_columns)
        options["date_format"] = "ISO8601"
    return options


def load_source(
    source: SourceConfig,
    path: str | Path,
    *,
    output_path: str | Path | None = None,
) -> LoadedDataset:
    """Read exact bytes once, fingerprint them, then parse that same in-memory value."""

    source_path = Path(path)
    resolved = source_path.resolve(strict=False)
    if output_path is not None and resolved == Path(output_path).resolve(strict=False):
        raise SourceFormatError(
            diagnostics=[
                _finding(
                    "SOURCE_OUTPUT_ALIAS",
                    "Input and output paths must be different.",
                    location="outputs.directory",
                    hint="Choose an output directory that does not alias the source file.",
                )
            ]
        )
    if not source_path.exists():
        raise SourceNotFoundError(
            diagnostics=[
                _finding(
                    "SOURCE_NOT_FOUND",
                    f"Source file {source_path.name!r} does not exist.",
                    location="source.path",
                    hint="Check the path relative to the recipe file.",
                )
            ]
        )
    if not source_path.is_file():
        raise SourceFormatError(
            diagnostics=[
                _finding(
                    "SOURCE_NOT_FILE",
                    "The declared source is not a regular file.",
                    location="source.path",
                    hint="Reference one local CSV or TSV file.",
                )
            ]
        )
    expected_suffix = f".{source.format}"
    if source_path.suffix.lower() != expected_suffix:
        raise SourceFormatError(
            diagnostics=[
                _finding(
                    "SOURCE_FORMAT_MISMATCH",
                    f"Declared {source.format} source does not use the {expected_suffix} suffix.",
                    location="source.format",
                    hint="Correct the format declaration or source filename.",
                )
            ]
        )

    try:
        with source_path.open("rb") as stream:
            content = stream.read()
    except OSError as exc:
        raise SourceNotFoundError(
            diagnostics=[
                _finding(
                    "SOURCE_READ_FAILED",
                    f"Source file {source_path.name!r} could not be read.",
                    location="source.path",
                    hint="Check filesystem permissions and retry.",
                )
            ]
        ) from exc

    delimiter = _delimiter(source)
    if len(delimiter) != 1:
        raise SourceFormatError(
            diagnostics=[
                _finding(
                    "SOURCE_DELIMITER_INVALID",
                    "Delimited sources require exactly one delimiter character.",
                    location="source.parser.delimiter",
                    hint="Use one character such as comma, tab, or semicolon.",
                )
            ]
        )
    _check_duplicate_headers(content, source.parser, delimiter)
    try:
        frame = pd.read_csv(io.BytesIO(content), **_read_options(source.parser, delimiter))
    except (UnicodeError, ValueError, TypeError, pd.errors.ParserError) as exc:
        raise SourceFormatError(
            diagnostics=[
                _finding(
                    "SOURCE_PARSE_FAILED",
                    f"Source could not be parsed with the declared options: {exc}.",
                    location="source.parser",
                    hint=(
                        "Check delimiter, encoding, header, dtype, NA, decimal, "
                        "and quoting settings."
                    ),
                )
            ]
        ) from exc

    source_facts = SourceFacts(
        logical_name=source.path,
        format=source.format,
        sha256=hash_bytes(content),
        byte_size=len(content),
    )
    first_data_line = source.parser.header + 2
    source_rows = tuple(range(first_data_line, first_data_line + len(frame)))
    return LoadedDataset(
        frame,
        source_facts,
        _parser_facts(source, delimiter),
        source_rows,
    )
