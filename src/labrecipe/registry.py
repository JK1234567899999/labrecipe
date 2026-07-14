"""Explicit package-owned operation registry for static planning."""

from __future__ import annotations

import importlib.util
import inspect
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType
from typing import Any, Literal

from pydantic import BaseModel

from .hashing import canonical_json
from .randomness import OperationContext
from .recipe.models import ColumnRole
from .units import units_compatible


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
    api_version: str = "1"
    required_extra: str | None = None
    provider_import: str | None = None
    stochastic: bool = False
    rng_algorithm: str | None = None
    resample_parameter: str | None = None
    batch_parameter: str | None = None

    def is_available(self) -> bool:
        """Check an optional provider without importing executable recipe content."""

        return (
            self.provider_import is None
            or importlib.util.find_spec(self.provider_import) is not None
        )


@dataclass(frozen=True, slots=True)
class ColumnSchema:
    """I/O-free ordered column role and unit facts propagated by planning."""

    name: str
    role: ColumnRole
    unit: str | None
    unitless: bool


SchemaResolver = Callable[[tuple[ColumnSchema, ...], BaseModel], tuple[ColumnSchema, ...]]
TransformCallable = Callable[..., Any]
AnalysisCallable = Callable[..., Any]
AnalysisColumnResolver = Callable[[BaseModel], tuple[str, ...]]
FigureCallable = Callable[[Any, Any, Any, BaseModel], Any]
RowSemantics = Literal["preserve", "filter", "reorder"]
RowSemanticsResolver = Callable[[BaseModel], RowSemantics]


def _accepts_context(function: Callable[..., Any], ordinary_arguments: int) -> bool:
    parameters = tuple(inspect.signature(function).parameters.values())
    if any(item.kind is inspect.Parameter.VAR_POSITIONAL for item in parameters):
        return True
    positional = tuple(
        item
        for item in parameters
        if item.kind
        in {inspect.Parameter.POSITIONAL_ONLY, inspect.Parameter.POSITIONAL_OR_KEYWORD}
    )
    return len(positional) >= ordinary_arguments + 1


def _validate_random_contract(
    *,
    stochastic: bool,
    rng_algorithm: str | None,
    resample_parameter: str | None,
    batch_parameter: str | None,
    callable_accepts_context: bool,
) -> None:
    facts = (rng_algorithm, resample_parameter, batch_parameter)
    if stochastic and (any(item is None or not item for item in facts)):
        raise ValueError(
            "stochastic descriptors require algorithm, resample, and batch fields"
        )
    if stochastic and not callable_accepts_context:
        raise ValueError("stochastic descriptor callable must accept OperationContext")
    if not stochastic and any(item is not None for item in facts):
        raise ValueError("deterministic descriptors cannot declare RNG evidence fields")


@dataclass(frozen=True, slots=True)
class ColumnSchemaEffect:
    """Declared deterministic column effect for one transform descriptor."""

    kind: Literal["preserve", "add", "drop", "rename"]
    additions: tuple[ColumnSchema, ...] = ()
    drops: tuple[str, ...] = ()
    renames: tuple[tuple[str, str], ...] = ()
    unit_updates: tuple[tuple[str, str | None], ...] = ()
    require_compatible_units: bool = False
    resolver: SchemaResolver | None = None

    def resolve(
        self, schema: tuple[ColumnSchema, ...], parameters: BaseModel
    ) -> tuple[ColumnSchema, ...]:
        if self.resolver is not None:
            return self.resolver(schema, parameters)
        columns = list(schema)
        names = [item.name for item in columns]
        if self.kind == "add":
            collisions = [item.name for item in self.additions if item.name in names]
            if collisions:
                raise ValueError(f"added column already exists: {', '.join(collisions)}")
            columns.extend(self.additions)
        elif self.kind == "drop":
            missing = [name for name in self.drops if name not in names]
            if missing:
                raise ValueError(f"dropped column does not exist: {', '.join(missing)}")
            columns = [item for item in columns if item.name not in self.drops]
        elif self.kind == "rename":
            mapping = dict(self.renames)
            missing = [name for name in mapping if name not in names]
            if missing:
                raise ValueError(f"renamed column does not exist: {', '.join(missing)}")
            resulting = [mapping.get(name, name) for name in names]
            if len(set(resulting)) != len(resulting):
                raise ValueError("rename effect creates duplicate output columns")
            columns = [
                ColumnSchema(mapping.get(item.name, item.name), item.role, item.unit, item.unitless)
                for item in columns
            ]
        by_name = {item.name: item for item in columns}
        for name, unit in self.unit_updates:
            if name not in by_name:
                raise ValueError(f"unit-update column does not exist: {name}")
            previous = by_name[name]
            if (
                self.require_compatible_units
                and previous.unit is not None
                and unit is not None
                and not units_compatible(previous.unit, unit)
            ):
                raise ValueError(f"unit {unit!r} is incompatible with {previous.unit!r}")
            by_name[name] = ColumnSchema(name, previous.role, unit, unit is None)
        return tuple(by_name[item.name] for item in columns)


