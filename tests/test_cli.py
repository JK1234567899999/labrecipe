from __future__ import annotations

import json
from pathlib import Path

import pytest
from click.testing import CliRunner
from test_engine_modes import SOURCE

import labrecipe.cli as cli
from labrecipe.cli import main
from labrecipe.diagnostics import Diagnostic, DiagnosticSeverity
from labrecipe.errors import (
    InventoryError,
    RecipeValidationError,
    SerializationError,
    SourceNotFoundError,
)


def complete_files(tmp_path: Path) -> Path:
    (tmp_path / "experiment.csv").write_bytes(SOURCE)
    recipe = tmp_path / "recipe.yaml"
    recipe.write_bytes(
        (Path(__file__).parent / "fixtures/recipe-complete.yaml").read_bytes()
    )
    return recipe


def failure(error_type, code: str):
    return error_type(
        diagnostics=(
            Diagnostic(
                code=code,
                severity=DiagnosticSeverity.ERROR,
                stage="test",
                message="injected failure",
                location="test.location",
                count=1,
                details={},
                hint="fix the injected failure",
            ),
        )
    )


def test_help_lists_all_noninteractive_commands_and_run_requires_output() -> None:
    runner = CliRunner()
    result = runner.invoke(main, ["--help"])
    assert result.exit_code == 0
    for command in ("validate", "inspect", "plan", "explain", "run"):
        assert command in result.output

    missing = runner.invoke(main, ["run", "recipe.yaml"])
    assert missing.exit_code == 2
    assert "--output" in missing.output


def test_plan_and_explain_json_are_exact_and_dry_modes_write_nothing(
    tmp_path: Path,
) -> None:
    recipe = complete_files(tmp_path)
    source = tmp_path / "experiment.csv"
    source.unlink()
    runner = CliRunner()

    validate = runner.invoke(main, ["validate", str(recipe), "--format", "json"])
    plan = runner.invoke(main, ["plan", str(recipe), "--format", "json"])
    explain = runner.invoke(main, ["explain", str(recipe), "--format", "json"])
    assert validate.exit_code == plan.exit_code == explain.exit_code == 0
    assert json.loads(plan.output) == json.loads(explain.output)
    assert not source.exists()
    assert not (tmp_path / "recipe-default-output").exists()

    source.write_bytes(SOURCE)
    inspected = runner.invoke(main, ["inspect", str(recipe), "--format", "json"])
    assert inspected.exit_code == 0
    assert json.loads(inspected.output)["inspection"]["shape"] == [6, 2]
    assert not (tmp_path / "recipe-default-output").exists()


@pytest.mark.parametrize(
    ("command", "attribute", "error", "expected"),
    [
        (
            ["validate", "recipe.yaml", "--format", "json"],
            "validate_recipe",
            failure(RecipeValidationError, "RECIPE_SCHEMA_INVALID"),
            2,
        ),
        (
            ["inspect", "recipe.yaml", "--format", "json"],
            "inspect_source",
            failure(SourceNotFoundError, "SOURCE_NOT_FOUND"),
            3,
        ),
        (
            ["run", "recipe.yaml", "--output", "out", "--format", "json"],
            "run_recipe",
            failure(SerializationError, "SERIALIZATION_JSON_INVALID"),
            4,
        ),
        (
            ["run", "recipe.yaml", "--output", "out", "--format", "json"],
            "run_recipe",
            failure(InventoryError, "ARTIFACT_PATH_COLLISION"),
            4,
        ),
    ],
)
def test_expected_failures_have_stable_exit_classes_without_tracebacks(
    monkeypatch: pytest.MonkeyPatch,
    command: list[str],
    attribute: str,
    error: Exception,
    expected: int,
) -> None:
    calls = 0

    def fail_once(*_args, **_kwargs):
        nonlocal calls
        calls += 1
        raise error

    monkeypatch.setattr(cli, attribute, fail_once)
    result = CliRunner().invoke(main, command)
    assert result.exit_code == expected
    assert calls == 1
    record = json.loads(result.stderr)
    assert record["status"] == "error"
    assert record["diagnostics"][0]["code"]
    assert "Traceback" not in result.output
    assert "Traceback" not in result.stderr


def test_run_json_and_text_report_identity_output_and_diagnostics(tmp_path: Path) -> None:
    recipe = complete_files(tmp_path)
    runner = CliRunner()
    first_target = tmp_path / "json-run"
    first = runner.invoke(
        main,
        ["run", str(recipe), "--output", str(first_target), "--format", "json"],
    )
    assert first.exit_code == 0, first.output
    record = json.loads(first.output)
    assert len(record["run_id"]) == 64
    assert record["output"] == first_target.as_posix()
    assert record["status"] == "complete"

    second_target = tmp_path / "text-run"
    second = runner.invoke(
        main,
        ["run", str(recipe), "--output", str(second_target), "--format", "text"],
    )
    assert second.exit_code == 0
    assert "Run:" in second.output
    assert f"Output: {second_target}" in second.output
    assert "Diagnostics:" in second.output


def test_existing_target_exits_four_and_is_unchanged(tmp_path: Path) -> None:
    recipe = complete_files(tmp_path)
    target = tmp_path / "existing"
    target.mkdir()
    sentinel = target / "sentinel"
    sentinel.write_bytes(b"keep")
    result = CliRunner().invoke(
        main,
        ["run", str(recipe), "--output", str(target), "--format", "json"],
    )
    assert result.exit_code == 4
    assert sentinel.read_bytes() == b"keep"
    assert not list(tmp_path.glob(".existing.labrecipe-staging-*"))
