"""Ordered, group-safe, failure-atomic in-memory transform execution."""

from __future__ import annotations

from collections.abc import Mapping, Sequence

import numpy as np
import pandas as pd
from pydantic import ValidationError

from ..data.models import ColumnMetadata, LoadedDataset
from ..diagnostics import Diagnostic, DiagnosticSeverity, JsonValue
from ..errors import TransformError
from ..plan import ExecutionPlan, PlannedOperation
from ..randomness import RunRandomness
from ..recipe.canonical import RecipeDocument
from ..recipe.models import Recipe
from ..registry import (
    ColumnSchema,
    OperationCategory,
    OperationRegistry,
    TransformDescriptor,
)
from .grouping import PartitionError, partition_snapshot, reassemble_partitions
from .lineage import derive_lineage_id, raw_lineage_id
from .models import (
    FrameSnapshot,
    PointMask,
    StageStore,
    TransformOutcome,
    TransformRecord,
    TransformRunResult,
)


def _diagnostic(
    code: str,
    message: str,
    *,
    step_id: str,
    details: Mapping[str, JsonValue],
    group_key: tuple[tuple[str, str], ...] = (),
) -> Diagnostic:
    return Diagnostic(
        code=code,
        severity=DiagnosticSeverity.ERROR,
        stage="transform",
        message=message,
        location=f"transforms.{step_id}",
        count=1,
        details={"step_id": step_id, "group": dict(group_key), **dict(details)},
        hint="Correct the transform parameters or group-local data before retrying.",
    )


def _raise_failure(
    diagnostic: Diagnostic,
    *,
    step_id: str,
    group_key: tuple[tuple[str, str], ...],
    store: StageStore,
    records: Sequence[TransformRecord],
    cause: BaseException | None = None,
) -> None:
    error = TransformError(
        diagnostics=[diagnostic],
        step_id=step_id,
        group_key=group_key,
        stage_store=store,
        records=tuple(records),
    )
    if cause is None:
        raise error
    raise error from cause


def _initial_masks(dataset: LoadedDataset) -> tuple[PointMask, ...]:
    frame = dataset.frame
    row_ids = tuple(location.logical_record for location in dataset.source_locations)
    masks: list[PointMask] = []
    for column in frame.columns:
        missing = frame[column].isna().to_numpy()
        missing_ids = tuple(row_ids[index] for index in np.flatnonzero(missing))
        if missing_ids:
            masks.append(PointMask("missing", missing_ids, column=str(column)))
        if pd.api.types.is_numeric_dtype(frame[column]):
            values = frame[column].to_numpy(dtype=float, na_value=np.nan)
            infinite_ids = tuple(row_ids[index] for index in np.flatnonzero(np.isinf(values)))
            if infinite_ids:
                masks.append(PointMask("nonfinite", infinite_ids, column=str(column)))
    return tuple(masks)


def _schema_matches_metadata(
    schema: tuple[ColumnSchema, ...], metadata: tuple[ColumnMetadata, ...]
) -> bool:
    return len(schema) == len(metadata) and all(
        planned.name == actual.name
        and planned.role is actual.role
        and planned.unit == actual.unit
        and planned.unitless == actual.unitless
        for planned, actual in zip(schema, metadata, strict=True)
    )


def _metadata_from_schema(
    frame: pd.DataFrame, schema: tuple[ColumnSchema, ...]
) -> tuple[ColumnMetadata, ...]:
    return tuple(
        ColumnMetadata(
            item.name,
            item.role,
            str(frame[item.name].dtype),
            item.unit,
            item.unitless,
        )
        for item in schema
    )


def _cardinalities(snapshot: FrameSnapshot) -> tuple[int, int]:
    partitions = partition_snapshot(snapshot)
    if not partitions:
        return 0, 0
    has_groups = any(partition.context.group_labels for partition in partitions)
    has_replicates = any(partition.context.replicate_labels for partition in partitions)
    group_count = (
        len({partition.context.group_labels for partition in partitions}) if has_groups else 1
    )
    replicate_count = (
        len(
            {
                (partition.context.group_labels, partition.context.replicate_labels)
                for partition in partitions
            }
        )
        if has_replicates
        else 0
    )
    return group_count, replicate_count


def _units(metadata: Sequence[ColumnMetadata]) -> tuple[tuple[str, str | None], ...]:
    return tuple((item.name, item.unit) for item in metadata)