@dataclass(frozen=True, slots=True)
class TransformDescriptor:
    """Executable typed transform registration with explicit scientific effects."""

    name: str
    parameter_model: type[BaseModel]
    callable: TransformCallable
    row_semantics: RowSemantics | RowSemanticsResolver
    schema_effect: ColumnSchemaEffect
    provider: str = "labrecipe"
    version: str = "0.1.0"
    api_version: str = "1"
    required_extra: str | None = None
    provider_import: str | None = None
    input_parameter_fields: tuple[str, ...] = ()
    output_parameter_fields: tuple[str, ...] = ()
    preconditions: tuple[str, ...] = ()
    stochastic: bool = False
    rng_algorithm: str | None = None
    resample_parameter: str | None = None
    batch_parameter: str | None = None
    category: OperationCategory = OperationCategory.TRANSFORM

    def __post_init__(self) -> None:
        if self.category is not OperationCategory.TRANSFORM:
            raise ValueError("TransformDescriptor category must be transform")
        if not issubclass(self.parameter_model, BaseModel):
            raise TypeError("transform parameter_model must be a Pydantic model")
        _validate_random_contract(
            stochastic=self.stochastic,
            rng_algorithm=self.rng_algorithm,
            resample_parameter=self.resample_parameter,
            batch_parameter=self.batch_parameter,
            callable_accepts_context=self.accepts_operation_context,
        )

    @property
    def accepts_operation_context(self) -> bool:
        return _accepts_context(self.callable, 4)

    def invoke(
        self,
        frame: Any,
        partition: Any,
        parameters: BaseModel,
        metadata: tuple[Any, ...],
        context: OperationContext,
    ) -> Any:
        if self.accepts_operation_context:
            return self.callable(frame, partition, parameters, metadata, context)
        return self.callable(frame, partition, parameters, metadata)

    def is_available(self) -> bool:
        return (
            self.provider_import is None
            or importlib.util.find_spec(self.provider_import) is not None
        )

    def validate_parameters(self, values: Mapping[str, Any]) -> BaseModel:
        return self.parameter_model.model_validate_json(canonical_json(values))

    def resolve_row_semantics(self, parameters: BaseModel) -> RowSemantics:
        return (
            self.row_semantics(parameters) if callable(self.row_semantics) else self.row_semantics
        )


