"""Public package interface for LabRecipe."""

from .diagnostics import Diagnostic, DiagnosticSeverity, promote_warnings, render_diagnostics
from .errors import (
    DataValidationError,
    LabRecipeError,
    RecipeSyntaxError,
    RecipeValidationError,
    SourceFormatError,
    SourceNotFoundError,
    UnknownOperationError,
)
from .hashing import canonical_json, hash_bytes, hash_canonical_json, hash_file

__all__ = [
    "DataValidationError",
    "Diagnostic",
    "DiagnosticSeverity",
    "LabRecipeError",
    "RecipeSyntaxError",
    "RecipeValidationError",
    "SourceFormatError",
    "SourceNotFoundError",
    "UnknownOperationError",
    "canonical_json",
    "hash_bytes",
    "hash_canonical_json",
    "hash_file",
    "promote_warnings",
    "render_diagnostics",
]

__version__ = "0.1.0"

