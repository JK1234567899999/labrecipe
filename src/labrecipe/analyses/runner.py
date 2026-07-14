"""Ordered, named-stage, copy-isolated in-memory analysis execution."""

from __future__ import annotations

from collections.abc import Mapping

from pydantic import ValidationError

from ..diagnostics import Diagnostic, DiagnosticSeverity, JsonValue
from ..errors import LabRecipeError
from ..plan import ExecutionPlan
from ..randomness import RunRandomness
from ..recipe.canonical import RecipeDocument
from ..recipe.models import Recipe
from ..registry import AnalysisDescriptor, OperationCategory, OperationRegistry
from ..transforms.models import FrameSnapshot, TransformRunResult
from .common import AnalysisInvocation, ordered_union
from .models import AnalysisResult, AnalysisRunResult


class AnalysisError(LabRecipeError):
    """Raised when an analysis cannot produce complete valid results."""

    default_message = "An analysis failed before complete results could be produced."

    def __init__(
        self,
        message: str | None = None,
        *,
        diagnostics: tuple[Diagnostic, ...] = (),
        analysis_id: str | None = None,
        completed_results: tuple[AnalysisResult, ...] = (),
    ) -> None:
        self.analysis_id = analysis_id
        self.completed_results = completed_results
        super().__init__(message, diagnostics=diagnostics)


def _failure(
    code: str,
    message: str,
    *,
    location: str,
    analysis_id: str,
    details: Mapping[str, JsonValue],
) -> Diagnostic:
    return Diagnostic(
        code=code,
        severity=DiagnosticSeverity.ERROR,
        stage="analysis",
        message=message,
        location=location,
        count=1,
        details={"analysis_id": analysis_id, **dict(details)},
        hint="Correct the named stage, columns, operation, or analysis parameters.",
    )


def _raise(
    diagnostic: Diagnostic,
    *,
    analysis_id: str,
    completed: list[AnalysisResult],
    cause: BaseException | None = None,
) -> None:
    error = AnalysisError(
        diagnostics=(diagnostic,),
        analysis_id=analysis_id,
        completed_results=tuple(completed),
    )
    if cause is None:
        raise error
    raise error from cause


def _resolved_recipe(value: Recipe | RecipeDocument) -> Recipe:
    return value.resolved if isinstance(value, RecipeDocument) else value


def _runtime_columns(
    descriptor: AnalysisDescriptor,
    parameters: object,
    declared: tuple[str, ...],
) -> tuple[str, ...]:
    resolved = descriptor.resolve_columns(parameters)
    return ordered_union(declared, resolved)


