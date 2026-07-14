"""Stable Python facade for recipe planning, inspection, and in-memory transforms."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

import pandas as pd

from .data.inspect import InspectionReport, inspect_dataset
from .data.models import ColumnMetadata, LoadedDataset, ParserFacts, SourceFacts
from .data.sources import load_source
from .data.validate import validate_columns
from .diagnostics import Diagnostic
from .plan import ExecutionPlan
from .plan import plan_recipe as _compile_recipe
from .recipe.canonical import RecipeDocument
from .recipe.loader import (
    load_recipe as _load_recipe_path,
)
from .recipe.loader import (
    load_recipe_bytes,
)
from .registry import OperationRegistry, default_registry
from .transforms.models import TransformRunResult
from .transforms.runner import run_transforms

type RecipeInput = RecipeDocument | bytes | str | Path

if TYPE_CHECKING:
    from .science import ScientificRunResult


@dataclass(frozen=True, slots=True)
class InspectionResult:
    """Immutable recipe, source, metadata, and quality evidence from a dry inspection."""

    submitted_recipe_hash: str
    resolved_recipe_hash: str
    canonical_recipe: str
    plan: ExecutionPlan
    source_facts: SourceFacts
    parser_facts: ParserFacts
    column_metadata: tuple[ColumnMetadata, ...]
    inspection: InspectionReport
    diagnostics: tuple[Diagnostic, ...]
    _dataset: LoadedDataset

    @property
    def frame(self) -> pd.DataFrame:
        """Return a defensive copy of the inspected raw stage."""

        return self._dataset.frame


def load_recipe(
    submitted: RecipeInput,
    *,
    recipe_directory: str | Path = ".",
) -> RecipeDocument:
    """Load a path or UTF-8 bytes, or pass through an existing validated document."""

    if isinstance(submitted, RecipeDocument):
        return submitted
    if isinstance(submitted, bytes):
        return load_recipe_bytes(submitted, recipe_directory=recipe_directory)
    return _load_recipe_path(submitted)


def validate_recipe(
    submitted: RecipeInput,
    *,
    recipe_directory: str | Path = ".",
) -> RecipeDocument:
    """Validate a recipe without opening its scientific source."""

    return load_recipe(submitted, recipe_directory=recipe_directory)


def plan_recipe(
    submitted: RecipeInput,
    *,
    recipe_directory: str | Path = ".",
    registry: OperationRegistry | None = None,
) -> ExecutionPlan:
    """Validate all references and providers without opening source data."""

    document = load_recipe(submitted, recipe_directory=recipe_directory)
    selected_registry = registry if registry is not None else default_registry()
    return _compile_recipe(document, registry=selected_registry)


def _document_directory(document: RecipeDocument) -> Path:
    directory = document.source_path
    for _ in document.resolved.source.path.split("/"):
        directory = directory.parent
    return directory


def inspect_source(
    submitted: RecipeInput,
    *,
    recipe_directory: str | Path = ".",
    registry: OperationRegistry | None = None,
) -> InspectionResult:
    """Plan first, then fingerprint, parse, validate, and non-destructively inspect one source."""

    document = load_recipe(submitted, recipe_directory=recipe_directory)
    selected_registry = registry if registry is not None else default_registry()
    compiled = _compile_recipe(document, registry=selected_registry)
    output_path = _document_directory(document) / document.resolved.outputs.directory
    loaded = load_source(document.resolved.source, document.source_path, output_path=output_path)
    validated = validate_columns(loaded, document.resolved.columns)
    inspection = inspect_dataset(validated, document.resolved.validation)
    return InspectionResult(
        submitted_recipe_hash=document.submitted_hash,
        resolved_recipe_hash=compiled.resolved_hash,
        canonical_recipe=compiled.canonical_json,
        plan=compiled,
        source_facts=validated.source_facts,
        parser_facts=validated.parser_facts,
        column_metadata=validated.column_metadata,
        inspection=inspection,
        diagnostics=inspection.diagnostics,
        _dataset=validated,
    )


def transform_source(
    recipe_or_loaded: RecipeInput,
    *,
    recipe_directory: str | Path = ".",
    registry: OperationRegistry | None = None,
) -> TransformRunResult:
    """Inspect one immutable source, then execute its ordered transforms in memory."""

    document = load_recipe(recipe_or_loaded, recipe_directory=recipe_directory)
    selected_registry = registry if registry is not None else default_registry()
    inspected = inspect_source(document, registry=selected_registry)
    return run_transforms(
        inspected._dataset,
        document,
        inspected.plan,
        selected_registry,
    )


def analyze_source(
    recipe_or_path: RecipeInput,
    *,
    recipe_directory: str | Path = ".",
    registry: OperationRegistry | None = None,
) -> ScientificRunResult:
    """Execute transforms, analyses, and figures in memory through one planned path."""

    from .science import execute_science

    document = load_recipe(recipe_or_path, recipe_directory=recipe_directory)
    selected_registry = registry if registry is not None else default_registry()
    inspected = inspect_source(document, registry=selected_registry)
    return execute_science(document, inspected, selected_registry)
