"""Canonical resolved recipe serialization and identity."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Any

from ..hashing import canonical_json, hash_bytes
from .models import Recipe, recipe_json_schema


@dataclass(frozen=True, slots=True)
class ProviderFact:
    operation_id: str
    category: str
    name: str
    provider: str
    version: str
    api: str | None
    optional_extra: str | None

    def as_record(self) -> dict[str, str | None]:
        return {
            "operation_id": self.operation_id,
            "category": self.category,
            "name": self.name,
            "provider": self.provider,
            "version": self.version,
            "api": self.api,
            "optional_extra": self.optional_extra,
        }


@dataclass(frozen=True, slots=True)
class ResolvedEvidence:
    """Fully effective recipe plus ordered provider facts and their stable identity."""

    recipe: Recipe
    providers: tuple[ProviderFact, ...]
    canonical_json: str
    resolved_hash: str

    def as_record(self) -> dict[str, Any]:
        return {
            "recipe": self.recipe.model_dump(mode="json", warnings="error"),
            "providers": [provider.as_record() for provider in self.providers],
        }


def resolve_evidence(recipe: Recipe, providers: tuple[ProviderFact, ...]) -> ResolvedEvidence:
    """Canonicalize all execution-effective static facts without machine or time facts."""

    payload = {
        "recipe": recipe,
        "providers": [provider.as_record() for provider in providers],
    }
    serialized = canonical_json(payload)
    return ResolvedEvidence(
        recipe=recipe,
        providers=providers,
        canonical_json=serialized,
        resolved_hash=hash_bytes(serialized.encode("utf-8")),
    )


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
