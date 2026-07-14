"""Thin non-interactive Click adapter over the public Python facade."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any, Literal

import click

from .analyses.runner import AnalysisError
from .api import (
    explain_recipe,
    inspect_source,
    plan_recipe,
    run_recipe,
    validate_recipe,
)
from .diagnostics import Diagnostic
from .engine import InspectionResult
from .errors import (
    ArtifactError,
    DataValidationError,
    LabRecipeError,
    RecipeError,
    RegistryError,
    RenderError,
    SerializationError,
    SourceError,
    TransformError,
)
from .plan import ExecutionPlan
from .provenance import RunResult
from .recipe.canonical import RecipeDocument
from .serialization import canonical_json_bytes

OutputFormat = Literal["text", "json"]


def _diagnostic_records(diagnostics: tuple[Diagnostic, ...]) -> list[dict[str, Any]]:
    return [item.as_record() for item in diagnostics]


def _operation_record(plan: ExecutionPlan) -> list[dict[str, Any]]:
    return [
        {
            "id": item.id,
            "category": item.category.value,
            "name": item.name,
            "provider": item.provider,
            "provider_version": item.provider_version,
            "provider_api": item.provider_api,
            "optional_extra": item.optional_extra,
            "source_stage": item.source_stage,
            "output_stage": item.output_stage,
            "parameters": dict(item.parameters),
            "randomness": (
                None if item.randomness is None else item.randomness.as_record()
            ),
        }
        for item in plan.operations
    ]


def _validate_record(document: RecipeDocument) -> dict[str, Any]:
    return {
        "mode": "validate",
        "submitted_hash": document.submitted_hash,
        "resolved_hash": document.resolved_hash,
        "resolved_recipe": document.resolved.model_dump(mode="json", warnings="error"),
        "diagnostics": [],
    }


def _plan_record(plan: ExecutionPlan) -> dict[str, Any]:
    return {
        "mode": "plan",
        "resolved_hash": plan.resolved_hash,
        "resolved": json.loads(plan.canonical_json),
        "stages": list(plan.stages),
        "operations": _operation_record(plan),
        "outputs": plan.outputs.as_record(),
        "diagnostics": [],
    }


def _inspection_record(result: InspectionResult) -> dict[str, Any]:
    return {
        "mode": "inspect",
        "submitted_hash": result.submitted_recipe_hash,
        "resolved_hash": result.resolved_recipe_hash,
        "source": result.source_facts.as_record(),
        "parser": result.parser_facts.as_record(),
        "columns": [
            {
                "name": item.name,
                "role": item.role.value,
                "dtype": item.dtype,
                "unit": item.unit,
                "unitless": item.unitless,
            }
            for item in result.column_metadata
        ],
        "inspection": result.inspection.as_record(),
        "diagnostics": _diagnostic_records(result.diagnostics),
    }


def _run_record(result: RunResult, output: Path) -> dict[str, Any]:
    return {
        "mode": "run",
        "status": result.manifest.status,
        "run_id": result.manifest.identity.run_id,
        "manifest_sha256": result.manifest_sha256,
        "output": output.resolve(strict=False).as_posix(),
        "artifact_paths": list(result.artifact_paths),
        "diagnostics": _diagnostic_records(result.manifest.diagnostics),
    }


def _text(record: dict[str, Any]) -> str:
    mode = str(record["mode"])
    if mode == "validate":
        lines = [f"Validated recipe: {record['resolved_hash']}"]
    elif mode == "plan":
        lines = [
            f"Resolved plan: {record['resolved_hash']}",
            f"Stages: {', '.join(record['stages'])}",
            f"Operations: {len(record['operations'])}",
        ]
    elif mode == "inspect":
        source = record["source"]
        inspection = record["inspection"]
        lines = [
            f"Source: {source['logical_name']}",
            f"SHA-256: {source['sha256']}",
            f"Shape: {inspection['shape'][0]} x {inspection['shape'][1]}",
        ]
    else:
        lines = [
            f"Run: {record['run_id']}",
            f"Output: {record['output']}",
            f"Artifacts: {len(record['artifact_paths'])}",
        ]
    diagnostics = record.get("diagnostics", [])
    if diagnostics:
        lines.append("Diagnostics:")
        for item in diagnostics:
            location = f" at {item['location']}" if item["location"] else ""
            count = (
                f" (count={item['count']})" if item["count"] is not None else ""
            )
            hint = f" Hint: {item['hint']}" if item["hint"] else ""
            lines.append(
                f"[{str(item['severity']).upper()} {item['code']}] "
                f"{item['message']}{location}{count}.{hint}"
            )
    else:
        lines.append("Diagnostics: none")
    return "\n".join(lines)


def _emit(record: dict[str, Any], output_format: OutputFormat) -> None:
    if output_format == "json":
        click.echo(canonical_json_bytes(record).decode(), nl=False)
    else:
        click.echo(_text(record))


def _failure_code(error: LabRecipeError) -> int:
    if isinstance(error, RecipeError | RegistryError):
        return 2
    if isinstance(error, SourceError | DataValidationError | TransformError | AnalysisError):
        return 3
    if isinstance(error, RenderError | SerializationError | ArtifactError):
        return 4
    return 3


def _fail(error: LabRecipeError, output_format: OutputFormat) -> None:
    record = {
        "status": "error",
        "error_type": type(error).__name__,
        "diagnostics": _diagnostic_records(error.diagnostics),
    }
    if output_format == "json":
        click.echo(canonical_json_bytes(record).decode(), err=True, nl=False)
    else:
        click.echo(f"Error: {error}", err=True)
        for diagnostic in error.diagnostics:
            click.echo(diagnostic.render(), err=True)
    raise click.exceptions.Exit(_failure_code(error))


def _call(
    function: Callable[..., Any],
    *args: Any,
    output_format: OutputFormat,
    **kwargs: Any,
) -> Any:
    try:
        return function(*args, **kwargs)
    except LabRecipeError as error:
        _fail(error, output_format)


def _format_option(function: Callable[..., Any]) -> Callable[..., Any]:
    return click.option(
        "--format",
        "output_format",
        type=click.Choice(("text", "json"), case_sensitive=True),
        default="text",
        show_default=True,
    )(function)


@click.group()
def main() -> None:
    """Run reproducible local experimental-data recipes."""


@main.command("validate")
@click.argument("recipe", type=click.Path(path_type=Path, dir_okay=False))
@_format_option
def validate_command(recipe: Path, output_format: OutputFormat) -> None:
    """Validate RECIPE without reading its scientific source."""

    result = _call(validate_recipe, recipe, output_format=output_format)
    _emit(_validate_record(result), output_format)


def _plan_command(
    function: Callable[[Path], ExecutionPlan],
    recipe: Path,
    output_format: OutputFormat,
) -> None:
    result = _call(function, recipe, output_format=output_format)
    _emit(_plan_record(result), output_format)


@main.command("plan")
@click.argument("recipe", type=click.Path(path_type=Path, dir_okay=False))
@_format_option
def plan_command(recipe: Path, output_format: OutputFormat) -> None:
    """Resolve and display the immutable execution plan."""

    _plan_command(plan_recipe, recipe, output_format)


@main.command("explain")
@click.argument("recipe", type=click.Path(path_type=Path, dir_okay=False))
@_format_option
def explain_command(recipe: Path, output_format: OutputFormat) -> None:
    """Exact alias of plan."""

    _plan_command(explain_recipe, recipe, output_format)


@main.command("inspect")
@click.argument("recipe", type=click.Path(path_type=Path, dir_okay=False))
@_format_option
def inspect_command(recipe: Path, output_format: OutputFormat) -> None:
    """Inspect source quality without executing science or writing outputs."""

    result = _call(inspect_source, recipe, output_format=output_format)
    _emit(_inspection_record(result), output_format)


@main.command("run")
@click.argument("recipe", type=click.Path(path_type=Path, dir_okay=False))
@click.option(
    "--output",
    type=click.Path(path_type=Path, file_okay=False),
    required=True,
    help="Previously nonexistent output directory.",
)
@_format_option
def run_command(recipe: Path, output: Path, output_format: OutputFormat) -> None:
    """Execute RECIPE and atomically publish one complete evidence bundle."""

    result = _call(run_recipe, recipe, output, output_format=output_format)
    _emit(_run_record(result, output), output_format)


if __name__ == "__main__":
    main()
