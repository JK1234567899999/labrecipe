"""Pure static recipe reference and provider planning."""

from __future__ import annotations

import importlib.metadata
import importlib.util
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import PurePosixPath
from types import MappingProxyType
from typing import Any

from pydantic import BaseModel, ValidationError

from .diagnostics import Diagnostic, DiagnosticSeverity
from .errors import RecipeValidationError, UnknownOperationError
from .hashing import canonical_json, hash_bytes
from .randomness import OperationRngRecord, derive_operation_rng
from .recipe.canonical import ProviderFact, RecipeDocument, ResolvedEvidence, resolve_evidence
from .recipe.models import ColumnRole, JsonValue, NumericTolerance, Recipe, XlsxSourceSpec
from .registry import (
    AnalysisDescriptor,
    ColumnSchema,
    FigureDescriptor,
    OperationCategory,
    OperationEntry,
    OperationRegistry,
    TransformDescriptor,
    default_registry,
)


@dataclass(frozen=True, slots=True)
class PlannedOperation:
    """One statically resolved operation with recorded provider facts."""

    id: str
    category: OperationCategory
    name: str
    provider: str
    provider_version: str
    provider_api: str | None
    optional_extra: str | None
    source_stage: str
    output_stage: str | None
    parameters: Mapping[str, JsonValue]
    randomness: OperationRngRecord | None = None


@dataclass(frozen=True, slots=True)
class ResolvedOutputPolicy:
    """Fully expanded logical output selection and numeric equivalence policy."""

    directory: str
    stages: tuple[str, ...]
    data_formats: tuple[str, ...]
    figure_formats: tuple[str, ...]
    numeric_tolerances: Mapping[str, Mapping[str, NumericTolerance]]

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "numeric_tolerances",
            MappingProxyType(
                {
                    stage: MappingProxyType(dict(columns))
                    for stage, columns in self.numeric_tolerances.items()
                }
            ),
        )

    def as_record(self) -> dict[str, Any]:
        return {
            "directory": self.directory,
            "stages": list(self.stages),
            "data_formats": list(self.data_formats),
            "figure_formats": list(self.figure_formats),
            "numeric_tolerances": {
                stage: {
                    column: tolerance.model_dump(mode="json")
                    for column, tolerance in columns.items()
                }
                for stage, columns in self.numeric_tolerances.items()
            },
        }


@dataclass(frozen=True, slots=True)
class ExecutionPlan:
    """An immutable I/O-free plan for later execution phases."""

    recipe_hash: str | None
    stages: tuple[str, ...]
    stage_schemas: Mapping[str, tuple[ColumnSchema, ...]]
    operations: tuple[PlannedOperation, ...]
    outputs: ResolvedOutputPolicy
    resolved: ResolvedEvidence

    def __post_init__(self) -> None:
        object.__setattr__(self, "stage_schemas", MappingProxyType(dict(self.stage_schemas)))

    @property
    def resolved_hash(self) -> str:
        return self.resolved.resolved_hash

    @property
    def canonical_json(self) -> str:
        return self.resolved.canonical_json


def _diagnostic(
    *,
    code: str,
    message: str,
    location: str,
    details: Mapping[str, JsonValue],
    hint: str,
) -> Diagnostic:
    return Diagnostic(
        code=code,
        severity=DiagnosticSeverity.ERROR,
        stage="plan",
        message=message,
        location=location,
        count=1,
        details=details,
        hint=hint,
    )


def _resolve_operation(
    registry: OperationRegistry,
    *,
    category: OperationCategory,
    name: str,
    operation_id: str,
    location: str,
) -> OperationEntry:
    entry = registry.get(category, name)
    if entry is None:
        available = registry.available_names(category)
        diagnostic = _diagnostic(
            code="OPERATION_UNKNOWN",
            message=f"Unknown {category.value} operation {name!r} for {operation_id!r}.",
            location=location,
            details={
                "operation_id": operation_id,
                "category": category.value,
                "name": name,
                "available": list(available),
            },
            hint=(
                f"Use one of: {', '.join(available)}."
                if available
                else f"Remove {operation_id!r}; no {category.value} operations are registered."
            ),
        )
        raise UnknownOperationError(diagnostics=[diagnostic])
    if not entry.is_available():
        extra = entry.required_extra or name
        diagnostic = _diagnostic(
            code="OPERATION_PROVIDER_UNAVAILABLE",
            message=(
                f"Provider {entry.provider!r} for {category.value} operation {name!r} "
                "is not installed."
            ),
            location=location,
            details={
                "operation_id": operation_id,
                "category": category.value,
                "name": name,
                "provider": entry.provider,
                "extra": extra,
            },
            hint=f"Install the provider with `pip install labrecipe[{extra}]`.",
        )
        raise UnknownOperationError(diagnostics=[diagnostic])
    return entry


