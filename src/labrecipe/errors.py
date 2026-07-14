"""Typed LabRecipe exceptions with structured diagnostics."""

from __future__ import annotations

from collections.abc import Iterable
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .diagnostics import Diagnostic


class LabRecipeError(Exception):
    """Base exception for all user-facing LabRecipe failures."""

    default_message = "LabRecipe could not complete the requested operation."

    def __init__(
        self,
        message: str | None = None,
        *,
        diagnostics: Iterable[Diagnostic] = (),
    ) -> None:
        self.diagnostics = tuple(diagnostics)
        rendered_message = message or self.default_message
        if self.diagnostics and message is None:
            rendered_message = self.diagnostics[0].message
        super().__init__(rendered_message)


class RecipeError(LabRecipeError):
    """Base failure for recipe syntax, validation, and registry resolution."""


class RecipeSyntaxError(RecipeError):
    """Raised when submitted recipe bytes are not safe, valid YAML."""

    default_message = "The submitted recipe is not valid YAML."


class RecipeValidationError(RecipeError):
    """Raised when a parsed recipe violates the recipe contract."""

    default_message = "The submitted recipe does not match the recipe schema."


class UnknownOperationError(RecipeValidationError):
    """Raised when an operation name is absent or unavailable."""

    default_message = "The recipe references an unknown or unavailable operation."


class RegistryError(RecipeError):
    """Raised when an operation registry contract is invalid."""

    default_message = "The operation registry is invalid."


class SourceError(LabRecipeError):
    """Base failure for source access and parsing."""


class SourceNotFoundError(SourceError):
    """Raised when a declared input source cannot be read."""

    default_message = "The declared source could not be found."


class SourceFormatError(SourceError):
    """Raised when a source cannot be parsed as declared."""

    default_message = "The declared source could not be parsed."


class DataValidationError(LabRecipeError):
    """Raised when source data violates a declared validation policy."""

    default_message = "The source data failed validation."


class TransformError(LabRecipeError):
    """Raised when a transform cannot produce one complete valid output stage."""

    default_message = "A transform failed before its output stage could be published."

    def __init__(
        self,
        message: str | None = None,
        *,
        diagnostics: Iterable[Diagnostic] = (),
        step_id: str | None = None,
        group_key: tuple[tuple[str, str], ...] = (),
        stage_store: object | None = None,
        records: tuple[object, ...] = (),
    ) -> None:
        self.step_id = step_id
        self.group_key = group_key
        self.stage_store = stage_store
        self.records = records
        super().__init__(message, diagnostics=diagnostics)


class SerializationError(LabRecipeError):
    """Raised when a logical artifact cannot satisfy its deterministic contract."""

    default_message = "A logical artifact could not be serialized or compared safely."


class RenderError(LabRecipeError):
    """Base failure for deterministic in-memory rendering."""

    default_message = "A figure failed before complete in-memory assets were produced."


class ArtifactError(LabRecipeError):
    """Base failure for deterministic bundle assembly and storage."""

    default_message = "The evidence bundle could not be assembled or published."


class OutputExistsError(ArtifactError):
    """Raised when a target exists before or races atomic publication."""

    default_message = "The output target already exists and will not be overwritten."


class InventoryError(ArtifactError):
    """Raised when expected and actual bundle inventories disagree."""

    default_message = "The evidence bundle inventory is incomplete or inconsistent."


class PublishError(ArtifactError):
    """Raised when contained staging or atomic publication fails."""

    default_message = "The complete evidence bundle could not be published atomically."
