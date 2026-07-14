from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from click.testing import CliRunner

from labrecipe import (
    Manifest,
    OperationCategory,
    default_registry,
    hash_bytes,
    run_recipe,
    validate_manifest,
)
from labrecipe.cli import main
from scripts.export_recipe_schema import schema_bytes

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
SCHEMA = ROOT / "src/labrecipe/resources/recipe.schema.json"
CLEAN_RECIPE = ROOT / "examples/clean_time_series/recipe.yaml"


def _closed_manifest(bundle: Path) -> Manifest:
    manifest = Manifest.model_validate_json((bundle / "manifest.json").read_bytes())
    payloads = {
        artifact.path: (bundle / artifact.path).read_bytes()
        for artifact in manifest.artifacts
    }
    validate_manifest(manifest, artifact_payloads=payloads)
    disk_paths = {
        path.relative_to(bundle).as_posix()
        for path in bundle.rglob("*")
        if path.is_file()
    }
    assert disk_paths == {
        "manifest.json",
        *(artifact.path for artifact in manifest.artifacts),
    }
    return manifest


def test_recipe_schema_is_deterministic_complete_and_drift_free() -> None:
    committed = SCHEMA.read_bytes()
    assert committed == schema_bytes()
    assert committed.endswith(b"\n") and not committed.endswith(b"\n\n")
    schema = json.loads(committed)
    assert set(schema["properties"]) == {
        "schema_version",
        "source",
        "columns",
        "validation",
        "transforms",
        "analyses",
        "figures",
        "outputs",
        "random_seed",
    }
    assert schema["additionalProperties"] is False
    subprocess.run(
        [sys.executable, str(ROOT / "scripts/export_recipe_schema.py"), "--check"],
        cwd=ROOT,
        check=True,
    )


def test_documentation_navigation_public_surface_and_method_registry_match() -> None:
    index = (DOCS / "index.md").read_text()
    expected_navigation = [
        "quickstart",
        "recipe-schema",
        "cli-api",
        "methods",
        "troubleshooting",
        "reproducibility",
    ]
    assert [item for item in expected_navigation if f"\n{item}\n" in index] == (
        expected_navigation
    )

    cli_api = (DOCS / "cli-api.md").read_text()
    for command in ("validate", "inspect", "plan", "explain", "run"):
        assert f"labrecipe {command}" in cli_api
    for status in (0, 2, 3, 4):
        assert f"| {status} |" in cli_api
    for function in (
        "load_recipe",
        "validate_recipe",
        "plan_recipe",
        "explain_recipe",
        "inspect_source",
        "transform_source",
        "analyze_source",
        "run_recipe",
    ):
        assert function in cli_api

    methods = (DOCS / "methods.md").read_text()
    registry = default_registry()
    for category in OperationCategory:
        for operation in registry.available_names(category):
            assert operation in methods
    for required in (
        "sampling",
        "missing",
        "group",
        "candidate_not_conclusion",
        "References",
    ):
        assert required in methods

    troubleshooting = (DOCS / "troubleshooting.md").read_text()
    for code in (
        "RECIPE_SCHEMA_INVALID",
        "SOURCE_PARSE_FAILED",
        "UNIT_INCOMPATIBLE",
        "COLUMN_MISSING_VALUES",
        "AXIS_IRREGULAR_SAMPLING",
        "SOURCE_PROVIDER_UNAVAILABLE",
        "ARTIFACT_TARGET_EXISTS",
        "ARTIFACT_DISK_INVENTORY_MISMATCH",
    ):
        assert code in troubleshooting

    reproducibility = (DOCS / "reproducibility.md").read_text()
    for level in (
        "Exact logical equivalence",
        "Artifact-specific numerical equivalence",
        "Environment-specific rendered bytes",
    ):
        assert level in reproducibility
    assert "has no command named labrecipe verify" in reproducibility


def test_documented_cli_and_python_quickstarts_publish_trace_valid_bundles(
    tmp_path: Path,
) -> None:
    runner = CliRunner()
    for command in ("validate", "inspect", "plan", "explain"):
        invocation = runner.invoke(main, [command, str(CLEAN_RECIPE), "--format", "json"])
        assert invocation.exit_code == 0, invocation.output

    cli_bundle = tmp_path / "clean-cli"
    invocation = runner.invoke(
        main,
        [
            "run",
            str(CLEAN_RECIPE),
            "--output",
            str(cli_bundle),
            "--format",
            "json",
        ],
    )
    assert invocation.exit_code == 0, invocation.output
    cli_manifest = _closed_manifest(cli_bundle)
    assert json.loads(invocation.output)["run_id"] == cli_manifest.identity.run_id

    api_bundle = tmp_path / "clean-api"
    result = run_recipe(CLEAN_RECIPE, api_bundle)
    api_manifest = _closed_manifest(api_bundle)
    assert result.manifest_sha256 == hash_bytes((api_bundle / "manifest.json").read_bytes())
    assert result.manifest.identity.run_id == api_manifest.identity.run_id
    assert api_manifest.identity.run_id == cli_manifest.identity.run_id