def _xlsx_provider_facts(recipe: Recipe) -> tuple[ProviderFact, ...]:
    if not isinstance(recipe.source, XlsxSourceSpec):
        return ()
    facts: list[ProviderFact] = []
    for provider in ("openpyxl", "defusedxml"):
        if importlib.util.find_spec(provider) is None:
            diagnostic = _diagnostic(
                code="SOURCE_PROVIDER_UNAVAILABLE",
                message=f"Provider {provider!r} for xlsx sources is not installed.",
                location="source.engine",
                details={"format": "xlsx", "provider": provider, "extra": "excel"},
                hint="Install the provider with `pip install labrecipe[excel]`.",
            )
            raise RecipeValidationError(diagnostics=[diagnostic])
        facts.append(
            ProviderFact(
                operation_id=f"source:{provider}",
                category="source",
                name="xlsx",
                provider=provider,
                version=importlib.metadata.version(provider),
                api=None,
                optional_extra="excel",
            )
        )
    return tuple(facts)


def _require_columns(
    schema: tuple[ColumnSchema, ...],
    columns: tuple[str, ...],
    *,
    location: str,
    operation_id: str | None = None,
) -> None:
    declared = {column.name for column in schema}
    missing = tuple(column for column in columns if column not in declared)
    if missing:
        diagnostic = _diagnostic(
            code="COLUMN_REFERENCE_UNKNOWN",
            message=f"Unknown column reference(s): {', '.join(missing)}.",
            location=location,
            details={
                "missing": list(missing),
                "available": sorted(declared),
                **({"operation_id": operation_id} if operation_id is not None else {}),
            },
            hint="Declare the columns or correct the operation column references.",
        )
        raise RecipeValidationError(diagnostics=[diagnostic])


def _require_stage(
    stage: str,
    stages: list[str],
    *,
    location: str,
    operation_id: str | None = None,
) -> None:
    if stage not in stages:
        diagnostic = _diagnostic(
            code="STAGE_REFERENCE_UNKNOWN",
            message=f"Stage {stage!r} is not available at this point in the recipe.",
            location=location,
            details={
                "stage": stage,
                "available": list(stages),
                **({"operation_id": operation_id} if operation_id is not None else {}),
            },
            hint="Reference raw or an output stage created by an earlier transform.",
        )
        raise RecipeValidationError(diagnostics=[diagnostic])