def _descriptor(
    registry: OperationRegistry,
    planned: PlannedOperation,
    *,
    store: StageStore,
    records: Sequence[TransformRecord],
) -> TransformDescriptor:
    entry = registry.get(OperationCategory.TRANSFORM, planned.name)
    if not isinstance(entry, TransformDescriptor):
        diagnostic = _diagnostic(
            "TRANSFORM_DESCRIPTOR_REQUIRED",
            f"Transform {planned.name!r} is not registered with an executable descriptor.",
            step_id=planned.id,
            details={"operation": planned.name},
        )
        _raise_failure(
            diagnostic,
            step_id=planned.id,
            group_key=(),
            store=store,
            records=records,
        )
    return entry


def _validate_actual_schema(
    frame: pd.DataFrame,
    schema: tuple[ColumnSchema, ...],
    *,
    step_id: str,
    store: StageStore,
    records: Sequence[TransformRecord],
) -> tuple[ColumnMetadata, ...]:
    expected = tuple(item.name for item in schema)
    actual = tuple(str(column) for column in frame.columns)
    if actual != expected:
        diagnostic = _diagnostic(
            "TRANSFORM_SCHEMA_MISMATCH",
            "Runtime output columns do not match the precomputed stage schema.",
            step_id=step_id,
            details={"expected": list(expected), "actual": list(actual)},
        )
        _raise_failure(
            diagnostic,
            step_id=step_id,
            group_key=(),
            store=store,
            records=records,
        )
    return _metadata_from_schema(frame, schema)


