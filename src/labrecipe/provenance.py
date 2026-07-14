"""Versioned manifest models and complete scientific trace validation."""

from __future__ import annotations

import locale
import platform
import re
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from importlib import metadata
from pathlib import Path, PurePosixPath
from types import MappingProxyType
from typing import Any, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_serializer,
    field_validator,
    model_validator,
)

from .diagnostics import Diagnostic, DiagnosticSeverity
from .errors import SerializationError
from .hashing import hash_bytes
from .randomness import OperationRngRecord
from .science import ScientificRunResult
from .serialization import EquivalencePolicy, canonical_json_bytes, ordered_diagnostics

_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_SAFE_ID = re.compile(r"^[A-Za-z][A-Za-z0-9_.:-]*$")
_SCIENTIFIC_KINDS = frozenset({"stage_data", "stage_schema", "metrics", "analysis_table", "figure"})


def _diagnostic(code: str, message: str, location: str, hint: str) -> Diagnostic:
    return Diagnostic(
        code=code,
        severity=DiagnosticSeverity.ERROR,
        stage="provenance",
        message=message,
        location=location,
        count=1,
        details={},
        hint=hint,
    )


def _fail(code: str, message: str, location: str, hint: str) -> None:
    raise SerializationError(
        diagnostics=[_diagnostic(code, message, location, hint)]
    )


class FrozenRecord(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)


