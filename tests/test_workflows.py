from __future__ import annotations

import itertools
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
CI_PATH = ROOT / ".github/workflows/ci.yml"
RELEASE_PATH = ROOT / ".github/workflows/release.yml"
PINNED_ACTION = re.compile(
    r"^\s*-?\s*uses:\s+[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+@([0-9a-f]{40})\s+#\s+v\S+",
    re.MULTILINE,
)


def _workflow(path: Path) -> dict[str, Any]:
    loaded = yaml.load(path.read_text(), Loader=yaml.BaseLoader)
    assert isinstance(loaded, dict)
    return loaded


def _steps(job: dict[str, Any]) -> list[dict[str, Any]]:
    steps = job["steps"]
    assert isinstance(steps, list)
    return steps


def _run_commands(job: dict[str, Any]) -> str:
    return "\n".join(str(step["run"]) for step in _steps(job) if "run" in step)


def test_ci_has_exact_least_privilege_eighteen_job_matrix() -> None:
    workflow = _workflow(CI_PATH)
    assert set(workflow["on"]) == {"push", "pull_request"}
    assert workflow["permissions"] == {"contents": "read"}
    assert set(workflow["jobs"]) == {"quality", "compatibility"}
    compatibility = workflow["jobs"]["compatibility"]
    matrix = compatibility["strategy"]["matrix"]
    assert set(matrix) == {"os", "python", "mode"}
    assert matrix["os"] == ["ubuntu-latest", "macos-latest", "windows-latest"]
    assert matrix["python"] == ["3.12", "3.13", "3.14"]
    assert matrix["mode"] == ["core", "excel"]
    combinations = set(itertools.product(matrix["os"], matrix["python"], matrix["mode"]))
    assert len(combinations) == 18
    assert "exclude" not in matrix and "include" not in matrix
    assert compatibility["runs-on"] == "${{ matrix.os }}"
    assert "id-token" not in CI_PATH.read_text()


def test_ci_uses_frozen_lock_without_installing_source_and_smokes_exact_wheel() -> None:
    workflow = _workflow(CI_PATH)
    quality_commands = _run_commands(workflow["jobs"]["quality"])
    for command in (
        "uv sync --frozen --no-install-project --all-groups --extra excel",
        "ruff format --check .",
        "ruff check src tests scripts",
        "mypy",
        "pytest -W error -q",
        "sphinx-build -E -W --keep-going",
        "python -m build",
        "twine check dist/*",
    ):
        assert command in quality_commands

    compatibility_commands = _run_commands(workflow["jobs"]["compatibility"])
    assert "uv sync --frozen --no-install-project" in compatibility_commands
    assert "python -m build --wheel --no-isolation --outdir wheelhouse" in (compatibility_commands)
    assert "scripts/smoke_built_wheel.py" in compatibility_commands
    assert "--wheel wheelhouse/labrecipe-0.1.1-py3-none-any.whl" in (compatibility_commands)
    assert "--mode ${{ matrix.mode }}" in compatibility_commands
    assert "pip install -e" not in CI_PATH.read_text()
    assert "PYTHONPATH=src" not in CI_PATH.read_text()

    smoke = (ROOT / "scripts/smoke_built_wheel.py").read_text()
    for evidence in (
        "TemporaryDirectory",
        "EnvBuilder(with_pip=False, clear=True)",
        'child_env.pop("PYTHONPATH", None)',
        '"--python"',
        "str(python)",
        "shutil.copytree",
        "CORE_EXAMPLES",
        "SOURCE_PROVIDER_UNAVAILABLE",
        "pip install labrecipe[excel]",
        "_verify_bundle",
        "cwd=root",
    ):
        assert evidence in smoke


def test_ci_actions_are_immutable_pins_and_dependabot_is_review_only() -> None:
    text = CI_PATH.read_text()
    uses_lines = [line for line in text.splitlines() if "uses:" in line]
    assert len(PINNED_ACTION.findall(text)) == len(uses_lines)
    assert all("@" in line and "# v" in line for line in uses_lines)
    assert "secrets." not in text
    assert "write" not in str(_workflow(CI_PATH)["permissions"])

    dependabot = _workflow(ROOT / ".github/dependabot.yml")
    assert dependabot["version"] == "2"
    updates = dependabot["updates"]
    assert {entry["package-ecosystem"] for entry in updates} == {
        "pip",
        "github-actions",
    }
    assert all(entry["schedule"]["interval"] == "monthly" for entry in updates)