def _resolve_outputs(
    recipe: Recipe,
    stages: tuple[str, ...],
    schemas: Mapping[str, tuple[ColumnSchema, ...]],
) -> ResolvedOutputPolicy:
    source_path = PurePosixPath(recipe.source.path)
    output_path = PurePosixPath(recipe.outputs.directory)
    if (
        output_path == source_path
        or output_path in source_path.parents
        or source_path in output_path.parents
    ):
        diagnostic = _diagnostic(
            code="OUTPUT_SOURCE_ALIAS",
            message="Output directory must not alias or contain the declared source path.",
            location="outputs.directory",
            details={"output": output_path.as_posix(), "source": source_path.as_posix()},
            hint="Choose a separate recipe-relative output directory.",
        )
        raise RecipeValidationError(diagnostics=[diagnostic])

    selection = recipe.outputs.stage_selection
    selected = stages[1:] if selection == "all_derived" else tuple(selection)
    unknown = tuple(stage for stage in selected if stage not in stages)
    if unknown:
        diagnostic = _diagnostic(
            code="OUTPUT_STAGE_UNKNOWN",
            message=f"Unknown output stage(s): {', '.join(unknown)}.",
            location="outputs.stage_selection",
            details={"missing": list(unknown), "available": list(stages)},
            hint="Select raw or a stage produced by a declared transform.",
        )
        raise RecipeValidationError(diagnostics=[diagnostic])

    overrides = recipe.outputs.numeric_tolerances
    unknown_tolerance_stages = tuple(stage for stage in overrides if stage not in selected)
    if unknown_tolerance_stages:
        diagnostic = _diagnostic(
            code="OUTPUT_TOLERANCE_STAGE_UNKNOWN",
            message="Numeric tolerances reference an unselected output stage.",
            location="outputs.numeric_tolerances",
            details={"stages": list(unknown_tolerance_stages), "selected": list(selected)},
            hint="Declare tolerances only for selected output stages.",
        )
        raise RecipeValidationError(diagnostics=[diagnostic])

    resolved: dict[str, dict[str, NumericTolerance]] = {}
    for stage in selected:
        schema = schemas[stage]
        names = {column.name for column in schema}
        stage_overrides = overrides.get(stage, {})
        unknown_columns = tuple(column for column in stage_overrides if column not in names)
        if unknown_columns:
            diagnostic = _diagnostic(
                code="OUTPUT_TOLERANCE_COLUMN_UNKNOWN",
                message="Numeric tolerances reference unknown stage columns.",
                location=f"outputs.numeric_tolerances.{stage}",
                details={"columns": list(unknown_columns), "available": sorted(names)},
                hint="Use exact column names present in the selected stage.",
            )
            raise RecipeValidationError(diagnostics=[diagnostic])
        columns: dict[str, NumericTolerance] = dict(stage_overrides)
        floating_candidates = tuple(
            column.name
            for column in schema
            if column.role in {ColumnRole.AXIS, ColumnRole.SIGNAL}
        )
        for column in floating_candidates:
            if column not in columns and recipe.outputs.default_numeric_tolerance is not None:
                columns[column] = recipe.outputs.default_numeric_tolerance
        missing = tuple(column for column in floating_candidates if column not in columns)
        if missing:
            diagnostic = _diagnostic(
                code="OUTPUT_TOLERANCE_MISSING",
                message="Selected floating outputs require an explicit numeric tolerance.",
                location=f"outputs.numeric_tolerances.{stage}",
                details={"columns": list(missing)},
                hint="Set default_numeric_tolerance or declare each selected column.",
            )
            raise RecipeValidationError(diagnostics=[diagnostic])
        resolved[stage] = columns
    return ResolvedOutputPolicy(
        directory=recipe.outputs.directory,
        stages=selected,
        data_formats=recipe.outputs.data_formats,
        figure_formats=recipe.outputs.figure_formats,
        numeric_tolerances=resolved,
    )


def _planned(
    *,
    operation_id: str,
    category: OperationCategory,
    name: str,
    entry: OperationEntry,
    source_stage: str,
    output_stage: str | None,
    parameters: Mapping[str, JsonValue],
) -> PlannedOperation:
    return PlannedOperation(
        id=operation_id,
        category=category,
        name=name,
        provider=entry.provider,
        provider_version=entry.version,
        provider_api=entry.api_version,
        optional_extra=entry.required_extra,
        source_stage=source_stage,
        output_stage=output_stage,
        parameters=MappingProxyType(dict(parameters)),
    )


def _resolve_operation_randomness(
    recipe: Recipe,
    operations: tuple[PlannedOperation, ...],
    registry: OperationRegistry,
) -> tuple[PlannedOperation, ...]:
    resolved: list[PlannedOperation] = []
    for operation in operations:
        entry = registry.get(operation.category, operation.name)
        assert entry is not None
        if not entry.stochastic:
            resolved.append(operation)
            continue
        if (
            entry.rng_algorithm is None
            or entry.resample_parameter is None
            or entry.batch_parameter is None
            or entry.resample_parameter not in operation.parameters
            or entry.batch_parameter not in operation.parameters
        ):
            diagnostic = _diagnostic(
                code="RNG_FACTS_REQUIRED",
                message=(
                    "Stochastic operations require declared algorithm, resample, "
                    "and batch facts."
                ),
                location=f"{operation.category.value}.{operation.id}.parameters",
                details={"operation_id": operation.id, "operation": operation.name},
                hint="Register and provide the operation's resample and batch parameter facts.",
            )
            raise RecipeValidationError(diagnostics=[diagnostic])
        resample_count = operation.parameters[entry.resample_parameter]
        batch_count = operation.parameters[entry.batch_parameter]
        if isinstance(resample_count, bool) or not isinstance(resample_count, int):
            resample_count = -1
        if isinstance(batch_count, bool) or not isinstance(batch_count, int):
            batch_count = 0
        _, record = derive_operation_rng(
            recipe.random_seed,
            operation.category.value,
            operation.id,
            stochastic=True,
            algorithm=entry.rng_algorithm,
            provider=entry.provider,
            provider_version=entry.version,
            resample_count=resample_count,
            batch_count=batch_count,
        )
        resolved.append(replace(operation, randomness=record))
    return tuple(resolved)


