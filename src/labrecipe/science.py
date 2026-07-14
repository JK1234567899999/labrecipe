"""One in-memory transform-analysis-render orchestration path."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from .analyses.models import AnalysisRunResult
from .analyses.runner import run_analyses
from .data.inspect import InspectionReport
from .data.models import ColumnMetadata, ParserFacts, SourceFacts
from .diagnostics import Diagnostic
from .plan import ExecutionPlan
from .randomness import RunRandomness
from .recipe.canonical import RecipeDocument
from .registry import OperationRegistry
from .transforms.models import TransformRunResult
from .transforms.runner import run_transforms
from .visualization.models import FigureRunResult
from .visualization.renderer import render_figures

if TYPE_CHECKING:
    from .engine import InspectionResult


@dataclass(frozen=True, slots=True)
class ScientificRunResult:
    """Complete Phase 3 evidence retained in memory without artifact publication."""

    submitted_recipe_bytes: bytes
    submitted_recipe_hash: str
    resolved_recipe_hash: str
    canonical_recipe: str
    plan: ExecutionPlan
    source_facts: SourceFacts
    parser_facts: ParserFacts
    column_metadata: tuple[ColumnMetadata, ...]
    inspection: InspectionReport
    transforms: TransformRunResult
    analyses: AnalysisRunResult
    figures: FigureRunResult
    diagnostics: tuple[Diagnostic, ...]


def execute_science(
    document: RecipeDocument,
    inspected: InspectionResult,
    registry: OperationRegistry,
) -> ScientificRunResult:
    """Execute the planned and inspected source through all Phase 3 layers."""

    randomness = RunRandomness(document.resolved.random_seed)
    transforms = run_transforms(
        inspected._dataset,
        document,
        inspected.plan,
        registry,
        randomness,
    )
    analyses = run_analyses(document, transforms, registry, randomness, inspected.plan)
    figures = render_figures(document, transforms, analyses, registry)
    diagnostics = (
        *inspected.diagnostics,
        *transforms.diagnostics,
        *analyses.diagnostics,
        *figures.diagnostics,
    )
    return ScientificRunResult(
        submitted_recipe_bytes=document.submitted_bytes,
        submitted_recipe_hash=document.submitted_hash,
        resolved_recipe_hash=inspected.plan.resolved_hash,
        canonical_recipe=inspected.plan.canonical_json,
        plan=inspected.plan,
        source_facts=inspected.source_facts,
        parser_facts=inspected.parser_facts,
        column_metadata=inspected.column_metadata,
        inspection=inspected.inspection,
        transforms=transforms,
        analyses=analyses,
        figures=figures,
        diagnostics=diagnostics,
    )
