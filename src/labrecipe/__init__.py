"""Public package interface for LabRecipe."""

from .api import InspectionResult, inspect_source, load_recipe, plan_recipe, validate_recipe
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
from .plan import ExecutionPlan, PlannedOperation
from .recipe import (
    Recipe,
    RecipeDocument,
    load_recipe_bytes,
    recipe_json_schema,
)
from .registry import (
    OperationCategory,
    OperationRegistry,
    RegistryEntry,
    default_registry,
)

__all__ = [
    "DataValidationError",
    "Diagnostic",
    "DiagnosticSeverity",
    "ExecutionPlan",
    "InspectionResult",
    "LabRecipeError",
    "OperationCategory",
    "OperationRegistry",
    "PlannedOperation",
    "Recipe",
    "RecipeDocument",
    "RecipeSyntaxError",
    "RecipeValidationError",
    "RegistryEntry",
    "SourceFormatError",
    "SourceNotFoundError",
    "UnknownOperationError",
    "canonical_json",
    "default_registry",
    "hash_bytes",
    "hash_canonical_json",
    "hash_file",
    "inspect_source",
    "load_recipe",
    "load_recipe_bytes",
    "plan_recipe",
    "promote_warnings",
    "recipe_json_schema",
    "render_diagnostics",
    "validate_recipe",
]

__version__ = "0.1.0"
