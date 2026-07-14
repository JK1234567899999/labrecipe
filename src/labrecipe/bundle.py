"""Pure deterministic evidence-bundle inventory assembly."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any

import pandas as pd

from .diagnostics import Diagnostic, DiagnosticSeverity
from .errors import InventoryError
from .provenance import ArtifactSpec, StageReference, stage_reference
from .science import ScientificRunResult
from .serialization import (
    EquivalencePolicy,
    canonical_csv_bytes,
    canonical_json_bytes,
    diagnostics_json_bytes,
    ordered_diagnostics,
    quality_markdown_bytes,
    stage_schema_bytes,
    stage_schema_record,
)

_SAFE_ID = re.compile(r"^[A-Za-z][A-Za-z0-9_-]*$")


@dataclass(frozen=True, slots=True)
class AssembledArtifact:
    spec: ArtifactSpec
    data: bytes


@dataclass(frozen=True, slots=True)
class BundleAssembly:
    artifacts: tuple[AssembledArtifact, ...]

    @property
    def specs(self) -> tuple[ArtifactSpec, ...]:
        return tuple(item.spec for item in self.artifacts)

    @property
    def payloads(self) -> dict[str, bytes]:
        return {item.spec.path: item.data for item in self.artifacts}

    @property
    def paths(self) -> tuple[str, ...]:
        return tuple(item.spec.path for item in self.artifacts)


def _diagnostic(code: str, message: str, location: str, hint: str) -> Diagnostic:
    return Diagnostic(
        code=code,
        severity=DiagnosticSeverity.ERROR,
        stage="bundle",
        message=message,
        location=location,
        count=1,
        details={},
        hint=hint,
    )


def _fail(code: str, message: str, location: str, hint: str) -> None:
    raise InventoryError(diagnostics=[_diagnostic(code, message, location, hint)])


def _safe_id(value: str, location: str) -> str:
    if _SAFE_ID.fullmatch(value) is None:
        _fail(
            "BUNDLE_ID_UNSAFE",
            f"Artifact identifier {value!r} is not safe.",
            location,
            "Use letters, digits, underscore, and hyphen without path separators.",
        )
    return value


def _json_text(value: Any) -> str:
    return canonical_json_bytes(value).decode().removesuffix("\n")


def _policy(
    result: ScientificRunResult,
    artifact_id: str,
    stage: str,
    artifact_columns: tuple[str, ...],
) -> EquivalencePolicy:
    stage_tolerances = result.plan.outputs.numeric_tolerances.get(stage)
    if stage_tolerances is None:
        _fail(
            "BUNDLE_TOLERANCE_STAGE_MISSING",
            f"No resolved numeric tolerance policy exists for stage {stage!r}.",
            f"outputs.numeric_tolerances.{stage}",
            "Resolve a tolerance for every scientific source stage.",
        )
    selected = {
        column: stage_tolerances[column]
        for column in artifact_columns
        if column in stage_tolerances
    }
    return EquivalencePolicy(artifact_id=artifact_id, numeric_tolerances=selected)


def _table_policy(
    result: ScientificRunResult,
    artifact_id: str,
    stage: str,
    frame: pd.DataFrame,
) -> EquivalencePolicy:
    floating_columns = tuple(
        str(column)
        for column in frame.columns
        if pd.api.types.is_float_dtype(frame[column].dtype)
    )
    if not floating_columns:
        return EquivalencePolicy(artifact_id=artifact_id, numeric_tolerances={})
    source_tolerances = result.plan.outputs.numeric_tolerances.get(stage)
    if source_tolerances is None or not source_tolerances:
        _fail(
            "BUNDLE_TOLERANCE_TABLE_MISSING",
            "Analysis table has no resolved source-stage numeric tolerance.",
            artifact_id,
            "Declare a default or per-column numeric tolerance in outputs.",
        )
    default = next(iter(source_tolerances.values()))
    tolerances = {
        str(column): default
        for column in floating_columns
    }
    return EquivalencePolicy(artifact_id=artifact_id, numeric_tolerances=tolerances)


def _normalized_metrics(result: ScientificRunResult) -> tuple[pd.DataFrame, list[dict[str, Any]]]:
    columns = (
        "analysis_id",
        "method",
        "metric",
        "value_json",
        "source_stage",
        "source_lineage_id",
        "columns_json",
        "units_json",
        "missing_policy",
        "exclusion_policy",
        "effective_n",
        "experimental_unit",
        "aggregation",
        "assumptions_json",
        "diagnostic_codes_json",
        "group_json",
        "replicate_json",
        "source_row_ids_json",
        "excluded_source_row_ids_json",
        "details_json",
    )
    records: list[dict[str, Any]] = []
    rows: list[dict[str, Any]] = []
    for analysis in result.analyses.results:
        for metric in analysis.records:
            record = metric.as_record()
            records.append(record)
            rows.append(
                {
                    "analysis_id": metric.analysis_id,
                    "method": metric.method,
                    "metric": metric.metric,
                    "value_json": _json_text(record["value"]),
                    "source_stage": metric.source_stage,
                    "source_lineage_id": metric.source_lineage_id,
                    "columns_json": _json_text(record["columns"]),
                    "units_json": _json_text(record["units"]),
                    "missing_policy": metric.missing_policy,
                    "exclusion_policy": metric.exclusion_policy,
                    "effective_n": metric.effective_n,
                    "experimental_unit": metric.experimental_unit,
                    "aggregation": metric.aggregation,
                    "assumptions_json": _json_text(record["assumptions"]),
                    "diagnostic_codes_json": _json_text(record["diagnostic_codes"]),
                    "group_json": _json_text(record["group_key"]),
                    "replicate_json": _json_text(record["replicate_key"]),
                    "source_row_ids_json": _json_text(record["source_row_ids"]),
                    "excluded_source_row_ids_json": _json_text(
                        record["excluded_source_row_ids"]
                    ),
                    "details_json": _json_text(record["details"]),
                }
            )
    return pd.DataFrame(rows, columns=list(columns)), records


def _unique_references(references: list[StageReference]) -> tuple[StageReference, ...]:
    result: list[StageReference] = []
    seen: set[tuple[str, str, tuple[str, ...]]] = set()
    for reference in references:
        key = (reference.stage, reference.lineage_id, reference.columns)
        if key not in seen:
            seen.add(key)
            result.append(reference)
    return tuple(result)


def assemble_bundle(result: ScientificRunResult) -> BundleAssembly:
    """Assemble the exact ordered non-manifest inventory without filesystem writes."""

    for stage in result.transforms.stages.names:
        _safe_id(stage, "stages")
    planned_analyses = {
        operation.id
        for operation in result.plan.operations
        if operation.category.value == "analysis"
    }
    actual_analyses = {analysis.analysis_id for analysis in result.analyses.results}
    if planned_analyses != actual_analyses:
        _fail(
            "BUNDLE_ANALYSIS_INVENTORY_MISMATCH",
            "Analysis results do not match the resolved plan.",
            "analyses",
            "Execute every and only resolved analysis operation.",
        )
    for analysis in result.analyses.results:
        if analysis.source_stage not in result.transforms.stages:
            _fail(
                "BUNDLE_ANALYSIS_STAGE_MISSING",
                "Analysis references a stage that was not produced.",
                f"analyses.{analysis.analysis_id}.source_stage",
                "Retain the exact named stage used by the analysis.",
            )
        snapshot = result.transforms.stages[analysis.source_stage]
        if analysis.source_lineage_id != snapshot.lineage_id:
            _fail(
                "BUNDLE_ANALYSIS_LINEAGE_MISMATCH",
                "Analysis lineage does not match its named stage snapshot.",
                f"analyses.{analysis.analysis_id}.source_lineage_id",
                "Retain the exact input-stage lineage on every analysis result.",
            )
    planned_figures = {
        operation.id for operation in result.plan.operations if operation.category.value == "figure"
    }
    actual_figures = {figure.spec.id for figure in result.figures.figures}
    if planned_figures != actual_figures:
        _fail(
            "BUNDLE_FIGURE_INVENTORY_MISMATCH",
            "Figure results do not match the resolved plan.",
            "figures",
            "Render every and only resolved figure operation.",
        )

    artifacts: list[AssembledArtifact] = []

    def add(spec: ArtifactSpec, data: bytes) -> None:
        if not isinstance(data, bytes):
            _fail(
                "BUNDLE_PAYLOAD_INVALID",
                "Artifact payload is not immutable bytes.",
                spec.path,
                "Serialize every logical artifact to bytes before assembly.",
            )
        canonical_json_bytes(spec.model_dump(mode="json", exclude_none=False))
        artifacts.append(AssembledArtifact(spec, data))

    add(
        ArtifactSpec(
            id="recipe.source",
            path="recipe.source.yaml",
            kind="recipe_source",
            media_type="application/yaml",
            generating_step="report",
            generator_id="recipe",
        ),
        result.submitted_recipe_bytes,
    )
    try:
        resolved_value = json.loads(result.canonical_recipe)
    except json.JSONDecodeError as exc:
        _fail(
            "BUNDLE_RESOLVED_RECIPE_INVALID",
            "Resolved canonical recipe is not valid JSON.",
            "recipe.resolved",
            "Use the canonical resolved plan evidence.",
        )
        raise AssertionError from exc
    add(
        ArtifactSpec(
            id="recipe.resolved",
            path="recipe.resolved.json",
            kind="recipe_resolved",
            media_type="application/json",
            generating_step="report",
            generator_id="recipe",
        ),
        canonical_json_bytes(resolved_value),
    )

    for stage in result.plan.outputs.stages:
        if stage not in result.transforms.stages:
            _fail(
                "BUNDLE_STAGE_MISSING",
                f"Selected output stage {stage!r} was not produced.",
                f"outputs.stages.{stage}",
                "Execute every selected output stage before bundle assembly.",
            )
        snapshot = result.transforms.stages[stage]
        safe_stage = _safe_id(stage, "outputs.stages")
        frame = snapshot.to_frame()
        columns = tuple(str(column) for column in frame.columns)
        reference = stage_reference(result, stage, columns)
        policy = _policy(result, f"stage:{stage}", stage, columns)
        evidence = stage_schema_record(snapshot)
        add(
            ArtifactSpec(
                id=f"stage.{safe_stage}.data",
                path=f"data/stages/{safe_stage}.csv",
                kind="stage_data",
                media_type="text/csv",
                generating_step="source" if stage == "raw" else "transform",
                generator_id=(
                    "source"
                    if stage == "raw"
                    else next(
                        record.step_id
                        for record in result.transforms.records
                        if record.output_stage == stage
                    )
                ),
                stage=stage,
                lineage_id=snapshot.lineage_id,
                columns=columns,
                equivalence=policy,
                source_references=(reference,),
                evidence=evidence,
            ),
            canonical_csv_bytes(frame, columns=columns),
        )
        add(
            ArtifactSpec(
                id=f"stage.{safe_stage}.schema",
                path=f"data/stages/{safe_stage}.schema.json",
                kind="stage_schema",
                media_type="application/json",
                generating_step="source" if stage == "raw" else "transform",
                generator_id="source" if stage == "raw" else next(
                    record.step_id
                    for record in result.transforms.records
                    if record.output_stage == stage
                ),
                stage=stage,
                lineage_id=snapshot.lineage_id,
                columns=columns,
                equivalence=policy,
                source_references=(reference,),
                evidence=evidence,
            ),
            stage_schema_bytes(snapshot),
        )

    metric_frame, metric_records = _normalized_metrics(result)
    metric_references = _unique_references(
        [
            stage_reference(result, analysis.source_stage, analysis.columns)
            for analysis in result.analyses.results
        ]
        or [
            stage_reference(
                result,
                "raw",
                tuple(str(column) for column in result.transforms.stages["raw"].to_frame().columns),
            )
        ]
    )
    metric_policy = _table_policy(
        result, "metrics", metric_references[0].stage, metric_frame
    )
    metric_evidence = {"schema": list(metric_frame.columns), "records": metric_records}
    for suffix, media_type, data in (
        ("csv", "text/csv", canonical_csv_bytes(metric_frame)),
        ("json", "application/json", canonical_json_bytes(metric_evidence)),
    ):
        add(
            ArtifactSpec(
                id=f"metrics.{suffix}",
                path=f"tables/metrics.{suffix}",
                kind="metrics",
                media_type=media_type,
                generating_step="report",
                generator_id="metrics",
                stage=metric_references[0].stage,
                lineage_id=metric_references[0].lineage_id,
                columns=metric_references[0].columns,
                equivalence=metric_policy,
                source_references=metric_references,
                evidence=metric_evidence,
            ),
            data,
        )

    table_totals: dict[tuple[str, str], int] = {}
    for analysis in result.analyses.results:
        for table in analysis.tables:
            key = (analysis.analysis_id, table.name)
            table_totals[key] = table_totals.get(key, 0) + 1
    table_occurrences: dict[tuple[str, str], int] = {}
    for analysis in result.analyses.results:
        safe_analysis = _safe_id(analysis.analysis_id, "analyses.id")
        reference = stage_reference(result, analysis.source_stage, analysis.columns)
        for table in analysis.tables:
            safe_table = _safe_id(table.name, f"analyses.{analysis.analysis_id}.tables")
            key = (analysis.analysis_id, table.name)
            occurrence = table_occurrences.get(key, 0) + 1
            table_occurrences[key] = occurrence
            result_suffix = (
                f"--result-{occurrence:04d}" if table_totals[key] > 1 else ""
            )
            frame = pd.DataFrame([dict(row) for row in table.rows], columns=list(table.columns))
            artifact_id = (
                f"table:{analysis.analysis_id}:{table.name}"
                f"{':result-' + format(occurrence, '04d') if result_suffix else ''}"
            )
            add(
                ArtifactSpec(
                    id=f"table.{safe_analysis}.{safe_table}{result_suffix}",
                    path=f"tables/{safe_analysis}--{safe_table}{result_suffix}.csv",
                    kind="analysis_table",
                    media_type="text/csv",
                    generating_step="analysis",
                    generator_id=analysis.analysis_id,
                    stage=analysis.source_stage,
                    lineage_id=analysis.source_lineage_id,
                    columns=analysis.columns,
                    equivalence=_table_policy(
                        result, artifact_id, analysis.source_stage, frame
                    ),
                    source_references=(reference,),
                    evidence={
                        "analysis": analysis.as_record(),
                        "table": table.as_record(),
                    },
                ),
                canonical_csv_bytes(frame, columns=table.columns),
            )

    analysis_by_id = {
        analysis.analysis_id: analysis for analysis in result.analyses.results
    }
    for figure in result.figures.figures:
        safe_figure = _safe_id(figure.spec.id, "figures.id")
        for data_reference in figure.evidence.data_references:
            if data_reference.stage not in result.transforms.stages:
                _fail(
                    "BUNDLE_FIGURE_STAGE_MISSING",
                    "Figure evidence references a stage that was not produced.",
                    f"figures.{figure.spec.id}.data_references",
                    "Retain the exact named source stage on figure evidence.",
                )
            snapshot = result.transforms.stages[data_reference.stage]
            if data_reference.lineage_id != snapshot.lineage_id:
                _fail(
                    "BUNDLE_FIGURE_LINEAGE_MISMATCH",
                    "Figure evidence lineage does not match its named stage snapshot.",
                    f"figures.{figure.spec.id}.data_references",
                    "Retain the exact source lineage used to render the figure.",
                )
            if (
                data_reference.analysis_id is not None
                and data_reference.analysis_id not in analysis_by_id
            ):
                _fail(
                    "BUNDLE_FIGURE_ANALYSIS_MISSING",
                    "Figure evidence references an analysis result that is absent.",
                    f"figures.{figure.spec.id}.data_references",
                    "Retain every analysis result used to render the figure.",
                )
        references = _unique_references(
            [
                stage_reference(
                    result,
                    reference.stage,
                    (
                        analysis_by_id[reference.analysis_id].columns
                        if reference.analysis_id is not None
                        else reference.columns
                    ),
                )
                for reference in figure.evidence.data_references
            ]
        )
        expected_formats = tuple(figure.spec.formats)
        actual_formats = tuple(asset.format for asset in figure.assets)
        if actual_formats != expected_formats:
            _fail(
                "BUNDLE_FIGURE_FORMAT_MISMATCH",
                "Rendered figure formats do not match its resolved specification.",
                f"figures.{figure.spec.id}",
                "Render each requested figure format exactly once in order.",
            )
        for asset in figure.assets:
            if asset.format not in {"png", "svg", "pdf"}:
                _fail(
                    "BUNDLE_FIGURE_FORMAT_UNSUPPORTED",
                    f"Rendered figure format {asset.format!r} is unsupported.",
                    f"figures.{figure.spec.id}",
                    "Use only png, svg, or pdf output formats.",
                )
            add(
                ArtifactSpec(
                    id=f"figure.{safe_figure}.{asset.format}",
                    path=f"figures/{safe_figure}.{asset.format}",
                    kind="figure",
                    media_type=asset.media_type,
                    generating_step="figure",
                    generator_id=figure.spec.id,
                    stage=references[0].stage,
                    lineage_id=references[0].lineage_id,
                    columns=references[0].columns,
                    equivalence=EquivalencePolicy(
                        artifact_id=f"figure:{figure.spec.id}:{asset.format}",
                        numeric_tolerances={},
                    ),
                    source_references=references,
                    evidence={
                        "spec": figure.spec.model_dump(mode="json"),
                        "plot": figure.evidence.as_record(),
                        "renderer": dict(result.figures.renderer),
                    },
                ),
                asset.data,
            )

    diagnostics = ordered_diagnostics(result.diagnostics)
    diagnostic_evidence = {
        "diagnostics": [item.as_record() for item in diagnostics]
    }
    add(
        ArtifactSpec(
            id="report.quality",
            path="reports/quality.md",
            kind="quality_report",
            media_type="text/markdown",
            generating_step="report",
            generator_id="quality",
            evidence=diagnostic_evidence,
        ),
        quality_markdown_bytes(diagnostics),
    )
    add(
        ArtifactSpec(
            id="report.diagnostics",
            path="reports/diagnostics.json",
            kind="diagnostics",
            media_type="application/json",
            generating_step="report",
            generator_id="diagnostics",
            evidence=diagnostic_evidence,
        ),
        diagnostics_json_bytes(diagnostics),
    )

    paths = [item.spec.path for item in artifacts]
    normalized = [path.casefold() for path in paths]
    if len(paths) != len(set(paths)) or len(normalized) != len(set(normalized)):
        _fail(
            "BUNDLE_PATH_COLLISION",
            "Expected artifact paths collide exactly or under case normalization.",
            "artifacts",
            "Use globally unique safe stage, analysis, table, and figure IDs.",
        )
    ids = [item.spec.id for item in artifacts]
    if len(ids) != len(set(ids)):
        _fail(
            "BUNDLE_ID_COLLISION",
            "Expected artifact IDs are not globally unique.",
            "artifacts",
            "Use globally unique safe stage, analysis, table, and figure IDs.",
        )
    return BundleAssembly(tuple(artifacts))