class StageReference(FrozenRecord):
    stage: str = Field(min_length=1)
    lineage_id: str = Field(min_length=1)
    columns: tuple[str, ...]
    units: tuple[tuple[str, str | None], ...]
    raw_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    resolved_recipe_hash: str = Field(pattern=r"^[0-9a-f]{64}$")

    @field_validator("columns")
    @classmethod
    def unique_columns(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        if not value or len(value) != len(set(value)):
            raise ValueError("stage-reference columns must be unique and nonempty")
        return value

    @model_validator(mode="after")
    def units_match_columns(self) -> StageReference:
        if tuple(name for name, _ in self.units) != self.columns:
            raise ValueError("stage-reference units must match columns in order")
        return self


ArtifactKind = Literal[
    "recipe_source",
    "recipe_resolved",
    "stage_data",
    "stage_schema",
    "metrics",
    "analysis_table",
    "figure",
    "quality_report",
    "diagnostics",
]


class ArtifactSpec(FrozenRecord):
    """One expected controlled-path artifact before bytes are written."""

    id: str = Field(pattern=r"^[A-Za-z][A-Za-z0-9_.:-]*$")
    path: str = Field(min_length=1)
    kind: ArtifactKind
    media_type: str = Field(min_length=1)
    generating_step: Literal["source", "transform", "analysis", "figure", "report"]
    generator_id: str = Field(min_length=1)
    stage: str | None = None
    lineage_id: str | None = None
    columns: tuple[str, ...] = ()
    equivalence: EquivalencePolicy | None = None
    source_references: tuple[StageReference, ...] = ()
    evidence: Mapping[str, Any] = Field(default_factory=dict)

    @field_validator("path")
    @classmethod
    def safe_relative_path(cls, value: str) -> str:
        if "\\" in value:
            raise ValueError("artifact path must use POSIX separators")
        path = PurePosixPath(value)
        if path.is_absolute() or ".." in path.parts or value in {"", "."}:
            raise ValueError("artifact path must be safe and relative")
        return path.as_posix()

    @field_validator("evidence", mode="after")
    @classmethod
    def freeze_evidence(cls, value: Mapping[str, Any]) -> Mapping[str, Any]:
        return MappingProxyType(dict(value))

    @field_serializer("evidence")
    def serialize_evidence(self, value: Mapping[str, Any]) -> dict[str, Any]:
        return dict(value)

    @model_validator(mode="after")
    def validate_trace_fields(self) -> ArtifactSpec:
        if len(self.columns) != len(set(self.columns)):
            raise ValueError("artifact columns must be unique")
        if (self.stage is None) != (self.lineage_id is None):
            raise ValueError("artifact stage and lineage_id must be declared together")
        if self.kind in _SCIENTIFIC_KINDS and (
            self.equivalence is None or not self.source_references
        ):
            raise ValueError("scientific artifacts require equivalence and source references")
        return self


class ArtifactRecord(ArtifactSpec):
    """One closed, hashed artifact ready for manifest inventory."""

    byte_size: int = Field(ge=0)
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")

    @classmethod
    def from_bytes(cls, spec: ArtifactSpec, content: bytes) -> ArtifactRecord:
        return cls.model_validate(
            {
                **spec.model_dump(mode="python"),
                "byte_size": len(content),
                "sha256": hash_bytes(content),
            }
        )


class EnvironmentFacts(FrozenRecord):
    python_version: str
    implementation: str
    labrecipe_version: str
    os: str
    os_release: str
    architecture: str
    locale: str
    timezone: str
    providers: tuple[tuple[str, str], ...]
    renderer: tuple[tuple[str, str], ...] = ()

    @classmethod
    def capture(cls, result: ScientificRunResult) -> EnvironmentFacts:
        providers = tuple(
            (provider.provider, provider.version) for provider in result.plan.resolved.providers
        )
        renderer: list[tuple[str, str]] = []
        if result.figures.figures:
            try:
                import matplotlib
                from matplotlib import ft2font

                renderer.extend(
                    [
                        ("matplotlib", matplotlib.__version__),
                        ("backend", str(matplotlib.get_backend())),
                        ("freetype", str(ft2font.__freetype_version__)),
                    ]
                )
            except (ImportError, AttributeError):
                renderer.append(("renderer", "unavailable"))
        locale_name = locale.getlocale()
        return cls(
            python_version=platform.python_version(),
            implementation=platform.python_implementation(),
            labrecipe_version=_labrecipe_version(),
            os=platform.system(),
            os_release=platform.release(),
            architecture=platform.machine(),
            locale=".".join(part for part in locale_name if part) or "unspecified",
            timezone=datetime.now().astimezone().tzname() or "unspecified",
            providers=providers,
            renderer=tuple(renderer),
        )


class StepProvenance(FrozenRecord):
    id: str = Field(pattern=r"^[A-Za-z][A-Za-z0-9_.:-]*$")
    kind: Literal["source", "transform", "analysis", "figure"]
    operation: str = Field(min_length=1)
    provider: str = Field(min_length=1)
    provider_version: str = Field(min_length=1)
    parameters: Mapping[str, Any] = Field(default_factory=dict)
    inputs: tuple[StageReference, ...] = ()
    outputs: tuple[StageReference, ...] = ()
    dependencies: tuple[str, ...] = ()
    units: Mapping[str, Any] = Field(default_factory=dict)
    masks: tuple[Mapping[str, Any], ...] = ()
    excluded_source_row_ids: tuple[int, ...] = ()
    diagnostics: tuple[Diagnostic, ...] = ()
    randomness: OperationRngRecord | None = None

    @field_validator("parameters", "units", mode="after")
    @classmethod
    def freeze_mapping(cls, value: Mapping[str, Any]) -> Mapping[str, Any]:
        return MappingProxyType(dict(value))

    @field_serializer("parameters", "units")
    def serialize_mapping(self, value: Mapping[str, Any]) -> dict[str, Any]:
        return dict(value)

    @field_serializer("randomness")
    def serialize_randomness(self, value: OperationRngRecord | None) -> Any:
        return None if value is None else value.as_record()


class ManifestIdentity(FrozenRecord):
    domain: Literal["labrecipe.run-identity.v1"] = "labrecipe.run-identity.v1"
    run_id: str = Field(pattern=r"^[0-9a-f]{64}$")
    raw_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    submitted_recipe_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    resolved_recipe_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    labrecipe_version: str
    providers: tuple[Mapping[str, str | None], ...]


class Manifest(FrozenRecord):
    manifest_version: Literal[1] = 1
    status: Literal["complete"] = "complete"
    identity: ManifestIdentity
    source: Mapping[str, Any]
    recipe: Mapping[str, str]
    environment: EnvironmentFacts
    resolved_plan: Mapping[str, Any]
    steps: tuple[StepProvenance, ...]
    artifacts: tuple[ArtifactRecord, ...]
    diagnostics: tuple[Diagnostic, ...]
    observed_utc: datetime

    @field_validator("observed_utc")
    @classmethod
    def require_aware_observation(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("manifest observation must be timezone-aware")
        return value.astimezone(UTC)

    @field_validator("source", "recipe", "resolved_plan", mode="after")
    @classmethod
    def freeze_manifest_mapping(cls, value: Mapping[str, Any]) -> Mapping[str, Any]:
        return MappingProxyType(dict(value))

    @field_serializer("source", "recipe", "resolved_plan")
    def serialize_manifest_mapping(self, value: Mapping[str, Any]) -> dict[str, Any]:
        return dict(value)

    def as_record(self) -> dict[str, Any]:
        return self.model_dump(mode="json", exclude_none=False, warnings="error")


class RunResult(FrozenRecord):
    manifest: Manifest
    manifest_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    artifact_paths: tuple[str, ...]


def _labrecipe_version() -> str:
    try:
        return metadata.version("labrecipe")
    except metadata.PackageNotFoundError:
        return "0.1.0"


def derive_run_identity(
    raw_sha256: str,
    submitted_recipe_hash: str,
    resolved_recipe_hash: str,
    providers: Sequence[Mapping[str, str | None]],
    *,
    labrecipe_version: str | None = None,
) -> ManifestIdentity:
    version = labrecipe_version or _labrecipe_version()
    provider_records = tuple(dict(provider) for provider in providers)
    payload = {
        "domain": "labrecipe.run-identity.v1",
        "raw_sha256": raw_sha256,
        "resolved_recipe_hash": resolved_recipe_hash,
        "labrecipe_version": version,
        "providers": provider_records,
    }
    run_id = hash_bytes(canonical_json_bytes(payload).removesuffix(b"\n"))
    return ManifestIdentity(
        run_id=run_id,
        raw_sha256=raw_sha256,
        submitted_recipe_hash=submitted_recipe_hash,
        resolved_recipe_hash=resolved_recipe_hash,
        labrecipe_version=version,
        providers=provider_records,
    )


def _reference(
    result: ScientificRunResult,
    stage: str,
    lineage_id: str,
    columns: Sequence[str],
) -> StageReference:
    metadata_by_name = {
        item.name: item for item in result.transforms.stages[stage].column_metadata
    }
    return StageReference(
        stage=stage,
        lineage_id=lineage_id,
        columns=tuple(columns),
        units=tuple((column, metadata_by_name[column].unit) for column in columns),
        raw_sha256=result.source_facts.sha256,
        resolved_recipe_hash=result.resolved_recipe_hash,
    )


def stage_reference(
    result: ScientificRunResult,
    stage: str,
    columns: Sequence[str],
) -> StageReference:
    """Build a complete artifact reference from one published stage snapshot."""

    snapshot = result.transforms.stages[stage]
    return _reference(result, stage, snapshot.lineage_id, columns)


def _planned(result: ScientificRunResult) -> dict[str, Any]:
    return {operation.id: operation for operation in result.plan.operations}


def _steps(result: ScientificRunResult) -> tuple[StepProvenance, ...]:
    planned = _planned(result)
    raw = result.transforms.stages["raw"]
    steps: list[StepProvenance] = [
        StepProvenance(
            id="source",
            kind="source",
            operation=f"load.{result.source_facts.format}",
            provider=result.parser_facts.engine,
            provider_version=(
                result.parser_facts.openpyxl_version
                or next(
                    (
                        provider.version
                        for provider in result.plan.resolved.providers
                        if provider.category == "source"
                    ),
                    "builtin",
                )
            ),
            parameters=result.parser_facts.as_record(),
            outputs=(
                _reference(
                    result,
                    "raw",
                    raw.lineage_id,
                    tuple(str(column) for column in raw.to_frame().columns),
                ),
            ),
            units={item.name: item.unit for item in raw.column_metadata},
            masks=tuple(mask.as_record() for mask in raw.masks),
            diagnostics=tuple(result.parser_facts.findings),
        )
    ]
    for record in result.transforms.records:
        operation = planned[record.step_id]
        steps.append(
            StepProvenance(
                id=record.step_id,
                kind="transform",
                operation=record.operation,
                provider=record.provider,
                provider_version=record.provider_version,
                parameters=dict(record.effective_parameters),
                inputs=(
                    _reference(
                        result,
                        record.input_stage,
                        record.input_lineage_id,
                        record.input_columns,
                    ),
                ),
                outputs=(
                    _reference(
                        result,
                        record.output_stage,
                        record.output_lineage_id,
                        record.output_columns,
                    ),
                ),
                units=dict(record.output_units),
                masks=tuple(mask.as_record() for mask in record.masks),
                excluded_source_row_ids=tuple(
                    row
                    for mask in record.masks
                    if mask.kind == "excluded"
                    for row in mask.source_row_ids
                ),
                diagnostics=record.diagnostics,
                randomness=operation.randomness,
            )
        )

    seen_analyses: set[str] = set()
    for analysis in result.analyses.results:
        if analysis.analysis_id in seen_analyses:
            continue
        seen_analyses.add(analysis.analysis_id)
        operation = planned.get(analysis.analysis_id)
        steps.append(
            StepProvenance(
                id=analysis.analysis_id,
                kind="analysis",
                operation=analysis.method,
                provider=operation.provider if operation is not None else "labrecipe",
                provider_version=(
                    operation.provider_version if operation is not None else _labrecipe_version()
                ),
                parameters=dict(operation.parameters) if operation is not None else {},
                inputs=(
                    _reference(
                        result,
                        analysis.source_stage,
                        analysis.source_lineage_id,
                        analysis.columns,
                    ),
                ),
                units=dict(analysis.units),
                excluded_source_row_ids=analysis.excluded_source_row_ids,
                diagnostics=analysis.diagnostics,
                randomness=operation.randomness if operation is not None else None,
            )
        )
    for figure in result.figures.figures:
        operation = planned.get(figure.spec.id)
        analysis_by_id = {
            item.analysis_id: item for item in result.analyses.results
        }
        dependencies = tuple(
            dict.fromkeys(
                item.analysis_id
                for item in figure.evidence.data_references
                if item.analysis_id is not None
            )
        )
        references = tuple(
            _reference(
                result,
                item.stage,
                item.lineage_id,
                (
                    analysis_by_id[item.analysis_id].columns
                    if item.analysis_id is not None
                    else item.columns
                ),
            )
            for item in figure.evidence.data_references
        )
        steps.append(
            StepProvenance(
                id=figure.spec.id,
                kind="figure",
                operation=figure.spec.kind,
                provider=operation.provider if operation is not None else "matplotlib",
                provider_version=(
                    operation.provider_version
                    if operation is not None
                    else metadata.version("matplotlib")
                ),
                parameters=figure.spec.model_dump(mode="json"),
                inputs=references,
                dependencies=dependencies,
                units=dict(figure.evidence.units),
                diagnostics=result.figures.diagnostics,
                randomness=operation.randomness if operation is not None else None,
            )
        )
    return tuple(steps)


def _plan_record(result: ScientificRunResult) -> dict[str, Any]:
    return {
        "stages": list(result.plan.stages),
        "outputs": result.plan.outputs.as_record(),
        "providers": [provider.as_record() for provider in result.plan.resolved.providers],
        "operations": [
            {
                "id": operation.id,
                "category": operation.category.value,
                "name": operation.name,
                "provider": operation.provider,
                "provider_version": operation.provider_version,
                "provider_api": operation.provider_api,
                "source_stage": operation.source_stage,
                "output_stage": operation.output_stage,
                "parameters": dict(operation.parameters),
                "randomness": (
                    None if operation.randomness is None else operation.randomness.as_record()
                ),
            }
            for operation in result.plan.operations
        ],
    }


def _validate_expected(
    artifacts: tuple[ArtifactRecord, ...], expected: tuple[ArtifactSpec, ...]
) -> None:
    if {item.id for item in artifacts} != {item.id for item in expected}:
        _fail(
            "MANIFEST_ARTIFACT_INVENTORY_MISMATCH",
            "Actual artifact IDs do not match the complete expected inventory.",
            "artifacts",
            "Generate every expected artifact exactly once.",
        )
    records = {item.id: item for item in artifacts}
    for spec in expected:
        record = records[spec.id]
        actual = record.model_dump(
            mode="json", exclude={"byte_size", "sha256"}, exclude_none=False
        )
        if actual != spec.model_dump(mode="json", exclude_none=False):
            _fail(
                "MANIFEST_ARTIFACT_SPEC_MISMATCH",
                "Hashed artifact metadata differs from its expected specification.",
                f"artifacts.{spec.id}",
                "Hash the exact bytes produced for the expected artifact spec.",
            )


def validate_manifest(
    manifest: Manifest,
    *,
    expected_specs: Sequence[ArtifactSpec] = (),
    artifact_payloads: Mapping[str, bytes] | None = None,
) -> None:
    steps = {step.id: step for step in manifest.steps}
    if len(steps) != len(manifest.steps):
        _fail(
            "MANIFEST_STEP_ID_DUPLICATE",
            "Manifest step IDs must be unique.",
            "steps",
            "Use stable globally unique recipe operation IDs.",
        )
    artifact_ids = {artifact.id for artifact in manifest.artifacts}
    artifact_paths = {artifact.path for artifact in manifest.artifacts}
    if len(artifact_ids) != len(manifest.artifacts):
        _fail(
            "MANIFEST_ARTIFACT_ID_DUPLICATE",
            "Artifact IDs must be unique.",
            "artifacts",
            "Use one controlled artifact ID per output.",
        )
    if len(artifact_paths) != len(manifest.artifacts):
        _fail(
            "MANIFEST_ARTIFACT_PATH_DUPLICATE",
            "Artifact paths must be unique.",
            "artifacts",
            "Use one controlled path per output.",
        )
    if "manifest.json" in artifact_paths:
        _fail(
            "MANIFEST_SELF_REFERENCE",
            "manifest.json must not inventory or hash-reference itself.",
            "artifacts",
            "Inventory only non-manifest artifacts.",
        )
    if expected_specs:
        _validate_expected(manifest.artifacts, tuple(expected_specs))
    if artifact_payloads is not None:
        if set(artifact_payloads) != artifact_paths:
            _fail(
                "MANIFEST_ARTIFACT_PAYLOAD_COVERAGE_MISMATCH",
                "Artifact payloads do not cover the exact manifest path inventory.",
                "artifacts",
                "Provide final bytes for every and only inventoried artifact path.",
            )
        for artifact in manifest.artifacts:
            content = artifact_payloads[artifact.path]
            if artifact.byte_size != len(content) or artifact.sha256 != hash_bytes(content):
                _fail(
                    "MANIFEST_ARTIFACT_BYTES_MISMATCH",
                    "Artifact size or SHA-256 does not match its final bytes.",
                    f"artifacts.{artifact.id}",
                    "Close and hash the exact final serialized bytes.",
                )

    source_facts = manifest.source.get("facts")
    recipe_hash = manifest.recipe.get("resolved_hash")
    if not isinstance(source_facts, Mapping) or source_facts.get("sha256") != (
        manifest.identity.raw_sha256
    ):
        _fail(
            "MANIFEST_SOURCE_HASH_MISMATCH",
            "Source facts do not match manifest raw identity.",
            "source.facts.sha256",
            "Use the exact fingerprinted source hash.",
        )
    if recipe_hash != manifest.identity.resolved_recipe_hash:
        _fail(
            "MANIFEST_RECIPE_HASH_MISMATCH",
            "Recipe facts do not match manifest resolved recipe identity.",
            "recipe.resolved_hash",
            "Use the exact resolved recipe hash.",
        )
    plan_providers = manifest.resolved_plan.get("providers")
    if plan_providers != [dict(provider) for provider in manifest.identity.providers]:
        _fail(
            "MANIFEST_PROVIDER_MISMATCH",
            "Resolved plan providers do not match run identity providers.",
            "identity.providers",
            "Use the exact ordered provider records from the resolved plan.",
        )

    published: dict[str, StageReference] = {}
    plan_operations = {
        item["id"]: item
        for item in manifest.resolved_plan.get("operations", [])
        if isinstance(item, Mapping) and isinstance(item.get("id"), str)
    }
    for step in manifest.steps:
        planned = plan_operations.get(step.id)
        if planned is not None and planned.get("randomness") != (
            None if step.randomness is None else step.randomness.as_record()
        ):
            _fail(
                "MANIFEST_RNG_RECORD_MISMATCH",
                "Step RNG record does not match its resolved plan.",
                f"steps.{step.id}.randomness",
                "Preserve the exact operation-scoped RNG derivation and run facts.",
            )
        for dependency in step.dependencies:
            if dependency not in steps:
                _fail(
                    "MANIFEST_STEP_DEPENDENCY_UNKNOWN",
                    "Step dependency is absent from the provenance graph.",
                    f"steps.{step.id}.dependencies",
                    "Reference the exact upstream analysis or operation ID.",
                )
        for reference in step.inputs:
            known = published.get(reference.stage)
            if known is None or known.lineage_id != reference.lineage_id:
                _fail(
                    "MANIFEST_STEP_STAGE_UNTRACEABLE",
                    "Step input does not reference a previously published stage lineage.",
                    f"steps.{step.id}.inputs",
                    "Reference the exact named input stage and lineage.",
                )
            if not set(reference.columns) <= set(known.columns):
                _fail(
                    "MANIFEST_STEP_COLUMN_UNTRACEABLE",
                    "Step input columns are absent from its named stage.",
                    f"steps.{step.id}.inputs",
                    "Reference exact columns published by the input stage.",
                )
            known_units = dict(known.units)
            if any(known_units.get(column) != unit for column, unit in reference.units):
                _fail(
                    "MANIFEST_STEP_UNIT_UNTRACEABLE",
                    "Step input units differ from its published stage units.",
                    f"steps.{step.id}.inputs",
                    "Use exact units from the named input stage.",
                )
        for reference in (*step.inputs, *step.outputs):
            if (
                reference.raw_sha256 != manifest.identity.raw_sha256
                or reference.resolved_recipe_hash != manifest.identity.resolved_recipe_hash
            ):
                _fail(
                    "MANIFEST_STEP_IDENTITY_MISMATCH",
                    "Step trace does not reach the manifest raw and resolved-recipe identity.",
                    f"steps.{step.id}",
                    "Use the run's exact raw and resolved recipe hashes.",
                )
        for reference in step.outputs:
            if reference.stage in published:
                _fail(
                    "MANIFEST_STAGE_DUPLICATE",
                    "A named stage is published more than once.",
                    f"steps.{step.id}.outputs",
                    "Publish every named stage exactly once.",
                )
            published[reference.stage] = reference

    for artifact in manifest.artifacts:
        if not _SHA256.fullmatch(artifact.sha256):
            _fail(
                "MANIFEST_ARTIFACT_HASH_INVALID",
                "Artifact SHA-256 is invalid.",
                f"artifacts.{artifact.id}.sha256",
                "Record the lowercase SHA-256 of final bytes.",
            )
        if artifact.generator_id not in steps and artifact.generating_step != "report":
            _fail(
                "MANIFEST_ARTIFACT_GENERATOR_UNKNOWN",
                "Artifact generating step is absent from the manifest.",
                f"artifacts.{artifact.id}.generator_id",
                "Reference one recorded source, transform, analysis, or figure step.",
            )
        if artifact.kind not in _SCIENTIFIC_KINDS:
            continue
        if artifact.equivalence is None or not artifact.source_references:
            _fail(
                "MANIFEST_ARTIFACT_POLICY_MISSING",
                "Scientific artifact lacks equivalence or source-reference evidence.",
                f"artifacts.{artifact.id}",
                "Attach exact logical policy and complete source references.",
            )
        step = steps.get(artifact.generator_id)
        if artifact.kind == "metrics" and artifact.generating_step == "report":
            step = None
        elif artifact.kind in {"metrics", "analysis_table"} and (
            step is None or step.kind != "analysis"
        ):
            _fail(
                "MANIFEST_ANALYSIS_TRACE_INVALID",
                "Metric/table artifact must be generated by an analysis step.",
                f"artifacts.{artifact.id}",
                "Reference the exact analysis ID.",
            )
        if artifact.kind == "figure" and (step is None or step.kind != "figure"):
            _fail(
                "MANIFEST_FIGURE_TRACE_INVALID",
                "Figure artifact must be generated by a figure step.",
                f"artifacts.{artifact.id}",
                "Reference the exact figure ID.",
            )
        for reference in artifact.source_references:
            known = published.get(reference.stage)
            if known is None or known.lineage_id != reference.lineage_id:
                _fail(
                    "MANIFEST_ARTIFACT_STAGE_UNTRACEABLE",
                    "Scientific artifact references an unknown stage lineage.",
                    f"artifacts.{artifact.id}.source_references",
                    "Trace the artifact through an exact published stage lineage.",
                )
            if not set(reference.columns) <= set(known.columns):
                _fail(
                    "MANIFEST_ARTIFACT_COLUMN_UNTRACEABLE",
                    "Scientific artifact references unknown stage columns.",
                    f"artifacts.{artifact.id}.source_references",
                    "Record exact source columns for the artifact.",
                )
            known_units = dict(known.units)
            if any(known_units.get(column) != unit for column, unit in reference.units):
                _fail(
                    "MANIFEST_ARTIFACT_UNIT_UNTRACEABLE",
                    "Scientific artifact source units differ from the named stage.",
                    f"artifacts.{artifact.id}.source_references",
                    "Record exact source units for the artifact.",
                )
            if (
                reference.raw_sha256 != manifest.identity.raw_sha256
                or reference.resolved_recipe_hash != manifest.identity.resolved_recipe_hash
            ):
                _fail(
                    "MANIFEST_ARTIFACT_IDENTITY_MISMATCH",
                    "Scientific artifact trace does not reach raw and recipe identity.",
                    f"artifacts.{artifact.id}.source_references",
                    "Use the run's raw and resolved recipe hashes.",
                )

    encoded = canonical_json_bytes(manifest.as_record())
    private_tokens = (Path.home().as_posix().encode(), Path.home().name.encode())
    if any(token and token in encoded for token in private_tokens):
        _fail(
            "MANIFEST_PRIVATE_PATH_LEAK",
            "Manifest contains a home path or username.",
            "manifest",
            "Record logical relative paths and sanitized environment facts only.",
        )


def build_manifest(
    result: ScientificRunResult,
    artifacts: Sequence[ArtifactRecord],
    expected_specs: Sequence[ArtifactSpec],
    *,
    environment: EnvironmentFacts | None = None,
    observed_utc: datetime | None = None,
) -> Manifest:
    """Build and validate one complete non-self-referential manifest."""

    providers = tuple(provider.as_record() for provider in result.plan.resolved.providers)
    identity = derive_run_identity(
        result.source_facts.sha256,
        result.submitted_recipe_hash,
        result.resolved_recipe_hash,
        providers,
    )
    manifest = Manifest(
        identity=identity,
        source={
            "facts": result.source_facts.as_record(),
            "parser": result.parser_facts.as_record(),
        },
        recipe={
            "submitted_hash": result.submitted_recipe_hash,
            "resolved_hash": result.resolved_recipe_hash,
        },
        environment=environment or EnvironmentFacts.capture(result),
        resolved_plan=_plan_record(result),
        steps=_steps(result),
        artifacts=tuple(artifacts),
        diagnostics=ordered_diagnostics(result.diagnostics),
        observed_utc=observed_utc or datetime.now(UTC),
    )
    validate_manifest(manifest, expected_specs=expected_specs)
    return manifest