@dataclass(frozen=True, slots=True)
class AnalysisDescriptor:
    """Executable typed analysis with an explicit input-column contract."""

    name: str
    parameter_model: type[BaseModel]
    callable: AnalysisCallable
    column_resolver: AnalysisColumnResolver
    provider: str = "labrecipe"
    version: str = "0.1.0"
    api_version: str = "1"
    required_extra: str | None = None
    provider_import: str | None = None
    stochastic: bool = False
    rng_algorithm: str | None = None
    resample_parameter: str | None = None
    batch_parameter: str | None = None
    category: OperationCategory = OperationCategory.ANALYSIS

    def __post_init__(self) -> None:
        if self.category is not OperationCategory.ANALYSIS:
            raise ValueError("AnalysisDescriptor category must be analysis")
        if not issubclass(self.parameter_model, BaseModel):
            raise TypeError("analysis parameter_model must be a Pydantic model")
        _validate_random_contract(
            stochastic=self.stochastic,
            rng_algorithm=self.rng_algorithm,
            resample_parameter=self.resample_parameter,
            batch_parameter=self.batch_parameter,
            callable_accepts_context=self.accepts_operation_context,
        )

    @property
    def accepts_operation_context(self) -> bool:
        return _accepts_context(self.callable, 3)

    def invoke(
        self,
        snapshot: Any,
        invocation: Any,
        parameters: BaseModel,
        context: OperationContext,
    ) -> Any:
        if self.accepts_operation_context:
            return self.callable(snapshot, invocation, parameters, context)
        return self.callable(snapshot, invocation, parameters)

    def is_available(self) -> bool:
        return (
            self.provider_import is None
            or importlib.util.find_spec(self.provider_import) is not None
        )

    def validate_parameters(self, values: Mapping[str, Any]) -> BaseModel:
        return self.parameter_model.model_validate_json(canonical_json(values))

    def resolve_columns(self, parameters: object) -> tuple[str, ...]:
        if not isinstance(parameters, self.parameter_model):
            raise TypeError("analysis column resolution requires validated parameters")
        return tuple(self.column_resolver(parameters))


@dataclass(frozen=True, slots=True)
class FigureDescriptor:
    """Executable typed in-memory figure registration."""

    name: str
    parameter_model: type[BaseModel]
    callable: FigureCallable
    required_analysis_operation: str | None = None
    required_table: str | None = None
    table_columns: tuple[str, ...] = ()
    provider: str = "matplotlib"
    version: str = "0.1.0"
    api_version: str = "1"
    required_extra: str | None = None
    provider_import: str | None = "matplotlib"
    stochastic: bool = False
    rng_algorithm: str | None = None
    resample_parameter: str | None = None
    batch_parameter: str | None = None
    category: OperationCategory = OperationCategory.FIGURE

    def __post_init__(self) -> None:
        if self.category is not OperationCategory.FIGURE:
            raise ValueError("FigureDescriptor category must be figure")
        if not issubclass(self.parameter_model, BaseModel):
            raise TypeError("figure parameter_model must be a Pydantic model")
        _validate_random_contract(
            stochastic=self.stochastic,
            rng_algorithm=self.rng_algorithm,
            resample_parameter=self.resample_parameter,
            batch_parameter=self.batch_parameter,
            callable_accepts_context=False,
        )

    def is_available(self) -> bool:
        return (
            self.provider_import is None
            or importlib.util.find_spec(self.provider_import) is not None
        )

    def validate_parameters(self, values: Mapping[str, Any]) -> BaseModel:
        return self.parameter_model.model_validate_json(canonical_json(values))


type OperationEntry = RegistryEntry | TransformDescriptor | AnalysisDescriptor | FigureDescriptor


class OperationRegistry:
    """Deterministic in-process registry; third-party discovery is intentionally absent."""

    def __init__(self, entries: Iterable[OperationEntry] = ()) -> None:
        self._entries: dict[tuple[OperationCategory, str], OperationEntry] = {}
        for entry in entries:
            self.register(entry)

    def register(self, entry: OperationEntry) -> None:
        """Register exactly one category/name pair and reject collisions."""

        key = (entry.category, entry.name)
        if key in self._entries:
            existing = self._entries[key]
            raise ValueError(
                f"operation {entry.category.value}.{entry.name} is already registered "
                f"by {existing.provider} {existing.version}"
            )
        self._entries[key] = entry

    def get(self, category: OperationCategory, name: str) -> OperationEntry | None:
        return self._entries.get((category, name))

    def available_names(self, category: OperationCategory) -> tuple[str, ...]:
        return tuple(sorted(name for kind, name in self._entries if kind is category))

    @property
    def entries(self) -> MappingProxyType[tuple[OperationCategory, str], OperationEntry]:
        return MappingProxyType(self._entries)


def default_registry() -> OperationRegistry:
    """Return a fresh registry containing all curated built-in operations."""

    from .analyses.builtins import register_builtin_analyses
    from .transforms.builtins import register_builtin_transforms
    from .visualization.builtins import register_builtin_figures

    registry = register_builtin_transforms(OperationRegistry())
    registry = register_builtin_analyses(registry)
    return register_builtin_figures(registry)
