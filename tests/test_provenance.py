from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
import yaml

from labrecipe import analyze_source
from labrecipe.diagnostics import Diagnostic, DiagnosticSeverity
from labrecipe.errors import SerializationError
from labrecipe.provenance import (
    ArtifactRecord,
    ArtifactSpec,
    EnvironmentFacts,
    build_manifest,
    derive_run_identity,
    stage_reference,
    validate_manifest,
)
from labrecipe.recipe.models import NumericTolerance
from labrecipe.serialization import EquivalencePolicy, canonical_json_bytes


def scientific_result(tmp_path: Path):
    (tmp_path / "data.csv").write_text(
        "time,signal\n0,0\n1,1\n2,2\n3,3\n", encoding="utf-8"
    )
    recipe = {
        "schema_version": 1,
        "source": {"path": "data.csv", "format": "csv"},
        "columns": [
            {"name": "time", "role": "axis", "unit": "s"},
            {"name": "signal", "role": "signal", "unit": "V"},
        ],
        "analyses": [
            {
                "id": "dist",
                "operation": "distribution",
                "stage": "raw",
                "parameters": {
                    "variables": ["signal"],
                    "missing_policy": "error",
                    "bins": None,
                    "bin_edges": [0.0, 1.0, 2.0, 3.0, 4.0],
                },
            }
        ],
        "figures": [
            {
                "id": "dist_plot",
                "operation": "distribution",
                "stage": "raw",
                "analyses": ["dist"],
                "parameters": {
                    "source_stages": ["raw"],
                    "x_column": "left_edge",
                    "y_columns": ["count"],
                    "group_columns": [],
                    "replicate_columns": [],
                    "width_inches": 5.0,
                    "height_inches": 3.0,
                    "dpi": 100,
                    "formats": ["png"],
                    "title": None,
                    "x_label": None,
                    "y_label": None,
                    "x_limits": None,
                    "y_limits": None,
                    "style": "labrecipe",
                    "analysis_id": "dist",
                    "table_id": "distribution_bins",
                },
            }
        ],
    }
    return analyze_source(
        yaml.safe_dump(recipe, sort_keys=False).encode(), recipe_directory=tmp_path
    )


def artifact_inventory(result):
    raw = result.transforms.stages["raw"]
    raw_reference = stage_reference(result, "raw", ("time", "signal"))
    signal_reference = stage_reference(result, "raw", ("signal",))
    policies = {
        "raw": EquivalencePolicy(
            artifact_id="stage:raw",
            numeric_tolerances={
                "time": NumericTolerance(),
                "signal": NumericTolerance(),
            },
        ),
        "signal": EquivalencePolicy(
            artifact_id="analysis:dist",
            numeric_tolerances={"signal": NumericTolerance()},
        ),
        "figure": EquivalencePolicy(
            artifact_id="figure:dist_plot",
            numeric_tolerances={},
        ),
    }
    specs = (
        ArtifactSpec(
            id="recipe.source",
            path="recipe.source.yaml",
            kind="recipe_source",
            media_type="application/yaml",
            generating_step="report",
            generator_id="recipe",
        ),
        ArtifactSpec(
            id="stage.raw",
            path="data/stages/raw.csv",
            kind="stage_data",
            media_type="text/csv",
            generating_step="source",
            generator_id="source",
            stage="raw",
            lineage_id=raw.lineage_id,
            columns=("time", "signal"),
            equivalence=policies["raw"],
            source_references=(raw_reference,),
        ),
        ArtifactSpec(
            id="metrics.dist",
            path="tables/metrics.csv",
            kind="metrics",
            media_type="text/csv",
            generating_step="analysis",
            generator_id="dist",
            stage="raw",
            lineage_id=raw.lineage_id,
            columns=("signal",),
            equivalence=policies["signal"],
            source_references=(signal_reference,),
        ),
        ArtifactSpec(
            id="table.dist",
            path="tables/dist--distribution_bins.csv",
            kind="analysis_table",
            media_type="text/csv",
            generating_step="analysis",
            generator_id="dist",
            stage="raw",
            lineage_id=raw.lineage_id,
            columns=("signal",),
            equivalence=policies["signal"],
            source_references=(signal_reference,),
        ),
        ArtifactSpec(
            id="figure.dist_plot",
            path="figures/dist_plot.png",
            kind="figure",
            media_type="image/png",
            generating_step="figure",
            generator_id="dist_plot",
            stage="raw",
            lineage_id=raw.lineage_id,
            columns=("signal",),
            equivalence=policies["figure"],
            source_references=(signal_reference,),
        ),
    )
    payloads = {
        "recipe.source.yaml": result.submitted_recipe_bytes,
        "data/stages/raw.csv": b"time,signal\n0,0\n",
        "tables/metrics.csv": b"metric,value\ncount,4\n",
        "tables/dist--distribution_bins.csv": b"left,right,count\n0,1,1\n",
        "figures/dist_plot.png": result.figures.figures[0].assets[0].data,
    }
    records = tuple(ArtifactRecord.from_bytes(spec, payloads[spec.path]) for spec in specs)
    return specs, records, payloads