class AnalysisRunner:
    """Dispatch analyses in recipe order against explicitly named immutable stages."""

    def __init__(self, registry: OperationRegistry) -> None:
        self._registry = registry

    def run(
        self,
        resolved_recipe: Recipe | RecipeDocument,
        transform_result: TransformRunResult,
        randomness: RunRandomness | None = None,
        plan: ExecutionPlan | None = None,
    ) -> AnalysisRunResult:
        recipe = _resolved_recipe(resolved_recipe)
        randomness = randomness or RunRandomness(recipe.random_seed)
        planned = {} if plan is None else {item.id: item for item in plan.operations}
        completed: list[AnalysisResult] = []
        diagnostics: list[Diagnostic] = []
        for index, spec in enumerate(recipe.analyses):
            base = f"analyses.{index}"
            if spec.stage not in transform_result.stages:
                diagnostic = _failure(
                    "ANALYSIS_STAGE_UNKNOWN",
                    f"Analysis {spec.id!r} references unavailable stage {spec.stage!r}.",
                    location=f"{base}.stage",
                    analysis_id=spec.id,
                    details={"stage": spec.stage, "available": list(transform_result.stages.names)},
                )
                _raise(diagnostic, analysis_id=spec.id, completed=completed)
            snapshot = transform_result.stages[spec.stage]
            entry = self._registry.get(OperationCategory.ANALYSIS, spec.operation)
            if not isinstance(entry, AnalysisDescriptor):
                diagnostic = _failure(
                    "ANALYSIS_DESCRIPTOR_REQUIRED",
                    f"Analysis operation {spec.operation!r} is not executable.",
                    location=f"{base}.operation",
                    analysis_id=spec.id,
                    details={"operation": spec.operation},
                )
                _raise(diagnostic, analysis_id=spec.id, completed=completed)
            operation = planned.get(spec.id)
            if entry.stochastic and operation is None:
                diagnostic = _failure(
                    "ANALYSIS_RNG_PLAN_MISSING",
                    "Stochastic analysis requires its immutable planned RNG facts.",
                    location=base,
                    analysis_id=spec.id,
                    details={"operation": spec.operation},
                )
                _raise(diagnostic, analysis_id=spec.id, completed=completed)
            try:
                parameters = entry.validate_parameters(spec.parameters)
            except ValidationError as exc:
                diagnostic = _failure(
                    "ANALYSIS_PARAMETERS_INVALID",
                    f"Analysis parameters for {spec.id!r} are invalid.",
                    location=f"{base}.parameters",
                    analysis_id=spec.id,
                    details={"errors": exc.errors(include_url=False)},
                )
                _raise(
                    diagnostic,
                    analysis_id=spec.id,
                    completed=completed,
                    cause=exc,
                )
            columns = _runtime_columns(entry, parameters, spec.columns)
            available = tuple(item.name for item in snapshot.column_metadata)
            missing = tuple(column for column in columns if column not in available)
            if missing:
                diagnostic = _failure(
                    "ANALYSIS_COLUMN_UNKNOWN",
                    f"Analysis {spec.id!r} references unavailable columns.",
                    location=f"{base}.columns",
                    analysis_id=spec.id,
                    details={"missing": list(missing), "available": list(available)},
                )
                _raise(diagnostic, analysis_id=spec.id, completed=completed)
            isolated = FrameSnapshot(
                snapshot.stage,
                snapshot.lineage_id,
                snapshot.to_frame(),
                snapshot.source_row_ids,
                snapshot.column_metadata,
                snapshot.masks,
            )
            invocation = AnalysisInvocation(
                spec=spec,
                source_stage=isolated.stage,
                source_lineage_id=isolated.lineage_id,
                location=base,
                transform_records=transform_result.records,
                gap_factor=recipe.validation.gap_factor,
            )
            try:
                context = randomness.context_for(operation) if operation is not None else None
                if context is None:
                    produced = tuple(entry.callable(isolated, invocation, parameters))
                else:
                    produced = tuple(entry.invoke(isolated, invocation, parameters, context))
            except AnalysisError:
                raise
            except Exception as exc:
                diagnostic = _failure(
                    "ANALYSIS_EXECUTION_FAILED",
                    f"Analysis {spec.id!r} failed: {exc}.",
                    location=base,
                    analysis_id=spec.id,
                    details={"operation": spec.operation},
                )
                _raise(
                    diagnostic,
                    analysis_id=spec.id,
                    completed=completed,
                    cause=exc,
                )
            for result in produced:
                if not isinstance(result, AnalysisResult):
                    diagnostic = _failure(
                        "ANALYSIS_RESULT_INVALID",
                        f"Analysis {spec.id!r} returned an invalid result.",
                        location=base,
                        analysis_id=spec.id,
                        details={"type": type(result).__name__},
                    )
                    _raise(diagnostic, analysis_id=spec.id, completed=completed)
                if result.analysis_id != spec.id or result.source_stage != spec.stage:
                    diagnostic = _failure(
                        "ANALYSIS_RESULT_SOURCE_MISMATCH",
                        f"Analysis {spec.id!r} returned mismatched source evidence.",
                        location=base,
                        analysis_id=spec.id,
                        details={
                            "result_analysis_id": result.analysis_id,
                            "result_stage": result.source_stage,
                        },
                    )
                    _raise(diagnostic, analysis_id=spec.id, completed=completed)
                completed.append(result)
                diagnostics.extend(result.diagnostics)
        return AnalysisRunResult(tuple(completed), tuple(diagnostics))


def run_analyses(
    resolved_recipe: Recipe | RecipeDocument,
    transform_result: TransformRunResult,
    registry: OperationRegistry,
    randomness: RunRandomness | None = None,
    plan: ExecutionPlan | None = None,
) -> AnalysisRunResult:
    """Functional wrapper for the shared analysis runner."""

    return AnalysisRunner(registry).run(
        resolved_recipe,
        transform_result,
        randomness,
        plan,
    )
