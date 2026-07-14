from __future__ import annotations

from pathlib import Path

import pytest

from labrecipe.errors import RecipeSyntaxError, RecipeValidationError
from labrecipe.recipe.loader import MAX_ALIASES, load_recipe, load_recipe_bytes


def valid_yaml(*, source_first: bool = False) -> bytes:
    if source_first:
        return b"""source:
  format: csv
  path: data.csv
columns:
  - unit: s
    role: axis
    name: time
  - role: signal
    unit: A
    name: current
schema_version: 1
"""
    return b"""schema_version: 1
source:
  path: data.csv
  format: csv
columns:
  - name: time
    role: axis
    unit: s
  - name: current
    role: signal
    unit: A
"""


def test_valid_load_preserves_submitted_and_stable_resolved_identities(tmp_path: Path) -> None:
    original = load_recipe_bytes(valid_yaml(), recipe_directory=tmp_path)
    reordered = load_recipe_bytes(valid_yaml(source_first=True), recipe_directory=tmp_path)

    assert original.submitted_bytes == valid_yaml()
    assert original.submitted_hash != reordered.submitted_hash
    assert original.resolved_hash == reordered.resolved_hash
    assert original.canonical_json == reordered.canonical_json
    assert original.source_path == tmp_path / "data.csv"
    assert original.json_schema["properties"]["schema_version"]["const"] == 1


def test_loading_file_uses_recipe_directory_without_hashing_absolute_path(tmp_path: Path) -> None:
    recipe_path = tmp_path / "nested" / "recipe.yaml"
    recipe_path.parent.mkdir()
    recipe_path.write_bytes(valid_yaml())

    document = load_recipe(recipe_path)

    assert document.source_path == recipe_path.parent / "data.csv"
    assert str(tmp_path) not in document.canonical_json


@pytest.mark.parametrize(
    "content",
    [
        b"schema_version: 1\nschema_version: 1\n",
        b"schema_version: 1\nunsafe: !!python/object/apply:os.system ['echo']\n",
        valid_yaml() + b"---\nschema_version: 1\n",
        b"recursive: &self [*self]\n",
    ],
)
def test_loader_rejects_duplicate_unsafe_multiple_and_recursive_yaml(content: bytes) -> None:
    with pytest.raises(RecipeSyntaxError):
        load_recipe_bytes(content)


def test_loader_rejects_excessive_aliases() -> None:
    aliases = "\n".join("  - *base" for _ in range(MAX_ALIASES + 1))
    content = f"base: &base 1\nvalues:\n{aliases}\n".encode()

    with pytest.raises(RecipeSyntaxError, match="alias limit"):
        load_recipe_bytes(content)


@pytest.mark.parametrize(
    ("replacement", "location"),
    [
        (b"schema_version: '1'", "schema_version"),
        (b"schema_version: 2", "schema_version"),
        (b"schema_version: 1\nunknown: true", "unknown"),
    ],
)
def test_loader_aggregates_strict_schema_errors(replacement: bytes, location: str) -> None:
    content = valid_yaml().replace(b"schema_version: 1", replacement)

    with pytest.raises(RecipeValidationError) as caught:
        load_recipe_bytes(content)

    assert any(diagnostic.location == location for diagnostic in caught.value.diagnostics)
    assert all(
        diagnostic.code == "RECIPE_SCHEMA_INVALID" for diagnostic in caught.value.diagnostics
    )


def test_loader_rejects_duplicate_operation_ids() -> None:
    content = (
        valid_yaml()
        + b"""transforms:
  - id: repeated
    operation: first
    output_stage: first
  - id: repeated
    operation: second
    output_stage: second
"""
    )

    with pytest.raises(RecipeValidationError, match="unique"):
        load_recipe_bytes(content)
