"""Run public LabRecipe smoke checks from one wheel in an isolated environment."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import venv
from pathlib import Path
from typing import Literal

Mode = Literal["core", "excel"]
PROJECT_ROOT = Path(__file__).resolve().parents[1]
CORE_EXAMPLES = ("clean_time_series", "dirty_time_series", "grouped_sweep")


def _uv_executable() -> str | None:
    discovered = shutil.which("uv")
    if discovered is not None:
        return discovered
    sibling = Path(sys.executable).with_name("uv.exe" if os.name == "nt" else "uv")
    return str(sibling) if sibling.is_file() else None


def _run(
    command: list[str],
    *,
    env: dict[str, str],
    cwd: Path,
    expected: int = 0,
) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(
        command,
        check=False,
        cwd=cwd,
        env=env,
        text=True,
        capture_output=True,
    )
    if result.returncode != expected:
        raise RuntimeError(
            f"command failed ({result.returncode} != {expected}): {command!r}\n"
            f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"
        )
    return result


def _environment(root: Path) -> tuple[Path, Path, dict[str, str]]:
    environment = root / "environment"
    child_env = os.environ.copy()
    child_env.pop("PYTHONPATH", None)
    child_env["PYTHONNOUSERSITE"] = "1"
    child_env["MPLBACKEND"] = "Agg"
    child_env["MPLCONFIGDIR"] = str(root / "matplotlib")
    child_env["UV_CACHE_DIR"] = str(root / "uv-cache")
    child_env["UV_PYTHON_INSTALL_DIR"] = str(root / "uv-python")
    uv = _uv_executable()
    if uv is None:
        # Do not run ensurepip inside the target. The outer pip installs into
        # the target through its cross-platform ``--python`` interface.
        venv.EnvBuilder(with_pip=False, clear=True).create(environment)
    else:
        _run(
            [uv, "venv", str(environment), "--python", sys.executable],
            env=child_env,
            cwd=root,
        )
    if os.name == "nt":
        executable = environment / "Scripts/python.exe"
        command = environment / "Scripts/labrecipe.exe"
    else:
        executable = environment / "bin/python"
        command = environment / "bin/labrecipe"
    return executable, command, child_env


def _install_requirement(
    python: Path,
    requirement: str,
    *,
    env: dict[str, str],
    cwd: Path,
) -> None:
    uv = _uv_executable()
    if uv is not None:
        command = [
            uv,
            "pip",
            "install",
            "--python",
            str(python),
            "--only-binary=:all:",
        ]
    else:
        command = [
            sys.executable,
            "-m",
            "pip",
            "--python",
            str(python),
            "install",
            "--disable-pip-version-check",
            "--only-binary=:all:",
        ]
    _run([*command, requirement], env=env, cwd=cwd)


def _verify_bundle(python: Path, bundle: Path, env: dict[str, str]) -> None:
    code = """
from pathlib import Path
import sys
from labrecipe import Manifest, validate_manifest

bundle = Path(sys.argv[1])
manifest = Manifest.model_validate_json((bundle / "manifest.json").read_bytes())
payloads = {
    artifact.path: (bundle / artifact.path).read_bytes()
    for artifact in manifest.artifacts
}
validate_manifest(manifest, artifact_payloads=payloads)
disk = {
    path.relative_to(bundle).as_posix()
    for path in bundle.rglob("*")
    if path.is_file()
}
assert disk == {"manifest.json", *(item.path for item in manifest.artifacts)}
"""
    _run([str(python), "-I", "-c", code, str(bundle)], env=env, cwd=bundle.parent)


def smoke(wheel: Path, mode: Mode) -> None:
    wheel = wheel.resolve(strict=True)
    if not wheel.name.endswith("-py3-none-any.whl"):
        raise ValueError("LabRecipe release wheel must be py3-none-any")
    # The bundled macOS test runtime cannot launch a venv from an unusually
    # long executable path; public CI Python installations do not have this
    # limitation, but a short local path keeps the smoke test portable.
    parent = "/private/tmp" if sys.platform == "darwin" else None
    with tempfile.TemporaryDirectory(
        prefix="labrecipe-wheel-smoke-",
        dir=parent,
    ) as temporary:
        root = Path(temporary).resolve()
        python, command, env = _environment(root)
        requirement = f"{wheel}[excel]" if mode == "excel" else str(wheel)
        _install_requirement(
            python,
            requirement,
            env=env,
            cwd=root,
        )
        public_probe = """
from pathlib import Path
import sys
import labrecipe

assert labrecipe.__version__ == "0.1.1"
for name in (
    "validate_recipe", "inspect_source", "plan_recipe", "explain_recipe",
    "analyze_source", "run_recipe",
):
    assert callable(getattr(labrecipe, name))
assert Path(sys.argv[1]).resolve() not in Path(labrecipe.__file__).resolve().parents
"""
        _run(
            [str(python), "-I", "-c", public_probe, str(PROJECT_ROOT)],
            env=env,
            cwd=root,
        )
        _run([str(command), "--help"], env=env, cwd=root)

        examples = root / "examples"
        shutil.copytree(PROJECT_ROOT / "examples", examples)
        clean_recipe = examples / "clean_time_series/recipe.yaml"
        clean_api = root / "clean-api"
        api_code = """
from pathlib import Path
import sys
from labrecipe import run_recipe

result = run_recipe(Path(sys.argv[1]), Path(sys.argv[2]))
assert result.manifest.status == "complete"
"""
        _run(
            [str(python), "-I", "-c", api_code, str(clean_recipe), str(clean_api)],
            env=env,
            cwd=root,
        )
        _verify_bundle(python, clean_api, env)

        for example in CORE_EXAMPLES:
            recipe = examples / example / "recipe.yaml"
            target = root / f"{example}-cli"
            _run(
                [
                    str(command),
                    "run",
                    str(recipe),
                    "--output",
                    str(target),
                    "--format",
                    "json",
                ],
                env=env,
                cwd=root,
            )
            _verify_bundle(python, target, env)

        xlsx_recipe = examples / "xlsx_named_range/recipe.yaml"
        if mode == "excel":
            xlsx_target = root / "xlsx-cli"
            _run(
                [
                    str(command),
                    "run",
                    str(xlsx_recipe),
                    "--output",
                    str(xlsx_target),
                    "--format",
                    "json",
                ],
                env=env,
                cwd=root,
            )
            _verify_bundle(python, xlsx_target, env)
        else:
            result = _run(
                [str(command), "plan", str(xlsx_recipe), "--format", "json"],
                env=env,
                cwd=root,
                expected=2,
            )
            record = json.loads(result.stderr)
            diagnostic = record["diagnostics"][0]
            assert diagnostic["code"] == "SOURCE_PROVIDER_UNAVAILABLE"
            assert diagnostic["hint"] == (
                "Install the provider with `pip install labrecipe[excel]`."
            )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wheel", required=True, type=Path)
    parser.add_argument("--mode", required=True, choices=("core", "excel"))
    args = parser.parse_args()
    smoke(args.wheel, args.mode)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
