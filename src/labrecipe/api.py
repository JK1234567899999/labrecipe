"""Stable Python facade over the single mode-aware application engine."""

from __future__ import annotations

from pathlib import Path
from typing import cast

from . import engine as _engine
from .engine import EngineRequest, ExecutionMode, InspectionResult, RecipeInput
from .plan import ExecutionPlan
from .provenance import RunResult
from .randomness import RunRandomness
from .recipe.canonical import RecipeDocument
from .registry import OperationRegistry
from .science import ScientificRunResult
from .transforms.models import TransformRunResult
from .transforms.runner import run_transforms


def load_recipe(
    submitted: RecipeInput,
    *,
    recipe_directory: str | Path = ".",
) -> RecipeDocument:
    return cast(
        RecipeDocument,
        _engine.execute(
            EngineRequest(ExecutionMode.VALIDATE, submitted, recipe_directory)
        ),
    )


def validate_recipe(
    submitted: RecipeInput,
    *,
    recipe_directory: str | Path = ".",
    registry: OperationRegistry | None = None,
) -> RecipeDocument:
    return cast(
        RecipeDocument,
        _engine.execute(
            EngineRequest(
                ExecutionMode.VALIDATE,
                submitted,
                recipe_directory,
                registry=registry,
            )
        ),
    )


def plan_recipe(
    submitted: RecipeInput,
    *,
    recipe_directory: str | Path = ".",
    registry: OperationRegistry | None = None,
) -> ExecutionPlan:
    return cast(
        ExecutionPlan,
        _engine.execute(
            EngineRequest(
                ExecutionMode.PLAN,
                submitted,
                recipe_directory,
                registry=registry,
            )
        ),
    )


explain_recipe = plan_recipe


def inspect_source(
    submitted: RecipeInput,
    *,
    recipe_directory: str | Path = ".",
    registry: OperationRegistry | None = None,
) -> InspectionResult:
    return cast(
        InspectionResult,
        _engine.execute(
            EngineRequest(
                ExecutionMode.INSPECT,
                submitted,
                recipe_directory,
                registry=registry,
            )
        ),
    )


def transform_source(
    recipe_or_loaded: RecipeInput,
    *,
    recipe_directory: str | Path = ".",
    registry: OperationRegistry | None = None,
) -> TransformRunResult:
    inspected = inspect_source(
        recipe_or_loaded,
        recipe_directory=recipe_directory,
        registry=registry,
    )
    return run_transforms(
        inspected._dataset,
        inspected._document,
        inspected.plan,
        inspected._registry,
        RunRandomness(inspected._document.resolved.random_seed),
    )


def analyze_source(
    recipe_or_path: RecipeInput,
    *,
    recipe_directory: str | Path = ".",
    registry: OperationRegistry | None = None,
) -> ScientificRunResult:
    return cast(
        ScientificRunResult,
        _engine.execute(
            EngineRequest(
                ExecutionMode.ANALYZE,
                recipe_or_path,
                recipe_directory,
                registry=registry,
            )
        ),
    )


def run_recipe(
    recipe_or_path: RecipeInput,
    output_dir: str | Path | None = None,
    *,
    recipe_directory: str | Path = ".",
    registry: OperationRegistry | None = None,
) -> RunResult:
    return cast(
        RunResult,
        _engine.execute(
            EngineRequest(
                ExecutionMode.RUN,
                recipe_or_path,
                recipe_directory,
                output_dir,
                registry,
            )
        ),
    )
