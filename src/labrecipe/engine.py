"""One explicit mode-aware application engine for every public surface."""

from __future__ import annotations

import os
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

import pandas as pd

from .artifacts import publish_bundle, validate_publish_target
from .bundle import assemble_bundle
from .data.inspect import InspectionReport, inspect_dataset
from .data.models import ColumnMetadata, LoadedDataset, ParserFacts, SourceFacts
from .data.sources import load_source
from .data.validate import validate_columns
from .diagnostics import Diagnostic
from .plan import ExecutionPlan
from .plan import plan_recipe as compile_recipe
from .provenance import RunResult
from .recipe.canonical import RecipeDocument
from .recipe.loader import load_recipe as load_recipe_path
from .recipe.loader import load_recipe_bytes
from .registry import OperationRegistry, default_registry
from .science import ScientificRunResult, execute_science

type RecipeInput = RecipeDocument | bytes | str | Path


class ExecutionMode(StrEnum):
    VALIDATE = "validate"
    INSPECT = "inspect"
    PLAN = "plan"
    ANALYZE = "analyze"
    RUN = "run"


@dataclass(frozen=True, slots=True)
class EngineRequest:
    mode: ExecutionMode
    recipe: RecipeInput
    recipe_directory: str | Path = "."
    output_dir: str | Path | None = None
    registry: OperationRegistry | None = None


@dataclass(frozen=True, slots=True)
class InspectionResult:
    """Immutable source and quality evidence from the shared inspect mode."""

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
    _document: RecipeDocument
    _registry: OperationRegistry

    @property
    def frame(self) -> pd.DataFrame:
        return self._dataset.frame


type EngineResult = (
    RecipeDocument | ExecutionPlan | InspectionResult | ScientificRunResult | RunResult
)


def _load_recipe(value: RecipeInput, recipe_directory: str | Path) -> RecipeDocument:
    if isinstance(value, RecipeDocument):
        return value
    if isinstance(value, bytes):
        return load_recipe_bytes(value, recipe_directory=recipe_directory)
    return load_recipe_path(value)


def _document_directory(document: RecipeDocument) -> Path:
    directory = document.source_path
    for _ in document.resolved.source.path.split("/"):
        directory = directory.parent
    return directory


def _absolute_target(path: str | Path) -> Path:
    return Path(os.path.abspath(path))


def _inspect(
    document: RecipeDocument,
    plan: ExecutionPlan,
    registry: OperationRegistry,
) -> InspectionResult:
    loaded = load_source(document.resolved.source, document.source_path)
    validated = validate_columns(loaded, document.resolved.columns)
    inspection = inspect_dataset(validated, document.resolved.validation)
    return InspectionResult(
        submitted_recipe_hash=document.submitted_hash,
        resolved_recipe_hash=plan.resolved_hash,
        canonical_recipe=plan.canonical_json,
        plan=plan,
        source_facts=validated.source_facts,
        parser_facts=validated.parser_facts,
        column_metadata=validated.column_metadata,
        inspection=inspection,
        diagnostics=inspection.diagnostics,
        _dataset=validated,
        _document=document,
        _registry=registry,
    )


def execute(request: EngineRequest) -> EngineResult:
    """Execute exactly one mode through a shared loader, registry, and plan."""

    document = _load_recipe(request.recipe, request.recipe_directory)
    registry = request.registry if request.registry is not None else default_registry()
    plan = compile_recipe(document, registry=registry)
    if request.mode is ExecutionMode.VALIDATE:
        return document
    if request.mode is ExecutionMode.PLAN:
        return plan

    target: Path | None = None
    if request.mode is ExecutionMode.RUN:
        selected_target = (
            _absolute_target(request.output_dir)
            if request.output_dir is not None
            else _document_directory(document) / plan.outputs.directory
        )
        target = validate_publish_target(
            selected_target,
            source_path=document.source_path,
        )

    inspected = _inspect(document, plan, registry)
    if request.mode is ExecutionMode.INSPECT:
        return inspected

    scientific = execute_science(document, inspected, registry)
    if request.mode is ExecutionMode.ANALYZE:
        return scientific

    if request.mode is not ExecutionMode.RUN:
        raise ValueError(f"unsupported execution mode: {request.mode}")
    assert target is not None
    return publish_bundle(
        assemble_bundle(scientific),
        scientific,
        target,
        source_path=document.source_path,
    )
