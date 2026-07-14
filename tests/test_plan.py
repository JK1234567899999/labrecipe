from __future__ import annotations

from pathlib import Path

import pytest

from labrecipe.errors import RecipeValidationError, UnknownOperationError
from labrecipe.plan import plan_recipe
from labrecipe.recipe.loader import load_recipe_bytes
from labrecipe.registry import (
    OperationCategory,
    OperationRegistry,
    RegistryEntry,
)


def recipe_bytes(body: str = "") -> bytes:
    return f"""schema_version: 1
source:
  path: definitely-does-not-exist.csv
  format: csv
columns:
  - name: time
    role: axis
    unit: s
  - name: signal
    role: signal
    unit: V
{body}""".encode()


def registry() -> OperationRegistry:
    return OperationRegistry(
        [
            RegistryEntry(OperationCategory.TRANSFORM, "rolling"),
            RegistryEntry(OperationCategory.ANALYSIS, "summary"),
            RegistryEntry(OperationCategory.FIGURE, "trace"),
        ]
    )


def test_empty_recipe_plans_without_touching_nonexistent_source(tmp_path: Path) -> None:
    document = load_recipe_bytes(recipe_bytes(), recipe_directory=tmp_path)

    result = plan_recipe(document)

    assert result.recipe_hash == document.resolved_hash
    assert result.stages == ("raw",)
    assert result.operations == ()
    assert not document.source_path.exists()


def test_unknown_operation_reports_id_category_name_and_available_names() -> None:
    document = load_recipe_bytes(
        recipe_bytes(
            """transforms:
  - id: clean
    operation: mystery
    output_stage: clean
"""
        )
    )

    with pytest.raises(UnknownOperationError) as caught:
        plan_recipe(document, registry=registry())

    diagnostic = caught.value.diagnostics[0]
    assert diagnostic.location == "transforms.0.operation"
    assert diagnostic.details["operation_id"] == "clean"
    assert diagnostic.details["category"] == "transform"
    assert diagnostic.details["name"] == "mystery"
    assert diagnostic.details["available"] == ("rolling",)


def test_missing_optional_provider_fails_with_install_hint_before_io() -> None:
    document = load_recipe_bytes(
        recipe_bytes(
            """figures:
  - id: export
    operation: workbook
"""
        )
    )
    operations = OperationRegistry(
        [
            RegistryEntry(
                OperationCategory.FIGURE,
                "workbook",
                provider="labrecipe-excel",
                required_extra="excel",
                provider_import="labrecipe_dependency_that_cannot_exist",
            )
        ]
    )

    with pytest.raises(UnknownOperationError) as caught:
        plan_recipe(document, registry=operations)

    diagnostic = caught.value.diagnostics[0]
    assert diagnostic.location == "figures.0.operation"
    assert diagnostic.details["provider"] == "labrecipe-excel"
    assert diagnostic.hint == "Install the provider with `pip install labrecipe[excel]`."


@pytest.mark.parametrize(
    ("body", "code", "location"),
    [
        (
            """transforms:
  - id: forward
    operation: rolling
    input_stage: later
    output_stage: first
  - id: later
    operation: rolling
    output_stage: later
""",
            "STAGE_REFERENCE_UNKNOWN",
            "transforms.0.input_stage",
        ),
        (
            """transforms:
  - id: first
    operation: rolling
    output_stage: clean
  - id: duplicate
    operation: rolling
    output_stage: clean
""",
            "STAGE_OUTPUT_DUPLICATE",
            "transforms.1.output_stage",
        ),
        (
            """analyses:
  - id: result
    operation: summary
    stage: missing
""",
            "STAGE_REFERENCE_UNKNOWN",
            "analyses.0.stage",
        ),
    ],
)
def test_invalid_stage_references_are_deterministic(
    body: str, code: str, location: str
) -> None:
    document = load_recipe_bytes(recipe_bytes(body))

    with pytest.raises(RecipeValidationError) as caught:
        plan_recipe(document, registry=registry())

    assert caught.value.diagnostics[0].code == code
    assert caught.value.diagnostics[0].location == location


def test_valid_operations_record_provider_and_ordered_stages() -> None:
    document = load_recipe_bytes(
        recipe_bytes(
            """transforms:
  - id: clean
    operation: rolling
    output_stage: clean
    columns: [signal]
analyses:
  - id: stats
    operation: summary
    stage: clean
    columns: [signal]
figures:
  - id: plot
    operation: trace
    stage: clean
    columns: [time, signal]
    analyses: [stats]
"""
        )
    )

    result = plan_recipe(document, registry=registry())

    assert result.stages == ("raw", "clean")
    assert [operation.id for operation in result.operations] == ["clean", "stats", "plot"]
    assert all(operation.provider == "labrecipe" for operation in result.operations)
    assert result.resolved.providers[0].version == "0.1.0"
    assert '"delimiter":","' in result.canonical_json


def test_provider_version_changes_complete_resolved_identity() -> None:
    document = load_recipe_bytes(
        recipe_bytes(
            """transforms:
  - id: clean
    operation: rolling
    output_stage: clean
"""
        )
    )
    old = OperationRegistry(
        [RegistryEntry(OperationCategory.TRANSFORM, "rolling", version="1.0")]
    )
    new = OperationRegistry(
        [RegistryEntry(OperationCategory.TRANSFORM, "rolling", version="1.1")]
    )

    old_plan = plan_recipe(document, registry=old)
    new_plan = plan_recipe(document, registry=new)

    assert old_plan.recipe_hash == new_plan.recipe_hash
    assert old_plan.resolved_hash != new_plan.resolved_hash
    assert old_plan.resolved.providers[0].version == "1.0"
    assert new_plan.resolved.providers[0].version == "1.1"


def test_registry_rejects_category_name_collisions() -> None:
    operations = registry()

    with pytest.raises(ValueError, match="already registered"):
        operations.register(RegistryEntry(OperationCategory.TRANSFORM, "rolling"))