def test_release_is_tag_gated_and_requires_project_citation_version_match() -> None:
    workflow = _workflow(RELEASE_PATH)
    assert set(workflow["on"]) == {"push"}
    assert workflow["on"]["push"] == {"tags": ["v*.*.*"]}
    assert workflow["permissions"] == {"contents": "read"}

    build = workflow["jobs"]["build"]
    commands = _run_commands(build)
    assert "RELEASE_TAG" in commands
    assert "pyproject.toml" in commands
    assert "CITATION.cff" in commands
    assert 'f"v{version}"' in commands
    assert "citation_version == version" in commands
    for required in (
        "pytest -W error -q",
        "sphinx-build -E -W --keep-going",
        "python -m build --no-isolation",
        "twine check dist/*",
        "pytest tests/test_distribution.py",
        "--mode core",
        "--mode excel",
        "sha256sum",
    ):
        assert required in commands


def test_release_hands_exact_hashed_artifacts_to_oidc_publish_without_rebuild() -> None:
    workflow = _workflow(RELEASE_PATH)
    build = workflow["jobs"]["build"]
    publish = workflow["jobs"]["publish"]
    assert publish["needs"] == "build"
    assert publish["environment"]["name"] == "pypi"
    assert publish["permissions"] == {"contents": "read", "id-token": "write"}
    assert "permissions" not in build or "id-token" not in build["permissions"]

    build_steps = _steps(build)
    publish_steps = _steps(publish)
    uploaded = next(
        step
        for step in build_steps
        if str(step.get("uses", "")).startswith("actions/upload-artifact@")
    )
    downloaded = next(
        step
        for step in publish_steps
        if str(step.get("uses", "")).startswith("actions/download-artifact@")
    )
    assert uploaded["with"]["name"] == downloaded["with"]["name"]
    upload_paths = set(str(uploaded["with"]["path"]).splitlines())
    assert upload_paths == {
        "dist/labrecipe-0.1.1-py3-none-any.whl",
        "dist/labrecipe-0.1.1.tar.gz",
        "dist/SHA256SUMS",
    }
    assert "sha256sum -c SHA256SUMS" in _run_commands(publish)

    publish_uses = [str(step["uses"]) for step in publish_steps if "uses" in step]
    assert not any(value.startswith("actions/checkout@") for value in publish_uses)
    publishers = [
        step
        for step in publish_steps
        if str(step.get("uses", "")).startswith("pypa/gh-action-pypi-publish@")
    ]
    assert len(publishers) == 1
    assert publishers[0]["with"]["attestations"] == "true"
    assert publishers[0]["with"]["packages-dir"] == "dist/"
    assert "python -m build" not in _run_commands(publish)

    release_text = RELEASE_PATH.read_text()
    assert re.search(r"pypi_token|password|secrets\.", release_text, re.IGNORECASE) is None
    assert "pypa/gh-action-pypi-publish" not in CI_PATH.read_text()


def test_release_actions_are_immutable_pins() -> None:
    text = RELEASE_PATH.read_text()
    uses_lines = [line for line in text.splitlines() if "uses:" in line]
    assert len(PINNED_ACTION.findall(text)) == len(uses_lines)
    assert all("@" in line and "# v" in line for line in uses_lines)


def test_release_checklist_covers_setup_preflight_publish_and_incidents() -> None:
    checklist = (ROOT / "RELEASING.md").read_text()
    for required in (
        "Ordinary tests and pull requests never publish",
        "package name",
        "repository name",
        "trademark",
        "Trusted Publisher",
        "protected `pypi` environment",
        "18 compatibility combinations",
        "CHANGELOG.md",
        "CITATION.cff",
        "signed, protected tag",
        "SHA256SUMS",
        "attestations",
        "labrecipe[excel]",
        "yank",
        "SECURITY.md",
    ):
        assert required in checklist


def test_uv_lock_is_current_and_universal(tmp_path: Path) -> None:
    lock = (ROOT / "uv.lock").read_text()
    assert "version = 1" in lock
    assert 'requires-python = ">=3.12"' in lock
    uv = ROOT / ".venv/bin/uv"
    if not uv.exists():
        pytest.skip("the repository uv executable is not installed")
    env = os.environ.copy()
    env["UV_CACHE_DIR"] = str(tmp_path / "uv-cache")
    env["UV_PYTHON_INSTALL_DIR"] = str(tmp_path / "uv-python")
    subprocess.run(
        [
            str(uv),
            "lock",
            "--check",
            "--offline",
            "--python",
            sys.executable,
        ],
        cwd=ROOT,
        env=env,
        check=True,
    )
