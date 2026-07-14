"""Bounded, duplicate-rejecting safe YAML recipe loader."""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any

import yaml
from pydantic import ValidationError
from yaml.constructor import ConstructorError
from yaml.events import AliasEvent, CollectionEndEvent, CollectionStartEvent

from ..diagnostics import Diagnostic, DiagnosticSeverity
from ..errors import RecipeSyntaxError, RecipeValidationError
from .canonical import RecipeDocument, resolve_recipe
from .models import Recipe

MAX_RECIPE_BYTES = 2 * 1024 * 1024
MAX_ALIASES = 20
MAX_NESTING_DEPTH = 40


class StrictSafeLoader(yaml.SafeLoader):
    """SafeLoader variant that rejects duplicate mapping keys."""


def _construct_mapping(
    loader: StrictSafeLoader, node: yaml.MappingNode, deep: bool = False
) -> dict[Any, Any]:
    loader.flatten_mapping(node)
    mapping: dict[Any, Any] = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node, deep=deep)
        try:
            duplicate = key in mapping
        except TypeError as exc:
            raise ConstructorError(
                "while constructing a mapping",
                node.start_mark,
                "found an unhashable mapping key",
                key_node.start_mark,
            ) from exc
        if duplicate:
            raise ConstructorError(
                "while constructing a mapping",
                node.start_mark,
                f"found duplicate key {key!r}",
                key_node.start_mark,
            )
        mapping[key] = loader.construct_object(value_node, deep=deep)
    return mapping


StrictSafeLoader.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG,
    _construct_mapping,
)


def _syntax_diagnostic(message: str, *, hint: str | None = None) -> Diagnostic:
    return Diagnostic(
        code="RECIPE_YAML_INVALID",
        severity=DiagnosticSeverity.ERROR,
        stage="recipe",
        message=message,
        location=None,
        count=None,
        details={},
        hint=hint,
    )


def _preflight_yaml(text: str) -> None:
    alias_count = 0
    depth = 0
    try:
        for event in yaml.parse(text, Loader=StrictSafeLoader):
            if isinstance(event, AliasEvent):
                alias_count += 1
                if alias_count > MAX_ALIASES:
                    raise RecipeSyntaxError(
                        diagnostics=[
                            _syntax_diagnostic(
                                f"Recipe exceeds the alias limit of {MAX_ALIASES}.",
                                hint="Expand repeated YAML explicitly or reduce alias use.",
                            )
                        ]
                    )
            elif isinstance(event, CollectionStartEvent):
                depth += 1
                if depth > MAX_NESTING_DEPTH:
                    raise RecipeSyntaxError(
                        diagnostics=[
                            _syntax_diagnostic(
                                f"Recipe exceeds the nesting limit of {MAX_NESTING_DEPTH}.",
                                hint="Flatten deeply nested parameters.",
                            )
                        ]
                    )
            elif isinstance(event, CollectionEndEvent):
                depth -= 1
    except RecipeSyntaxError:
        raise
    except yaml.YAMLError as exc:
        raise RecipeSyntaxError(diagnostics=[_syntax_diagnostic(str(exc))]) from exc


def _find_recursive_value(value: Any, ancestors: frozenset[int] = frozenset()) -> bool:
    if not isinstance(value, Mapping | list | tuple):
        return False
    identity = id(value)
    if identity in ancestors:
        return True
    branch = ancestors | {identity}
    children = value.values() if isinstance(value, Mapping) else value
    return any(_find_recursive_value(child, branch) for child in children)


def _validation_diagnostics(error: ValidationError) -> tuple[Diagnostic, ...]:
    diagnostics: list[Diagnostic] = []
    for item in error.errors(include_url=False, include_context=False, include_input=False):
        location = ".".join(str(part) for part in item["loc"]) or "recipe"
        diagnostics.append(
            Diagnostic(
                code="RECIPE_SCHEMA_INVALID",
                severity=DiagnosticSeverity.ERROR,
                stage="recipe",
                message=item["msg"],
                location=location,
                count=1,
                details={"type": item["type"]},
                hint="Correct the value at the reported recipe location.",
            )
        )
    return tuple(diagnostics)


def load_recipe_bytes(
    submitted_bytes: bytes,
    *,
    recipe_directory: str | Path = ".",
) -> RecipeDocument:
    """Load submitted UTF-8 bytes into the strict version 1 recipe contract."""

    if len(submitted_bytes) > MAX_RECIPE_BYTES:
        diagnostic = _syntax_diagnostic(
            f"Recipe exceeds the byte limit of {MAX_RECIPE_BYTES}.",
            hint="Move tabular data out of the recipe and reference it as a source.",
        )
        raise RecipeSyntaxError(diagnostics=[diagnostic])
    try:
        text = submitted_bytes.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise RecipeSyntaxError(
            diagnostics=[_syntax_diagnostic("Recipe must be valid UTF-8 text.")]
        ) from exc

    _preflight_yaml(text)
    try:
        raw = yaml.load(text, Loader=StrictSafeLoader)
    except yaml.YAMLError as exc:
        raise RecipeSyntaxError(diagnostics=[_syntax_diagnostic(str(exc))]) from exc

    if _find_recursive_value(raw):
        raise RecipeSyntaxError(
            diagnostics=[
                _syntax_diagnostic(
                    "Recursive YAML aliases are not allowed.",
                    hint="Replace recursive aliases with an ordinary finite value.",
                )
            ]
        )
    if not isinstance(raw, dict):
        raise RecipeValidationError(
            diagnostics=[
                Diagnostic(
                    code="RECIPE_ROOT_INVALID",
                    severity=DiagnosticSeverity.ERROR,
                    stage="recipe",
                    message="Recipe root must be a YAML mapping.",
                    location="recipe",
                    count=1,
                    details={},
                    hint="Start the recipe with schema_version, source, and columns keys.",
                )
            ]
        )
    try:
        recipe = Recipe.model_validate(raw)
    except ValidationError as exc:
        raise RecipeValidationError(diagnostics=_validation_diagnostics(exc)) from exc

    return resolve_recipe(
        submitted_bytes,
        recipe,
        recipe_directory=Path(recipe_directory).resolve(strict=False),
    )


def load_recipe(path: str | Path) -> RecipeDocument:
    """Read a recipe file as immutable evidence and resolve its local source path."""

    recipe_path = Path(path)
    try:
        submitted_bytes = recipe_path.read_bytes()
    except OSError as exc:
        diagnostic = _syntax_diagnostic(
            f"Recipe file could not be read: {recipe_path.name}.",
            hint="Check that the recipe exists and is readable.",
        )
        raise RecipeSyntaxError(diagnostics=[diagnostic]) from exc
    return load_recipe_bytes(submitted_bytes, recipe_directory=recipe_path.parent)


def validate_recipe(
    submitted: bytes | str | Path,
    *,
    recipe_directory: str | Path = ".",
) -> RecipeDocument:
    """Validate bytes directly or load a recipe from a filesystem path."""

    if isinstance(submitted, bytes):
        return load_recipe_bytes(submitted, recipe_directory=recipe_directory)
    return load_recipe(submitted)
