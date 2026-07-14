"""Canonical resolved recipe serialization and identity."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Any

from ..hashing import canonical_json, hash_bytes
from .models import Recipe, recipe_json_schema


@dataclass(frozen=True, slots=True)
class RecipeDocument:
    """Submitted evidence plus an immutable, fully defaulted resolved recipe."""

    submitted_bytes: bytes
    submitted_hash: str
    resolved: Recipe
    canonical_json: str
    resolved_hash: str
    source_path: Path
    json_schema: MappingProxyType[str, Any]

    @property
    def recipe(self) -> Recipe:
        """Alias retained for a concise public API."""

        return self.resolved


def resolve_recipe(
    submitted_bytes: bytes,
    recipe: Recipe,
    *,
    recipe_directory: Path,
) -> RecipeDocument:
    """Create stable submitted/resolved identities without machine facts in the hash."""

    serialized = canonical_json(recipe)
    source_path = recipe_directory.joinpath(*recipe.source.path.split("/")).resolve(strict=False)
    schema = MappingProxyType(recipe_json_schema())
    return RecipeDocument(
        submitted_bytes=submitted_bytes,
        submitted_hash=hash_bytes(submitted_bytes),
        resolved=recipe,
        canonical_json=serialized,
        resolved_hash=hash_bytes(serialized.encode("utf-8")),
        source_path=source_path,
        json_schema=schema,
    )

