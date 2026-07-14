from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
import yaml
from pydantic import BaseModel, ConfigDict

import labrecipe
import labrecipe.engine as engine
from labrecipe import (
    ExecutionMode,
    analyze_source,
    inspect_source,
    plan_recipe,
    run_recipe,
    validate_recipe,
)
from labrecipe.analyses.models import AnalysisResult, MetricRecord
from labrecipe.engine import EngineRequest
from labrecipe.randomness import OperationContext
from labrecipe.registry import AnalysisDescriptor, default_registry

SOURCE = b"time,signal\n0,0\n1,1\n2,2\n3,3\n4,4\n5,5\n"


def complete_recipe(tmp_path: Path) -> bytes:
    (tmp_path / "experiment.csv").write_bytes(SOURCE)
    return (Path(__file__).parent / "fixtures/recipe-complete.yaml").read_bytes()


def test_validate_plan_inspect_analyze_and_run_have_explicit_io_boundaries(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    recipe = complete_recipe(tmp_path)
    source = tmp_path / "experiment.csv"
    source.unlink()

    document = validate_recipe(recipe, recipe_directory=tmp_path)
    plan = plan_recipe(recipe, recipe_directory=tmp_path)
    assert document.resolved.source.path == "experiment.csv"
    assert plan.stages == ("raw", "smoothed")
    assert not (tmp_path / "recipe-default-output").exists()
    with pytest.raises(labrecipe.SourceNotFoundError):
        inspect_source(recipe, recipe_directory=tmp_path)

    source.write_bytes(SOURCE)
    inspected = inspect_source(recipe, recipe_directory=tmp_path)
    assert inspected.source_facts.byte_size == len(SOURCE)
    assert not (tmp_path / "recipe-default-output").exists()

    calls = 0
    original = engine.execute_science

    def counted(*args, **kwargs):
        nonlocal calls
        calls += 1
        return original(*args, **kwargs)

    monkeypatch.setattr(engine, "execute_science", counted)
    analyzed = analyze_source(recipe, recipe_directory=tmp_path)
    assert calls == 1
    assert not (tmp_path / "recipe-default-output").exists()

    explicit = tmp_path / "explicit-output"
    run = run_recipe(recipe, explicit, recipe_directory=tmp_path)
    assert calls == 2
    assert explicit.is_dir()
    assert not (tmp_path / "recipe-default-output").exists()
    assert run.manifest.identity.raw_sha256 == analyzed.source_facts.sha256
    assert run.manifest.identity.resolved_recipe_hash == analyzed.resolved_recipe_hash
    assert set(run.artifact_paths) == {
        "recipe.source.yaml",
        "recipe.resolved.json",
        "data/stages/raw.csv",
        "data/stages/raw.schema.json",
        "data/stages/smoothed.csv",
        "data/stages/smoothed.schema.json",
        "tables/metrics.csv",
        "tables/metrics.json",
        "tables/distribution_signal--distribution_bins.csv",
        "figures/distribution_plot.png",
        "figures/distribution_plot.svg",
        "figures/distribution_plot.pdf",
        "reports/quality.md",
        "reports/diagnostics.json",
        "manifest.json",
    }


def test_default_run_target_and_same_environment_rendering_are_deterministic(
    tmp_path: Path,
) -> None:
    recipe = complete_recipe(tmp_path)
    first = analyze_source(recipe, recipe_directory=tmp_path)
    np.random.seed(91)
    np.random.random(100)
    second = analyze_source(recipe, recipe_directory=tmp_path)
    first_assets = first.figures.figures[0].assets
    second_assets = second.figures.figures[0].assets
    assert [(item.format, item.data) for item in first_assets] == [
        (item.format, item.data) for item in second_assets
    ]
    assert first.figures.renderer == second.figures.renderer

    run = run_recipe(recipe, recipe_directory=tmp_path)
    assert (tmp_path / "recipe-default-output").is_dir()
    figure_records = [item for item in run.manifest.artifacts if item.kind == "figure"]
    assert figure_records
    assert dict(figure_records[0].evidence["renderer"])["matplotlib"]


class RandomParameters(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    variable: str
    resamples: int
    batches: int


def _random_columns(parameters: BaseModel) -> tuple[str, ...]:
    assert isinstance(parameters, RandomParameters)
    return (parameters.variable,)


def _random_analysis(snapshot, invocation, parameters, context: OperationContext):
    assert isinstance(parameters, RandomParameters)
    generator = context.require_generator()
    value = float(generator.normal())
    metadata = {item.name: item for item in snapshot.column_metadata}
    record = MetricRecord(
        analysis_id=invocation.spec.id,
        method="random_probe",
        source_stage=snapshot.stage,
        source_lineage_id=snapshot.lineage_id,
        columns=(parameters.variable,),
        units={parameters.variable: metadata[parameters.variable].unit},
        missing_policy="error",
        exclusion_policy="none",
        effective_n=len(snapshot.source_row_ids),
        experimental_unit="row",
        aggregation="rows",
        assumptions=("controlled operation RNG",),
        diagnostic_codes=(),
        group_key=(),
        replicate_key=(),
        source_row_ids=snapshot.source_row_ids,
        excluded_source_row_ids=(),
        metric="random_value",
        value=value,
    )
    return (
        AnalysisResult(
            analysis_id=invocation.spec.id,
            method="random_probe",
            source_stage=snapshot.stage,
            source_lineage_id=snapshot.lineage_id,
            columns=(parameters.variable,),
            units={parameters.variable: metadata[parameters.variable].unit},
            group_key=(),
            replicate_key=(),
            missing_policy="error",
            exclusion_policy="none",
            effective_n=len(snapshot.source_row_ids),
            experimental_unit="row",
            aggregation="rows",
            assumptions=("controlled operation RNG",),
            diagnostic_codes=(),
            source_row_ids=snapshot.source_row_ids,
            excluded_source_row_ids=(),
            records=(record,),
        ),
    )


def stochastic_recipe(operation_id: str) -> bytes:
    mapping = {
        "schema_version": 1,
        "random_seed": 42,
        "source": {"path": "experiment.csv", "format": "csv"},
        "columns": [
            {"name": "time", "role": "axis", "unit": "s"},
            {"name": "signal", "role": "signal", "unit": "V"},
        ],
        "analyses": [
            {
                "id": operation_id,
                "operation": "random_probe",
                "stage": "raw",
                "parameters": {
                    "variable": "signal",
                    "resamples": 8,
                    "batches": 2,
                },
            }
        ],
    }
    return yaml.safe_dump(mapping, sort_keys=False).encode()


def test_stochastic_context_is_scoped_repeatable_and_manifested(tmp_path: Path) -> None:
    (tmp_path / "experiment.csv").write_bytes(SOURCE)
    registry = default_registry()
    registry.register(
        AnalysisDescriptor(
            name="random_probe",
            parameter_model=RandomParameters,
            callable=_random_analysis,
            column_resolver=_random_columns,
            stochastic=True,
            rng_algorithm="normal-probe-v1",
            resample_parameter="resamples",
            batch_parameter="batches",
        )
    )
    recipe = stochastic_recipe("probe_a")
    first = analyze_source(recipe, recipe_directory=tmp_path, registry=registry)
    np.random.seed(999)
    np.random.random(1000)
    second = analyze_source(recipe, recipe_directory=tmp_path, registry=registry)
    different = analyze_source(
        stochastic_recipe("probe_b"), recipe_directory=tmp_path, registry=registry
    )
    first_value = first.analyses.results[0].records[0].value
    assert first_value == second.analyses.results[0].records[0].value
    assert first_value != different.analyses.results[0].records[0].value
    planned = next(item for item in first.plan.operations if item.id == "probe_a")
    assert planned.randomness is not None
    assert planned.randomness.resample_count == 8
    assert planned.randomness.batch_count == 2

    run = run_recipe(
        recipe,
        tmp_path / "random-run",
        recipe_directory=tmp_path,
        registry=registry,
    )
    step = next(item for item in run.manifest.steps if item.id == "probe_a")
    assert step.randomness == planned.randomness


def test_engine_request_mode_is_the_only_public_orchestration_switch(tmp_path: Path) -> None:
    recipe = complete_recipe(tmp_path)
    result = engine.execute(
        EngineRequest(ExecutionMode.PLAN, recipe, recipe_directory=tmp_path)
    )
    assert result == plan_recipe(recipe, recipe_directory=tmp_path)
