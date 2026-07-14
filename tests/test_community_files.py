from __future__ import annotations

import subprocess
import sys
import tarfile
import tomllib
import zipfile
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


def _text(name: str) -> str:
    return (ROOT / name).read_text()


def test_license_metadata_classifiers_urls_and_citation_are_synchronized() -> None:
    project = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]
    assert project["name"] == "labrecipe"
    assert project["version"] == "0.1.0"
    assert project["readme"] == {
        "file": "README.md",
        "content-type": "text/markdown",
    }
    assert project["license"] == "Apache-2.0"
    assert project["license-files"] == ["LICENSE"]
    for version in ("3.12", "3.13", "3.14"):
        assert f"Programming Language :: Python :: {version}" in project["classifiers"]
    assert set(project["urls"]) == {
        "Repository",
        "Documentation",
        "Issues",
        "Changelog",
    }

    license_text = _text("LICENSE")
    assert license_text.startswith(
        "                                 Apache License\n"
        "                           Version 2.0, January 2004\n"
    )
    for section in range(1, 10):
        assert f"   {section}." in license_text
    assert "   END OF TERMS AND CONDITIONS" in license_text
    assert license_text.endswith("   limitations under the License.\n")

    citation = yaml.safe_load(_text("CITATION.cff"))
    assert citation["cff-version"] == "1.2.0"
    assert citation["title"] == "LabRecipe"
    assert citation["type"] == "software"
    assert citation["version"] == project["version"]
    assert citation["repository-code"] == project["urls"]["Repository"]
    assert citation["license"] == project["license"]
    assert citation["authors"] == [{"name": "LabRecipe contributors"}]
    preferred = citation["preferred-citation"]
    assert preferred["title"] == citation["title"]
    assert preferred["version"] == project["version"]
    assert preferred["authors"] == [{"name": "LabRecipe contributors"}]


def test_contributor_development_conduct_security_and_changelog_contracts() -> None:
    contributing = _text("CONTRIBUTING.md")
    for required in (
        "CODE_OF_CONDUCT.md",
        "issues",
        "pull requests",
        "small, focused",
        "strict typed parameter",
        "assumptions, caveats",
        "unit, sampling",
        "clean, dirty",
        "non-mutation",
        "group/replicate isolation",
        "diagnostics",
        "lineage",
        "CHANGELOG.md",
    ):
        assert required in contributing

    development = _text("DEVELOPMENT.md")
    for command in (
        'python3.12 -m venv .venv',
        '.venv/bin/python -m pip install -e ".[dev,docs,excel]"',
        ".venv/bin/python -m pytest -q",
        ".venv/bin/python -m ruff check src tests scripts",
        ".venv/bin/python -m mypy",
        ".venv/bin/python -m sphinx -E -W --keep-going -b html docs docs/_build/html",
        ".venv/bin/python -m build",
        ".venv/bin/python -m twine check dist/*",
        ".venv/bin/python scripts/export_recipe_schema.py",
        "tests/test_example_inventory.py tests/test_examples.py",
    ):
        assert command in development

    conduct = _text("CODE_OF_CONDUCT.md")
    assert "Contributor Covenant" in conduct
    assert "version 2.1" in conduct
    assert "## Enforcement Guidelines" in conduct
    assert "https://github.com/labrecipe/labrecipe/security/advisories/new" in conduct

    security = _text("SECURITY.md")
    for required in (
        "0.1.x",
        "Do not open a public issue",
        "https://github.com/labrecipe/labrecipe/security/advisories/new",
        "seven calendar days",
        "coordinate disclosure",
        "dependency or supply-chain",
        "GitHub Actions/release workflows",
    ):
        assert required in security

    changelog = _text("CHANGELOG.md")
    assert "Keep a Changelog" in changelog
    assert "## [Unreleased]" in changelog
    assert "## [0.1.0] - 2026-07-14" in changelog


def test_built_sdist_and_wheel_have_intentional_inventories(tmp_path: Path) -> None:
    output = tmp_path / "dist"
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
    wheel = next(output.glob("*.whl"))
    sdist = next(output.glob("*.tar.gz"))

    with zipfile.ZipFile(wheel) as archive:
        wheel_names = set(archive.namelist())
        metadata_name = next(
            name for name in wheel_names if name.endswith(".dist-info/METADATA")
        )
        metadata = archive.read(metadata_name).decode()
    assert "License-Expression: Apache-2.0" in metadata
    assert "License-File: LICENSE" in metadata
    assert {
        "labrecipe/__init__.py",
        "labrecipe/py.typed",
        "labrecipe/resources/recipe.schema.json",
        "labrecipe/resources/labrecipe.mplstyle",
    } <= wheel_names
    assert not any(
        name.startswith(("tests/", "examples/", "docs/", "scripts/"))
        for name in wheel_names
    )

    with tarfile.open(sdist, "r:gz") as archive:
        sdist_names = {
            name.split("/", 1)[1]
            for name in archive.getnames()
            if "/" in name
        }
    assert {
        "pyproject.toml",
        "README.md",
        "LICENSE",
        "CONTRIBUTING.md",
        "DEVELOPMENT.md",
        "CODE_OF_CONDUCT.md",
        "SECURITY.md",
        "CITATION.cff",
        "CHANGELOG.md",
        "docs/quickstart.md",
        "examples/clean_time_series/recipe.yaml",
        "examples/xlsx_named_range/data.xlsx",
        "tests/test_docs.py",
        "tests/test_community_files.py",
        "src/labrecipe/py.typed",
    } <= sdist_names