def _parameter_column_values(value: Any, *, mapping_side: str) -> tuple[str, ...]:
    if isinstance(value, str):
        return (value,)
    if isinstance(value, Mapping):
        selected = value.keys() if mapping_side == "keys" else value.values()
        return tuple(str(item) for item in selected)
    if isinstance(value, Sequence) and not isinstance(value, str | bytes | bytearray):
        return tuple(str(item) for item in value)
    raise ValueError("column parameter must be a string, sequence, or mapping")


def _descriptor_parameters(
    entry: TransformDescriptor | AnalysisDescriptor | FigureDescriptor,
    parameters: Mapping[str, JsonValue],
    *,
    location: str,
) -> tuple[BaseModel, Mapping[str, JsonValue]]:
    try:
        resolved = entry.validate_parameters(parameters)
    except ValidationError as exc:
        diagnostic = _diagnostic(
            code="OPERATION_PARAMETERS_INVALID",
            message=f"Parameters for {entry.category.value} {entry.name!r} are invalid: {exc}.",
            location=location,
            details={
                "operation": entry.name,
                "errors": exc.errors(include_url=False, include_context=False),
            },
            hint=f"Use only the typed parameters declared by this {entry.category.value}.",
        )
        raise RecipeValidationError(diagnostics=[diagnostic]) from exc
    dumped = resolved.model_dump(mode="json", exclude_none=False, warnings="error")
    return resolved, MappingProxyType(dict(dumped))


def _resolve_transform_schema(
    entry: TransformDescriptor,
    input_schema: tuple[ColumnSchema, ...],
    parameters: BaseModel,
    *,
    recipe_columns: tuple[str, ...],
    location: str,
) -> tuple[ColumnSchema, ...]:
    input_references = list(recipe_columns)
    for field in entry.input_parameter_fields:
        input_references.extend(
            _parameter_column_values(getattr(parameters, field), mapping_side="keys")
        )
    _require_columns(input_schema, tuple(input_references), location=location)
    try:
        output = entry.schema_effect.resolve(input_schema, parameters)
    except (TypeError, ValueError) as exc:
        diagnostic = _diagnostic(
            code="COLUMN_SCHEMA_EFFECT_INVALID",
            message=f"Transform {entry.name!r} has an invalid column effect: {exc}.",
            location=location,
            details={"operation": entry.name, "effect": entry.schema_effect.kind},
            hint="Correct input/output columns, collisions, rename/drop rules, or units.",
        )
        raise RecipeValidationError(diagnostics=[diagnostic]) from exc
    output_names = {column.name for column in output}
    output_references: list[str] = []
    for field in entry.output_parameter_fields:
        output_references.extend(
            _parameter_column_values(getattr(parameters, field), mapping_side="values")
        )
    missing_outputs = [name for name in output_references if name not in output_names]
    if missing_outputs:
        diagnostic = _diagnostic(
            code="COLUMN_SCHEMA_OUTPUT_MISSING",
            message=f"Transform {entry.name!r} did not declare output columns.",
            location=location,
            details={"missing": missing_outputs, "available": sorted(output_names)},
            hint="Make the descriptor schema effect match its typed output parameters.",
        )
        raise RecipeValidationError(diagnostics=[diagnostic])
    return output