def complete_manifest(tmp_path: Path):
    result = scientific_result(tmp_path)
    specs, records, payloads = artifact_inventory(result)
    manifest = build_manifest(
        result,
        records,
        specs,
        observed_utc=datetime(2026, 7, 14, 10, 0, tzinfo=UTC),
    )
    return result, specs, records, payloads, manifest


def test_full_manifest_is_complete_ordered_traceable_and_non_self_referential(
    tmp_path: Path,
) -> None:
    result, specs, _, payloads, manifest = complete_manifest(tmp_path)

    assert manifest.manifest_version == 1
    assert manifest.status == "complete"
    assert len(manifest.identity.run_id) == 64
    assert [step.id for step in manifest.steps] == ["source", "dist", "dist_plot"]
    assert [artifact.path for artifact in manifest.artifacts] == [spec.path for spec in specs]
    assert "manifest.json" not in {artifact.path for artifact in manifest.artifacts}
    figure_step = next(step for step in manifest.steps if step.id == "dist_plot")
    assert figure_step.dependencies == ("dist",)
    for artifact in manifest.artifacts[1:]:
        reference = artifact.source_references[0]
        assert reference.raw_sha256 == result.source_facts.sha256
        assert reference.resolved_recipe_hash == result.resolved_recipe_hash
        assert reference.stage == "raw"
        assert reference.lineage_id == result.transforms.stages["raw"].lineage_id
    validate_manifest(manifest, expected_specs=specs, artifact_payloads=payloads)


def test_run_identity_excludes_observation_and_mapping_order_but_tracks_provider_recipe(
    tmp_path: Path,
) -> None:
    _, _, _, _, manifest = complete_manifest(tmp_path)
    later = manifest.model_copy(update={"observed_utc": manifest.observed_utc + timedelta(days=1)})
    assert later.identity.run_id == manifest.identity.run_id

    providers = manifest.identity.providers
    reordered_keys = tuple(dict(reversed(tuple(item.items()))) for item in providers)
    same = derive_run_identity(
        manifest.identity.raw_sha256,
        manifest.identity.submitted_recipe_hash,
        manifest.identity.resolved_recipe_hash,
        reordered_keys,
        labrecipe_version=manifest.identity.labrecipe_version,
    )
    assert same.run_id == manifest.identity.run_id
    changed_provider = [dict(item) for item in providers]
    changed_provider[0]["version"] = "999"
    changed = derive_run_identity(
        manifest.identity.raw_sha256,
        manifest.identity.submitted_recipe_hash,
        manifest.identity.resolved_recipe_hash,
        changed_provider,
        labrecipe_version=manifest.identity.labrecipe_version,
    )
    assert changed.run_id != manifest.identity.run_id
    changed_recipe = derive_run_identity(
        manifest.identity.raw_sha256,
        manifest.identity.submitted_recipe_hash,
        "f" * 64,
        providers,
        labrecipe_version=manifest.identity.labrecipe_version,
    )
    assert changed_recipe.run_id != manifest.identity.run_id


def test_manifest_bytes_contain_no_absolute_home_temp_or_username(tmp_path: Path) -> None:
    _, _, _, _, manifest = complete_manifest(tmp_path)
    encoded = canonical_json_bytes(manifest.as_record())

    assert str(tmp_path).encode() not in encoded
    assert str(Path.home()).encode() not in encoded
    assert Path.home().name.encode() not in encoded


