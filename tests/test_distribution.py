from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import sysconfig
import tarfile
import tempfile
import venv
import zipfile
from collections.abc import Iterator
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def built_distributions(tmp_path_factory: pytest.TempPathFactory) -> Iterator[tuple[Path, Path]]:
    output = tmp_path_factory.mktemp("distribution") / "dist"
    subprocess.run(
        [
            sys.executable,
            "-m",
            "build",
            "--no-isolation",
            "--outdir",
            str(output),
        ],
        cwd=ROOT,
        check=True,
    )
    wheels = list(output.glob("*.whl"))
    sdists = list(output.glob("*.tar.gz"))
    assert len(wheels) == len(sdists) == 1
    yield wheels[0], sdists[0]


@pytest.fixture
def isolated_root() -> Iterator[Path]:
    # The bundled macOS test interpreter aborts when a venv executable path is
    # unusually long. A short system temporary path also mirrors the smoke
    # helper's real-world location outside the checkout.
    parent = "/private/tmp" if sys.platform == "darwin" else None
    with tempfile.TemporaryDirectory(prefix="lr-dist-", dir=parent) as temporary:
        yield Path(temporary).resolve()


def test_distribution_metadata_and_inventories(
    built_distributions: tuple[Path, Path],
) -> None:
    wheel, sdist = built_distributions
    assert wheel.name == "labrecipe-0.1.1-py3-none-any.whl"
    assert sdist.name == "labrecipe-0.1.1.tar.gz"
    with zipfile.ZipFile(wheel) as archive:
        wheel_names = set(archive.namelist())
        metadata_name = next(name for name in wheel_names if name.endswith(".dist-info/METADATA"))
        metadata = archive.read(metadata_name).decode()
    assert "Name: labrecipe" in metadata
    assert "Version: 0.1.1" in metadata
    assert "Requires-Python: >=3.12" in metadata
    assert "License-Expression: Apache-2.0" in metadata
    assert {
        "labrecipe/__init__.py",
        "labrecipe/py.typed",
        "labrecipe/resources/recipe.schema.json",
        "labrecipe/resources/labrecipe.mplstyle",
    } <= wheel_names
    assert not any(
        name.startswith(("tests/", "examples/", "docs/", "scripts/")) for name in wheel_names
    )

    with tarfile.open(sdist, "r:gz") as archive:
        source_names = {name.split("/", 1)[1] for name in archive.getnames() if "/" in name}
    assert {
        ".github/workflows/ci.yml",
        ".github/workflows/release.yml",
        ".python-version",
        "pyproject.toml",
        "uv.lock",
        "LICENSE",
        "CITATION.cff",
        "RELEASING.md",
        "docs/quickstart.md",
        "examples/dirty_time_series/recipe.yaml",
        "examples/xlsx_named_range/data.xlsx",
        "scripts/smoke_built_wheel.py",
        "tests/test_distribution.py",
        "tests/test_workflows.py",
    } <= source_names


def _venv_paths(root: Path) -> tuple[Path, Path]:
    environment = root / "environment"
    uv_name = "uv.exe" if os.name == "nt" else "uv"
    repository_uv = ROOT / ".venv" / ("Scripts" if os.name == "nt" else "bin") / uv_name
    uv = shutil.which("uv") or (str(repository_uv) if repository_uv.exists() else None)
    if uv is None:
        venv.EnvBuilder(with_pip=True, clear=True).create(environment)
    else:
        uv_env = os.environ.copy()
        uv_env["UV_CACHE_DIR"] = str(root / "uv-cache")
        uv_env["UV_PYTHON_INSTALL_DIR"] = str(root / "uv-python")
        subprocess.run(
            [uv, "venv", str(environment), "--python", sys.executable],
            check=True,
            env=uv_env,
        )
    if os.name == "nt":
        return (
            environment / "Scripts/python.exe",
            environment / "Scripts/labrecipe.exe",
        )
    return environment / "bin/python", environment / "bin/labrecipe"


def _install_wheel(python: Path, wheel: Path, root: Path) -> None:
    uv_name = "uv.exe" if os.name == "nt" else "uv"
    repository_uv = ROOT / ".venv" / ("Scripts" if os.name == "nt" else "bin") / uv_name
    uv = shutil.which("uv") or (str(repository_uv) if repository_uv.exists() else None)
    if uv is None:
        command = [str(python), "-m", "pip", "install", "--no-deps", str(wheel)]
        env = None
    else:
        command = [uv, "pip", "install", "--python", str(python), "--no-deps", str(wheel)]
        env = os.environ.copy()
        env["UV_CACHE_DIR"] = str(root / "uv-cache")
        env["UV_PYTHON_INSTALL_DIR"] = str(root / "uv-python")
    subprocess.run(command, cwd=root, env=env, check=True)


def test_built_wheel_import_cli_and_api_outside_checkout(
    built_distributions: tuple[Path, Path],
    isolated_root: Path,
) -> None:
    wheel, _ = built_distributions
    root = isolated_root
    python, command = _venv_paths(root)
    purelib = subprocess.run(
        [str(python), "-c", "import sysconfig; print(sysconfig.get_paths()['purelib'])"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    dependency_site = Path(sysconfig.get_paths()["purelib"]).resolve()
    Path(purelib, "workspace-dependencies.pth").write_text(
        f"{dependency_site}\n",
        encoding="utf-8",
    )
    _install_wheel(python, wheel, root)
    env = os.environ.copy()
    env.pop("PYTHONPATH", None)
    env["PYTHONNOUSERSITE"] = "1"
    env["MPLBACKEND"] = "Agg"
    env["MPLCONFIGDIR"] = str(root / "matplotlib")

    probe = subprocess.run(
        [
            str(python),
            "-I",
            "-c",
            (
                "from pathlib import Path; import labrecipe, sys; "
                "assert labrecipe.__version__ == '0.1.1'; "
                "assert callable(labrecipe.run_recipe); "
                "assert Path(sys.argv[1]).resolve() "
                "not in Path(labrecipe.__file__).resolve().parents"
            ),
            str(ROOT),
        ],
        cwd=root,
        env=env,
        check=True,
    )
    assert probe.returncode == 0
    help_result = subprocess.run(
        [str(command), "--help"],
        cwd=root,
        env=env,
        check=True,
        capture_output=True,
        text=True,
    )
    assert all(name in help_result.stdout for name in ("validate", "inspect", "plan", "run"))

    example = root / "clean"
    shutil.copytree(ROOT / "examples/clean_time_series", example)
    api_target = root / "api-bundle"
    api_code = (
        "from pathlib import Path; import sys; "
        "from labrecipe import run_recipe; "
        "result=run_recipe(Path(sys.argv[1]), Path(sys.argv[2])); "
        "assert result.manifest.status == 'complete'"
    )
    subprocess.run(
        [
            str(python),
            "-I",
            "-c",
            api_code,
            str(example / "recipe.yaml"),
            str(api_target),
        ],
        cwd=root,
        env=env,
        check=True,
    )
    assert json.loads((api_target / "manifest.json").read_bytes())["status"] == "complete"

    cli_target = root / "cli-bundle"
    subprocess.run(
        [
            str(command),
            "run",
            str(example / "recipe.yaml"),
            "--output",
            str(cli_target),
            "--format",
            "json",
        ],
        cwd=root,
        env=env,
        check=True,
    )
    assert json.loads((cli_target / "manifest.json").read_bytes())["status"] == "complete"