def plan_recipe(
    recipe_or_document: Recipe | RecipeDocument,
    *,
    registry: OperationRegistry | None = None,
) -> ExecutionPlan:
    """Resolve all static references and optional providers without opening source data."""

    if isinstance(recipe_or_document, RecipeDocument):
        recipe = recipe_or_document.resolved
        recipe_hash = recipe_or_document.resolved_hash
    else:
        recipe = recipe_or_document
        serialized_recipe = canonical_json(recipe)
        recipe_hash = hash_bytes(serialized_recipe.encode("utf-8"))
    registry = registry if registry is not None else default_registry()
    source_providers = _xlsx_provider_facts(recipe)

    stages = ["raw"]
    raw_schema = tuple(
        ColumnSchema(column.name, column.role, column.unit, column.unitless)
        for column in recipe.columns
    )
    stage_schemas: dict[str, tuple[ColumnSchema, ...]] = {"raw": raw_schema}
    planned: list[PlannedOperation] = []
    for index, transform in enumerate(recipe.transforms):
        base = f"transforms.{index}"
        _require_stage(transform.input_stage, stages, location=f"{base}.input_stage")
        if transform.output_stage in stages:
            diagnostic = _diagnostic(
                code="STAGE_OUTPUT_DUPLICATE",
                message=f"Stage {transform.output_stage!r} is already defined.",
                location=f"{base}.output_stage",
                details={"stage": transform.output_stage},
                hint="Give each transform output a new unique stage name.",
            )
            raise RecipeValidationError(diagnostics=[diagnostic])
        entry = _resolve_operation(
            registry,
            category=OperationCategory.TRANSFORM,
            name=transform.operation,
            operation_id=transform.id,
            location=f"{base}.operation",
        )
        input_schema = stage_schemas[transform.input_stage]
        if isinstance(entry, TransformDescriptor):
            typed_parameters, effective_parameters = _descriptor_parameters(
                entry, transform.parameters, location=f"{base}.parameters"
            )
            output_schema = _resolve_transform_schema(
                entry,
                input_schema,
                typed_parameters,
                recipe_columns=transform.columns,
                location=f"{base}.columns",
            )
        else:
            _require_columns(input_schema, transform.columns, location=f"{base}.columns")
            effective_parameters = transform.parameters
            output_schema = input_schema
        planned.append(
            _planned(
                operation_id=transform.id,
                category=OperationCategory.TRANSFORM,
                name=transform.operation,
                entry=entry,
                source_stage=transform.input_stage,
                output_stage=transform.output_stage,
                parameters=effective_parameters,
            )
        )
        stages.append(transform.output_stage)
        stage_schemas[transform.output_stage] = output_schema

    analysis_ids: set[str] = set()
    analyses_by_id = {analysis.id: analysis for analysis in recipe.analyses}
    for index, analysis in enumerate(recipe.analyses):
        base = f"analyses.{index}"
        _require_stage(
            analysis.stage,
            stages,
            location=f"{base}.stage",
            operation_id=analysis.id,
        )
        entry = _resolve_operation(
            registry,
            category=OperationCategory.ANALYSIS,
            name=analysis.operation,
            operation_id=analysis.id,
            location=f"{base}.operation",
        )
        if isinstance(entry, AnalysisDescriptor):
            typed_parameters, effective_parameters = _descriptor_parameters(
                entry, analysis.parameters, location=f"{base}.parameters"
            )
            analysis_columns = tuple(
                dict.fromkeys((*analysis.columns, *entry.resolve_columns(typed_parameters)))
            )
            _require_columns(
                stage_schemas[analysis.stage],
                analysis_columns,
                location=f"{base}.columns",
                operation_id=analysis.id,
            )
        else:
            _require_columns(
                stage_schemas[analysis.stage],
                analysis.columns,
                location=f"{base}.columns",
                operation_id=analysis.id,
            )
            effective_parameters = analysis.parameters
        planned.append(
            _planned(
                operation_id=analysis.id,
                category=OperationCategory.ANALYSIS,
                name=analysis.operation,
                entry=entry,
                source_stage=analysis.stage,
                output_stage=None,
                parameters=effective_parameters,
            )
        )
        analysis_ids.add(analysis.id)

    for index, figure in enumerate(recipe.figures):
        base = f"figures.{index}"
        _require_stage(figure.stage, stages, location=f"{base}.stage")
        _require_columns(stage_schemas[figure.stage], figure.columns, location=f"{base}.columns")
        missing_analyses = tuple(ref for ref in figure.analyses if ref not in analysis_ids)
        if missing_analyses:
            diagnostic = _diagnostic(
                code="ANALYSIS_REFERENCE_UNKNOWN",
                message=f"Unknown analysis reference(s): {', '.join(missing_analyses)}.",
                location=f"{base}.analyses",
                details={"missing": list(missing_analyses), "available": sorted(analysis_ids)},
                hint="Reference an analysis declared earlier in the analyses list.",
            )
            raise RecipeValidationError(diagnostics=[diagnostic])
        entry = _resolve_operation(
            registry,
            category=OperationCategory.FIGURE,
            name=figure.operation,
            operation_id=figure.id,
            location=f"{base}.operation",
        )
        if isinstance(entry, FigureDescriptor):
            from .visualization.models import FigureParameters, resolve_figure_spec

            typed_parameters, _ = _descriptor_parameters(
                entry, figure.parameters, location=f"{base}.parameters"
            )
            assert isinstance(typed_parameters, FigureParameters)
            resolved_figure = resolve_figure_spec(figure.id, entry.name, typed_parameters)
            for stage_index, stage in enumerate(resolved_figure.source_stages):
                _require_stage(
                    stage,
                    stages,
                    location=f"{base}.parameters.source_stages.{stage_index}",
                    operation_id=figure.id,
                )
                stage_columns = (
                    (
                        resolved_figure.x_column,
                        resolved_figure.y_columns[stage_index],
                    )
                    if resolved_figure.kind == "trace_overlay"
                    else ()
                ) + (
                    *resolved_figure.group_columns,
                    *resolved_figure.replicate_columns,
                )
                _require_columns(
                    stage_schemas[stage],
                    stage_columns,
                    location=f"{base}.parameters",
                    operation_id=figure.id,
                )
            if entry.required_analysis_operation is not None:
                assert resolved_figure.analysis_id is not None
                analysis = analyses_by_id.get(resolved_figure.analysis_id)
                if analysis is None:
                    diagnostic = _diagnostic(
                        code="FIGURE_ANALYSIS_UNKNOWN",
                        message=(
                            f"Figure {figure.id!r} references unknown analysis "
                            f"{resolved_figure.analysis_id!r}."
                        ),
                        location=f"{base}.parameters.analysis_id",
                        details={"analysis_id": resolved_figure.analysis_id},
                        hint="Reference an explicitly declared compatible analysis.",
                    )
                    raise RecipeValidationError(diagnostics=[diagnostic])
                if analysis.operation != entry.required_analysis_operation:
                    diagnostic = _diagnostic(
                        code="FIGURE_ANALYSIS_KIND_MISMATCH",
                        message="Figure analysis kind does not match the selected renderer.",
                        location=f"{base}.parameters.analysis_id",
                        details={
                            "analysis_id": analysis.id,
                            "actual": analysis.operation,
                            "required": entry.required_analysis_operation,
                        },
                        hint="Use a matching distribution or scatter analysis.",
                    )
                    raise RecipeValidationError(diagnostics=[diagnostic])
                if resolved_figure.table_id != entry.required_table:
                    diagnostic = _diagnostic(
                        code="FIGURE_TABLE_KIND_MISMATCH",
                        message="Figure table does not match the selected renderer.",
                        location=f"{base}.parameters.table_id",
                        details={
                            "table_id": resolved_figure.table_id,
                            "required": entry.required_table,
                        },
                        hint="Reference the analysis table required by the figure kind.",
                    )
                    raise RecipeValidationError(diagnostics=[diagnostic])
                table_columns = set(entry.table_columns)
                selected = {resolved_figure.x_column, *resolved_figure.y_columns}
                if not selected <= table_columns:
                    diagnostic = _diagnostic(
                        code="FIGURE_TABLE_COLUMN_UNKNOWN",
                        message="Figure selects columns absent from the analysis table.",
                        location=f"{base}.parameters",
                        details={
                            "missing": sorted(selected - table_columns),
                            "available": sorted(table_columns),
                        },
                        hint="Select columns exposed by the exact named analysis table.",
                    )
                    raise RecipeValidationError(diagnostics=[diagnostic])
                if analysis.stage != resolved_figure.source_stages[0]:
                    diagnostic = _diagnostic(
                        code="FIGURE_ANALYSIS_STAGE_MISMATCH",
                        message="Figure source stage does not match its analysis source stage.",
                        location=f"{base}.parameters.source_stages",
                        details={
                            "figure_stage": resolved_figure.source_stages[0],
                            "analysis_stage": analysis.stage,
                        },
                        hint="Use the same named stage as the referenced analysis.",
                    )
                    raise RecipeValidationError(diagnostics=[diagnostic])
            effective_parameters = MappingProxyType(
                resolved_figure.model_dump(mode="json", exclude={"id", "kind"})
            )
        else:
            effective_parameters = figure.parameters
        planned.append(
            _planned(
                operation_id=figure.id,
                category=OperationCategory.FIGURE,
                name=figure.operation,
                entry=entry,
                source_stage=figure.stage,
                output_stage=None,
                parameters=effective_parameters,
            )
        )

    operations = _resolve_operation_randomness(recipe, tuple(planned), registry)
    providers = source_providers + tuple(
        ProviderFact(
            operation_id=operation.id,
            category=operation.category.value,
            name=operation.name,
            provider=operation.provider,
            version=operation.provider_version,
            api=operation.provider_api,
            optional_extra=operation.optional_extra,
        )
        for operation in operations
    )
    return ExecutionPlan(
        recipe_hash=recipe_hash,
        stages=tuple(stages),
        stage_schemas=stage_schemas,
        operations=operations,
        outputs=_resolve_outputs(recipe, tuple(stages), stage_schemas),
        resolved=resolve_evidence(recipe, providers),
    )