def run_transforms(
    loaded_dataset: LoadedDataset,
    resolved_recipe: Recipe | RecipeDocument,
    plan: ExecutionPlan,
    registry: OperationRegistry,
    randomness: RunRandomness | None = None,
) -> TransformRunResult:
    """Execute recipe transforms in order and publish only fully validated stages."""

    recipe = (
        resolved_recipe.resolved
        if isinstance(resolved_recipe, RecipeDocument)
        else resolved_recipe
    )
    randomness = randomness or RunRandomness(recipe.random_seed)
    raw_schema = plan.stage_schemas["raw"]
    if not _schema_matches_metadata(raw_schema, loaded_dataset.column_metadata):
        diagnostic = _diagnostic(
            "TRANSFORM_RAW_SCHEMA_MISMATCH",
            "Loaded column metadata does not match the planned raw schema.",
            step_id="raw",
            details={},
        )
        raise TransformError(diagnostics=[diagnostic], step_id="raw")
    raw_frame = loaded_dataset.frame
    row_ids = tuple(location.logical_record for location in loaded_dataset.source_locations)
    raw_lineage = raw_lineage_id(
        source_hash=loaded_dataset.source_facts.sha256,
        recipe_hash=plan.resolved_hash,
        parser_facts=loaded_dataset.parser_facts,
        column_metadata=loaded_dataset.column_metadata,
    )
    raw = FrameSnapshot(
        "raw",
        raw_lineage,
        raw_frame,
        row_ids,
        loaded_dataset.column_metadata,
        _initial_masks(loaded_dataset),
    )
    store = StageStore(raw)
    records: list[TransformRecord] = []
    all_diagnostics: list[Diagnostic] = []
    transform_specs = {item.id: item for item in recipe.transforms}
    planned_transforms = tuple(
        item for item in plan.operations if item.category is OperationCategory.TRANSFORM
    )
    for planned in planned_transforms:
        if planned.id not in transform_specs:
            diagnostic = _diagnostic(
                "TRANSFORM_PLAN_RECIPE_MISMATCH",
                "The execution plan contains a transform absent from the recipe.",
                step_id=planned.id,
                details={},
            )
            _raise_failure(
                diagnostic,
                step_id=planned.id,
                group_key=(),
                store=store,
                records=records,
            )
        descriptor = _descriptor(registry, planned, store=store, records=records)
        operation_context = randomness.context_for(planned)
        try:
            parameters = descriptor.validate_parameters(planned.parameters)
        except ValidationError as exc:
            diagnostic = _diagnostic(
                "TRANSFORM_PARAMETERS_INVALID",
                f"Resolved parameters for {planned.name!r} are invalid: {exc}.",
                step_id=planned.id,
                details={"operation": planned.name},
            )
            _raise_failure(
                diagnostic,
                step_id=planned.id,
                group_key=(),
                store=store,
                records=records,
                cause=exc,
            )
        input_snapshot = store[planned.source_stage]
        input_frame = input_snapshot.to_frame()
        partitions = partition_snapshot(input_snapshot)
        row_semantics = descriptor.resolve_row_semantics(parameters)
        outcomes: list[TransformOutcome] = []
        for partition in partitions:
            try:
                outcome = descriptor.invoke(
                    partition.to_frame(),
                    partition.context,
                    parameters,
                    input_snapshot.column_metadata,
                    operation_context,
                )
                if not isinstance(outcome, TransformOutcome):
                    raise TypeError("transform callable must return TransformOutcome")
            except TransformError as exc:
                diagnostic = (
                    exc.diagnostics[0]
                    if exc.diagnostics
                    else _diagnostic(
                        "TRANSFORM_OPERATION_FAILED",
                        f"Transform {planned.id!r} failed in one partition.",
                        step_id=planned.id,
                        group_key=partition.context.key,
                        details={},
                    )
                )
                _raise_failure(
                    diagnostic,
                    step_id=planned.id,
                    group_key=partition.context.key,
                    store=store,
                    records=records,
                    cause=exc,
                )
            except Exception as exc:
                diagnostic = _diagnostic(
                    "TRANSFORM_OPERATION_FAILED",
                    f"Transform {planned.id!r} failed in one partition: {exc}.",
                    step_id=planned.id,
                    group_key=partition.context.key,
                    details={"exception": type(exc).__name__},
                )
                _raise_failure(
                    diagnostic,
                    step_id=planned.id,
                    group_key=partition.context.key,
                    store=store,
                    records=records,
                    cause=exc,
                )
            outcomes.append(outcome)
        try:
            reassembled = reassemble_partitions(
                original_frame=input_frame,
                original_source_row_ids=input_snapshot.source_row_ids,
                input_metadata=input_snapshot.column_metadata,
                partitions=partitions,
                outcomes=outcomes,
                row_semantics=row_semantics,
            )
        except PartitionError as exc:
            _raise_failure(
                exc.diagnostic,
                step_id=planned.id,
                group_key=(),
                store=store,
                records=records,
                cause=exc,
            )
        output_frame = reassembled.to_frame()
        output_schema = plan.stage_schemas[planned.output_stage or ""]
        output_metadata = _validate_actual_schema(
            output_frame,
            output_schema,
            step_id=planned.id,
            store=store,
            records=records,
        )
        if any(item.severity is DiagnosticSeverity.ERROR for item in reassembled.diagnostics):
            diagnostic = next(
                item
                for item in reassembled.diagnostics
                if item.severity is DiagnosticSeverity.ERROR
            )
            _raise_failure(
                diagnostic,
                step_id=planned.id,
                group_key=(),
                store=store,
                records=records,
            )
        output_lineage = derive_lineage_id(
            parent_lineage_id=input_snapshot.lineage_id,
            step_id=planned.id,
            operation=planned.name,
            provider=descriptor.provider,
            provider_version=descriptor.version,
            provider_api=descriptor.api_version,
            effective_parameters=planned.parameters,
            input_stage=planned.source_stage,
            output_stage=planned.output_stage or "",
            input_columns=tuple(item.name for item in plan.stage_schemas[planned.source_stage]),
            output_columns=tuple(item.name for item in output_schema),
        )
        output_snapshot = FrameSnapshot(
            planned.output_stage or "",
            output_lineage,
            output_frame,
            reassembled.source_row_ids,
            output_metadata,
            (*input_snapshot.masks, *reassembled.masks),
        )
        input_groups, input_replicates = _cardinalities(input_snapshot)
        output_groups, output_replicates = _cardinalities(output_snapshot)
        record = TransformRecord(
            step_id=planned.id,
            operation=planned.name,
            provider=descriptor.provider,
            provider_version=descriptor.version,
            provider_api=descriptor.api_version,
            effective_parameters=planned.parameters,
            input_stage=planned.source_stage,
            output_stage=planned.output_stage or "",
            input_lineage_id=input_snapshot.lineage_id,
            output_lineage_id=output_lineage,
            input_columns=tuple(str(item) for item in input_frame.columns),
            output_columns=tuple(str(item) for item in output_frame.columns),
            input_units=_units(input_snapshot.column_metadata),
            output_units=_units(output_metadata),
            input_row_count=len(input_frame),
            output_row_count=len(output_frame),
            row_delta=len(output_frame) - len(input_frame),
            input_column_count=len(input_frame.columns),
            output_column_count=len(output_frame.columns),
            column_delta=len(output_frame.columns) - len(input_frame.columns),
            input_group_count=input_groups,
            output_group_count=output_groups,
            group_delta=output_groups - input_groups,
            input_replicate_count=input_replicates,
            output_replicate_count=output_replicates,
            replicate_delta=output_replicates - input_replicates,
            masks=reassembled.masks,
            evidence=reassembled.evidence,
            diagnostics=reassembled.diagnostics,
        )
        store = store.publish(output_snapshot, parent_stage=planned.source_stage)
        records.append(record)
        all_diagnostics.extend(reassembled.diagnostics)
    final_stage = planned_transforms[-1].output_stage if planned_transforms else "raw"
    return TransformRunResult(store, tuple(records), tuple(all_diagnostics), final_stage or "raw")
