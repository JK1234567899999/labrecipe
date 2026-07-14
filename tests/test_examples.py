from __future__ import annotations

import json
from pathlib import Path

import pytest
from click.testing import CliRunner
from example_assertions import (
    EXAMPLES,
    assert_api_cli_equivalent,
    assert_example_bundle,
    load_expected,
    source_path,
)

from labrecipe import RecipeValidationError, plan_recipe, run_recipe
from labrecipe.cli import main

CORE_EXAMPLES = ("clean_time_series", "dirty_time_series", "grouped_sweep")


def source_state(example_id: str) -> tuple[bytes, int]:
    source = source_path(example_id)
    return source.read_bytes(), source.stat().st_mtime_ns


def assert_source_unchanged(example_id: str, before: tuple[bytes, int]) -> None:
    source = source_path(example_id)
    assert (source.read_bytes(), source.stat().st_mtime_ns) == before


def assert_no_staging_debris(root: Path) -> None:
    assert not list(root.glob(".*.labrecipe-staging-*"))


@pytest.mark.parametrize("example_id", CORE_EXAMPLES)
def test_core_examples_execute_through_api_and_cli(
    example_id: str, tmp_path: Path
) -> None:
    recipe = EXAMPLES / example_id / "recipe.yaml"
    before = source_state(example_id)
    api_target = tmp_path / f"{example_id}-api"
    cli_target = tmp_path / f"{example_id}-cli"

    api_result = run_recipe(recipe, api_target)
    api_manifest = assert_example_bundle(example_id, api_target)
    invocation = CliRunner().invoke(
        main,
        ["run", str(recipe), "--output", str(cli_target), "--format", "json"],
    )
    assert invocation.exit_code == 0, invocation.output
    assert json.loads(invocation.output)["run_id"] == api_result.manifest.identity.run_id
    cli_manifest = assert_example_bundle(example_id, cli_target)

    assert_api_cli_equivalent(api_manifest, cli_manifest)
    assert_source_unchanged(example_id, before)
    assert_no_staging_debris(tmp_path)


@pytest.mark.excel
def test_bounded_xlsx_example_executes_through_public_api(tmp_path: Path) -> None:
    example_id = "xlsx_named_range"
    recipe = EXAMPLES / example_id / "recipe.yaml"
    before = source_state(example_id)

    run_recipe(recipe, tmp_path / "xlsx-api")
    assert_example_bundle(example_id, tmp_path / "xlsx-api")

    assert_source_unchanged(example_id, before)
    assert_no_staging_debris(tmp_path)


def test_xlsx_missing_extra_fails_in_plan_before_source_access(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    example_id = "xlsx_named_range"
    recipe = EXAMPLES / example_id / "recipe.yaml"
    before = source_state(example_id)
    original_find_spec = __import__("importlib.util", fromlist=["find_spec"]).find_spec

    def missing_openpyxl(name: str, package: str | None = None):
        if name == "openpyxl":
            return None
        return original_find_spec(name, package)

    monkeypatch.setattr("labrecipe.plan.importlib.util.find_spec", missing_openpyxl)
    with pytest.raises(RecipeValidationError) as caught:
        plan_recipe(recipe)

    diagnostic = caught.value.diagnostics[0]
    assert diagnostic.code == "SOURCE_PROVIDER_UNAVAILABLE"
    assert diagnostic.hint == "Install the provider with `pip install labrecipe[excel]`."
    assert_source_unchanged(example_id, before)
    assert not tmp_path.exists() or not any(tmp_path.iterdir())
    assert_no_staging_debris(tmp_path)
    assert load_expected(example_id)["parser"]["engine"] == "openpyxl"
