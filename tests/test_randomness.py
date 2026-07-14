from __future__ import annotations

import numpy as np
import pytest

from labrecipe.errors import RecipeValidationError
from labrecipe.plan import plan_recipe
from labrecipe.randomness import RNG_DOMAIN, derive_operation_rng
from labrecipe.recipe.models import Recipe
from labrecipe.registry import OperationCategory, OperationRegistry, RegistryEntry


def test_same_operation_seed_yields_same_pcg64_sequence_and_record() -> None:
    first, first_record = derive_operation_rng(42, "analysis", "bootstrap")
    second, second_record = derive_operation_rng(42, "analysis", "bootstrap")

    assert first.bit_generator.__class__.__name__ == "PCG64"
    assert first.normal(size=8).tolist() == second.normal(size=8).tolist()
    assert first_record == second_record
    assert first_record.domain == RNG_DOMAIN
    assert len(first_record.derived_entropy_hex) == 64


def test_kind_and_operation_id_create_independent_streams() -> None:
    base, _ = derive_operation_rng(42, "analysis", "bootstrap-a")
    changed_id, _ = derive_operation_rng(42, "analysis", "bootstrap-b")
    changed_kind, _ = derive_operation_rng(42, "transform", "bootstrap-a")

    assert (
        base.integers(0, 2**31, size=8).tolist() != changed_id.integers(0, 2**31, size=8).tolist()
    )
    base_again, _ = derive_operation_rng(42, "analysis", "bootstrap-a")
    assert (
        base_again.integers(0, 2**31, size=8).tolist()
        != changed_kind.integers(0, 2**31, size=8).tolist()
    )


def test_global_numpy_random_state_does_not_affect_operation_stream() -> None:
    np.random.seed(7)
    np.random.random(100)
    first, _ = derive_operation_rng(9, "analysis", "resample")
    expected = first.random(5)
    np.random.seed(999)
    np.random.random(1000)
    second, _ = derive_operation_rng(9, "analysis", "resample")

    assert second.random(5).tolist() == expected.tolist()


def test_stochastic_operation_requires_seed_resample_and_batch_facts() -> None:
    with pytest.raises(RecipeValidationError) as missing_seed:
        derive_operation_rng(None, "analysis", "bootstrap")
    assert missing_seed.value.diagnostics[0].code == "RNG_SEED_REQUIRED"

    with pytest.raises(RecipeValidationError) as missing_facts:
        derive_operation_rng(1, "analysis", "bootstrap", stochastic=True)
    assert missing_facts.value.diagnostics[0].code == "RNG_FACTS_REQUIRED"

    _, record = derive_operation_rng(
        1,
        "analysis",
        "bootstrap",
        stochastic=True,
        algorithm="bootstrap-v1",
        provider="labrecipe",
        provider_version="0.1.0",
        resample_count=1000,
        batch_count=20,
    )
    assert record.resample_count == 1000
    assert record.batch_count == 20


def test_planning_stochastic_operation_fails_before_callable_and_records_rng() -> None:
    mapping = {
        "schema_version": 1,
        "source": {"path": "missing.csv", "format": "csv"},
        "columns": [
            {"name": "time", "role": "axis", "unit": "s"},
            {"name": "signal", "role": "signal", "unit": "V"},
        ],
        "transforms": [
            {
                "id": "bootstrap",
                "operation": "stochastic",
                "output_stage": "sampled",
                "parameters": {"resamples": 100, "batches": 4},
            }
        ],
    }
    registry = OperationRegistry(
        [
            RegistryEntry(
                OperationCategory.TRANSFORM,
                "stochastic",
                stochastic=True,
                rng_algorithm="bootstrap-v1",
                resample_parameter="resamples",
                batch_parameter="batches",
            )
        ]
    )
    with pytest.raises(RecipeValidationError) as missing_seed:
        plan_recipe(Recipe.model_validate(mapping), registry=registry)
    assert missing_seed.value.diagnostics[0].code == "RNG_SEED_REQUIRED"

    mapping["random_seed"] = 17
    planned = plan_recipe(Recipe.model_validate(mapping), registry=registry)
    record = planned.operations[0].randomness
    assert record is not None
    assert record.resample_count == 100
    assert record.batch_count == 4