@pytest.mark.parametrize(
    ("mutation", "code"),
    [
        ("raw_hash", "MANIFEST_ARTIFACT_IDENTITY_MISMATCH"),
        ("recipe_hash", "MANIFEST_ARTIFACT_IDENTITY_MISMATCH"),
        ("lineage", "MANIFEST_ARTIFACT_STAGE_UNTRACEABLE"),
        ("column", "MANIFEST_ARTIFACT_COLUMN_UNTRACEABLE"),
        ("unit", "MANIFEST_ARTIFACT_UNIT_UNTRACEABLE"),
        ("policy", "MANIFEST_ARTIFACT_POLICY_MISSING"),
        ("provider", "MANIFEST_PROVIDER_MISMATCH"),
    ],
)
def test_trace_corruption_fails_at_specific_location(
    tmp_path: Path, mutation: str, code: str
) -> None:
    _, _, _, _, manifest = complete_manifest(tmp_path)
    artifact = manifest.artifacts[1]
    reference = artifact.source_references[0]
    if mutation == "raw_hash":
        reference = reference.model_copy(update={"raw_sha256": "0" * 64})
    elif mutation == "recipe_hash":
        reference = reference.model_copy(update={"resolved_recipe_hash": "0" * 64})
    elif mutation == "lineage":
        reference = reference.model_copy(update={"lineage_id": "wrong"})
    elif mutation == "column":
        reference = reference.model_copy(
            update={"columns": ("absent",), "units": (("absent", "V"),)}
        )
    elif mutation == "unit":
        reference = reference.model_copy(update={"units": (("time", "ms"), ("signal", "V"))})
    if mutation in {"raw_hash", "recipe_hash", "lineage", "column", "unit"}:
        artifact = artifact.model_copy(update={"source_references": (reference,)})
        artifacts = (manifest.artifacts[0], artifact, *manifest.artifacts[2:])
        corrupted = manifest.model_copy(update={"artifacts": artifacts})
    elif mutation == "policy":
        artifact = artifact.model_copy(update={"equivalence": None})
        corrupted = manifest.model_copy(
            update={"artifacts": (manifest.artifacts[0], artifact, *manifest.artifacts[2:])}
        )
    else:
        identity = manifest.identity.model_copy(
            update={"providers": manifest.identity.providers[1:]}
        )
        corrupted = manifest.model_copy(update={"identity": identity})

    with pytest.raises(SerializationError) as caught:
        validate_manifest(corrupted)
    assert caught.value.diagnostics[0].code == code


def test_expected_path_and_final_hash_size_corruption_fail(tmp_path: Path) -> None:
    _, specs, _, payloads, manifest = complete_manifest(tmp_path)
    wrong_spec = specs[0].model_copy(update={"path": "wrong.yaml"})
    with pytest.raises(SerializationError) as wrong_path:
        validate_manifest(manifest, expected_specs=(wrong_spec, *specs[1:]))
    assert wrong_path.value.diagnostics[0].code == "MANIFEST_ARTIFACT_SPEC_MISMATCH"

    artifact = manifest.artifacts[1].model_copy(update={"byte_size": 999})
    corrupted = manifest.model_copy(
        update={"artifacts": (manifest.artifacts[0], artifact, *manifest.artifacts[2:])}
    )
    with pytest.raises(SerializationError) as wrong_bytes:
        validate_manifest(corrupted, artifact_payloads=payloads)
    assert wrong_bytes.value.diagnostics[0].code == "MANIFEST_ARTIFACT_BYTES_MISMATCH"


def test_environment_facts_are_sanitized_and_stable_shape(tmp_path: Path) -> None:
    result = scientific_result(tmp_path)
    facts = EnvironmentFacts.capture(result)

    assert facts.python_version
    assert facts.labrecipe_version
    assert facts.os and facts.architecture
    assert all(not value.startswith("/") for _, value in (*facts.providers, *facts.renderer))


def test_nested_diagnostic_details_serialize_as_canonical_json() -> None:
    diagnostic = Diagnostic(
        code="NESTED_EVIDENCE",
        severity=DiagnosticSeverity.WARNING,
        stage="inspect",
        message="Nested source evidence remains serializable.",
        count=1,
        details={"group": {"device": "D1"}, "rows": [1, 2]},
    )

    assert canonical_json_bytes(diagnostic) == (
        b'{"code":"NESTED_EVIDENCE","count":1,"details":{"group":{"device":"D1"},'
        b'"rows":[1,2]},"hint":null,"location":null,"message":"Nested source evidence '
        b'remains serializable.","severity":"warning","stage":"inspect"}\n'
    )
