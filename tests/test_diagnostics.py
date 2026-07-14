from __future__ import annotations

import pytest
from pydantic import ValidationError

from labrecipe.diagnostics import (
    Diagnostic,
    DiagnosticSeverity,
    promote_warnings,
    render_diagnostics,
)
from labrecipe.errors import DataValidationError


def warning() -> Diagnostic:
    return Diagnostic(
        code="AXIS_DUPLICATE",
        severity=DiagnosticSeverity.WARNING,
        stage="inspect",
        message="Duplicate axis coordinates were found",
        location="columns.time",
        count=2,
        details={"column": "time", "rows": [4, 7]},
        hint="Declare an explicit duplicate-handling transform.",
    )


def test_diagnostic_is_immutable_and_json_safe() -> None:
    diagnostic = warning()

    with pytest.raises(ValidationError, match="frozen"):
        diagnostic.count = 3  # type: ignore[misc]
    with pytest.raises(TypeError):
        diagnostic.details["column"] = "other"  # type: ignore[index]

    assert diagnostic.as_record() == {
        "code": "AXIS_DUPLICATE",
        "severity": "warning",
        "stage": "inspect",
        "message": "Duplicate axis coordinates were found",
        "location": "columns.time",
        "count": 2,
        "details": {"column": "time", "rows": [4, 7]},
        "hint": "Declare an explicit duplicate-handling transform.",
    }


def test_diagnostic_rejects_non_json_details() -> None:
    with pytest.raises(ValidationError, match="non-JSON"):
        Diagnostic(
            code="BAD_DETAILS",
            severity=DiagnosticSeverity.ERROR,
            stage="recipe",
            message="Bad details",
            details={"bad": object()},
        )


def test_warning_promotion_is_code_based_and_non_mutating() -> None:
    original = warning()
    promoted = promote_warnings([original], ["AXIS_DUPLICATE"])

    assert original.severity is DiagnosticSeverity.WARNING
    assert promoted[0].severity is DiagnosticSeverity.ERROR
    assert promoted[0].code == original.code


def test_exception_preserves_diagnostic_tuple_and_rendering() -> None:
    diagnostic = warning()
    error = DataValidationError(diagnostics=[diagnostic])

    assert error.diagnostics == (diagnostic,)
    assert str(error) == diagnostic.message
    assert render_diagnostics(error.diagnostics) == (
        "[WARNING AXIS_DUPLICATE] Duplicate axis coordinates were found "
        "at columns.time (count=2). Hint: Declare an explicit duplicate-handling transform."
    )
