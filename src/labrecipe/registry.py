"""Explicit package-owned operation registry for static planning."""

from __future__ import annotations

import importlib.util
from collections.abc import Iterable
from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType


class OperationCategory(StrEnum):
    TRANSFORM = "transform"
    ANALYSIS = "analysis"
    FIGURE = "figure"


@dataclass(frozen=True, slots=True)
class RegistryEntry:
    """Static provider facts for one operation implementation."""

    category: OperationCategory
    name: str
    provider: str = "labrecipe"
    version: str = "0.1.0"
    required_extra: str | None = None
    provider_import: str | None = None

    def is_available(self) -> bool:
        """Check an optional provider without importing executable recipe content."""

        return (
            self.provider_import is None
            or importlib.util.find_spec(self.provider_import) is not None
        )


class OperationRegistry:
    """Deterministic in-process registry; third-party discovery is intentionally absent."""

    def __init__(self, entries: Iterable[RegistryEntry] = ()) -> None:
        self._entries: dict[tuple[OperationCategory, str], RegistryEntry] = {}
        for entry in entries:
            self.register(entry)

    def register(self, entry: RegistryEntry) -> None:
        """Register exactly one category/name pair and reject collisions."""

        key = (entry.category, entry.name)
        if key in self._entries:
            existing = self._entries[key]
            raise ValueError(
                f"operation {entry.category.value}.{entry.name} is already registered "
                f"by {existing.provider} {existing.version}"
            )
        self._entries[key] = entry

    def get(self, category: OperationCategory, name: str) -> RegistryEntry | None:
        return self._entries.get((category, name))

    def available_names(self, category: OperationCategory) -> tuple[str, ...]:
        return tuple(sorted(name for kind, name in self._entries if kind is category))

    @property
    def entries(self) -> MappingProxyType[tuple[OperationCategory, str], RegistryEntry]:
        return MappingProxyType(self._entries)


def default_registry() -> OperationRegistry:
    """Return the explicit core registry; Phase 1 has no executable scientific operations."""

    return OperationRegistry()
