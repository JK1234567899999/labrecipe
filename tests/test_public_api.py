from __future__ import annotations

import hashlib
import os
import subprocess
import sys
from pathlib import Path

import pandas as pd
import pytest

import labrecipe
from labrecipe import (
    UnknownOperationError,
    inspect_source,
    load_recipe,
    plan_recipe,
    validate_recipe,
)

FIXTURES = Path(__file__).parent / "fixtures"
ROOT = Path(__file__).parents[1]


def test_clean_fixture_exposes_recipe_raw_parser_and_inspection_evidence() -> None:
    recipe_path = FIXTURES / "recipe-clean.yaml"
    source_bytes = (FIXTURES / "clean.csv").read_bytes()

    loaded = load_recipe(recipe_path)
    validated = validate_recipe(recipe_path)
    planned = plan_recipe(loaded)
    result = inspect_source(loaded)

    assert validated.resolved_hash == loaded.resolved_hash
    assert planned.recipe_hash == loaded.resolved_hash
    assert planned.operations == ()
    assert result.resolved_recipe_hash == planned.resolved_hash
    assert result.submitted_recipe_hash == loaded.submitted_hash
    assert result.canonical_recipe == planned.canonical_json
    assert '"delimiter":","' in result.canonical_recipe
    assert '"providers":[]' in result.canonical_recipe
    assert result.source_facts.sha256 == hashlib.sha256(source_bytes).hexdigest()
    assert result.source_facts.byte_size == len(source_bytes)
    assert result.parser_facts.delimiter == ","
    assert result.parser_facts.dtypes == {"sample": "string"}
    assert result.inspection.shape == (3, 3)
    assert result.frame["sample"].tolist() == ["001", "002", "003"]


def test_unknown_operation_fails_before_nonexistent_source_access(tmp_path: Path) -> None:
    recipe = b"""schema_version: 1
source:
  path: missing.csv
  format: csv
columns:
  - name: time
    role: axis
    unit: s
  - name: signal
    role: signal
    unit: V
transforms:
  - id: impossible
    operation: not_registered
    output_stage: processed
"""

    with pytest.raises(UnknownOperationError) as caught:
        inspect_source(recipe, recipe_directory=tmp_path)

    assert caught.value.diagnostics[0].location == "transforms.0.operation"
    assert not (tmp_path / "missing.csv").exists()


def test_dirty_source_remains_exact_and_inspected_frame_is_defensive() -> None:
    source_path = FIXTURES / "dirty.csv"
    before_bytes = source_path.read_bytes()
    before_mtime = source_path.stat().st_mtime_ns

    result = inspect_source(FIXTURES / "recipe-dirty.yaml")
    first = result.frame
    original = first.copy(deep=True)
    first.loc[0, "signal"] = 999

    assert source_path.read_bytes() == before_bytes
    assert source_path.stat().st_mtime_ns == before_mtime
    pd.testing.assert_frame_equal(result.frame, original)
    codes = {diagnostic.code for diagnostic in result.diagnostics}
    assert {"COLUMN_MISSING_VALUES", "COLUMN_NONFINITE_VALUES", "AXIS_DUPLICATE"} <= codes
    duplicate = next(item for item in result.diagnostics if item.code == "AXIS_DUPLICATE")
    assert duplicate.severity == "error"


def test_phase_one_public_names_are_exported() -> None:
    for name in (
        "InspectionResult",
        "load_recipe",
        "validate_recipe",
        "plan_recipe",
        "inspect_source",
    ):
        assert name in labrecipe.__all__
        assert getattr(labrecipe, name) is not None


def test_wheel_installs_and_exports_the_same_public_api(tmp_path: Path) -> None:
    wheelhouse = tmp_path / "wheelhouse"
    target = tmp_path / "installed"
    subprocess.run(
        [
            sys.executable,
            "-m",
            "build",
            "--wheel",
            "--no-isolation",
            "--outdir",
            str(wheelhouse),
        ],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
    )
    wheel = next(wheelhouse.glob("labrecipe-*.whl"))
    subprocess.run(
        [sys.executable, "-m", "pip", "install", "--no-deps", "--target", str(target), str(wheel)],
        cwd=tmp_path,
        check=True,
        capture_output=True,
        text=True,
    )
    environment = os.environ.copy()
    environment["PYTHONPATH"] = str(target)
    smoke = subprocess.run(
        [
            sys.executable,
            "-c",
            (
                "import labrecipe; "
                "assert all(hasattr(labrecipe, name) for name in "
                "('load_recipe','validate_recipe','plan_recipe','inspect_source')); "
                "print(labrecipe.__version__); print(labrecipe.__file__)"
            ),
        ],
        cwd=tmp_path,
        env=environment,
        check=True,
        capture_output=True,
        text=True,
    )
    lines = smoke.stdout.strip().splitlines()
    assert lines[0] == labrecipe.__version__
    assert str(target) in lines[1]
