from __future__ import annotations

import copy
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import yaml

import labrecipe
from labrecipe import (
    OperationCategory,
    OperationRegistry,
    RecipeValidationError,
    TransformError,
    UnknownOperationError,
    default_registry,
    load_recipe,
    plan_recipe,
    transform_source,
)
from labrecipe.registry import TransformDescriptor
from labrecipe.transforms.builtins import builtin_transform_descriptors

FIXTURES = Path(__file__).parent / "fixtures"
RECIPE_PATH = FIXTURES / "recipe-transforms.yaml"
SOURCE_PATH = FIXTURES / "grouped-transform.csv"

STABLE_NAMES = (
    "missing.handle",
    "select.crop",
    "sort.stable",
    "duplicates.handle",
    "column.rename",
    "unit.convert",
    "smooth.rolling",
    "smooth.savgol",
    "signal.detrend",
    "filter.butterworth",
    "normalize.reference",
    "normalize.range",
    "baseline.polynomial",
    "baseline.rolling_quantile",
)


def recipe_mapping() -> dict[str, object]:
    loaded = yaml.safe_load(RECIPE_PATH.read_text(encoding="utf-8"))
    assert isinstance(loaded, dict)
    return loaded


def recipe_bytes(mapping: dict[str, object]) -> bytes:
    return yaml.safe_dump(mapping, sort_keys=False).encode("utf-8")


def test_default_registry_contains_exact_deterministic_phase_two_protocol() -> None:
    first = default_registry()
    second = default_registry()
    first_entries = tuple(
        entry
        for (category, _), entry in first.entries.items()
        if category is OperationCategory.TRANSFORM
    )
    second_names = tuple(
        name
        for category, name in second.entries
        if category is OperationCategory.TRANSFORM
    )

    assert tuple(entry.name for entry in first_entries) == STABLE_NAMES
    assert second_names == STABLE_NAMES
    assert len(first_entries) == 14
    assert all(isinstance(entry, TransformDescriptor) for entry in first_entries)
    assert all(entry.version and entry.api_version == "1" for entry in first_entries)
    assert all(entry.parameter_model.model_config["strict"] for entry in first_entries)
    assert all(entry.provider for entry in first_entries)
    with pytest.raises(ValueError, match="already registered"):
        first.register(first_entries[0])


def test_default_planner_records_effective_defaults_and_provider_versions() -> None:
    plan = plan_recipe(RECIPE_PATH)

    assert [item.name for item in plan.operations] == [
        "missing.handle",
        "unit.convert",
        "smooth.rolling",
        "filter.butterworth",
        "normalize.range",
        "baseline.polynomial",
    ]
    assert all(item.provider and item.provider_version for item in plan.operations)
    assert plan.operations[0].parameters["method"] == "linear"
    assert plan.operations[0].parameters["limit_area"] == "inside"
    assert plan.operations[1].parameters["overwrite"] is False
    assert plan.operations[3].parameters["pad_length"] is None
    assert plan.operations[-1].parameters["fit_ranges"] is None
    assert plan.stages == (
        "raw",
        "interpolated",
        "converted",
        "smoothed",
        "filtered",
        "normalized",
        "baselined",
    )


def test_grouped_dirty_recipe_runs_complete_immutable_evidence_path() -> None:
    source_bytes = SOURCE_PATH.read_bytes()
    source_mtime = SOURCE_PATH.stat().st_mtime_ns
    result = transform_source(RECIPE_PATH)
    original_frames = {
        name: result.stages[name].to_frame() for name in result.stages.names
    }

    assert result.stages.names == (
        "raw",
        "interpolated",
        "converted",
        "smoothed",
        "filtered",
        "normalized",
        "baselined",
    )
    assert result.final_stage == "baselined"
    assert [record.step_id for record in result.records] == [
        "fill_gap",
        "convert_current",
        "smooth_current",
        "filter_current",
        "normalize_current",
        "subtract_baseline",
    ]
    assert [record.row_delta for record in result.records] == [0, 0, 0, 0, 0, 0]
    assert [record.column_delta for record in result.records] == [0, 1, 1, 1, 1, 2]
    assert all(
        record.input_group_count == record.output_group_count == 2
        for record in result.records
    )
    assert all(
        record.input_replicate_count == record.output_replicate_count == 2
        for record in result.records
    )
    assert result.diagnostics == ()

    interpolated = result.stages["interpolated"].to_frame()
    assert interpolated.loc[8, "current_mA"] == pytest.approx(140.0)
    assert interpolated.loc[9, "current_mA"] == pytest.approx(240.0)
    np.testing.assert_allclose(
        result.stages["converted"].to_frame()["current_A"],
        interpolated["current_mA"] / 1000.0,
    )
    normalized = result.stages["normalized"].to_frame()
    for _, partition in normalized.groupby(["group", "replicate"], sort=False):
        assert partition["current_normalized"].min() == pytest.approx(0.0)
        assert partition["current_normalized"].max() == pytest.approx(1.0)
    final = result.stages["baselined"].to_frame()
    assert final[["estimated_baseline", "current_corrected"]].notna().all().all()
    units = dict(result.records[-1].output_units)
    assert units["current_A"] == "A"
    assert units["current_smooth_A"] == "A"
    assert units["current_filtered_A"] == "A"
    assert units["current_normalized"] is None
    assert units["estimated_baseline"] is None
    assert units["current_corrected"] is None

    missing_masks = result.records[0].masks
    assert [(mask.kind, mask.source_row_ids) for mask in missing_masks] == [
        ("missing", (9,)),
        ("imputed", (9,)),
        ("missing", (10,)),
        ("imputed", (10,)),
    ]
    assert result.records[0].evidence[0].values["filled_maximum_axis_gap"] == 2.0
    assert result.records[2].evidence[0].values["window_duration_axis_units"] == 3.0
    assert result.records[3].evidence[0].values["effective_sampling_frequency"] == 1.0
    assert result.records[3].evidence[0].values["effective_cutoffs"] == (0.2,)
    assert result.records[4].evidence[0].values["denominator_count"] == 9
    assert result.records[5].evidence[0].values["fit_count"] == 9
    assert result.records[5].evidence[0].values["rank"] == 2
    assert all(record.provider_version for record in result.records)

    for record in result.records:
        assert record.input_lineage_id == result.stages[record.input_stage].lineage_id
        assert record.output_lineage_id == result.stages[record.output_stage].lineage_id
    changed = result.stages["baselined"].to_frame()
    changed.loc[:, "current_corrected"] = 999.0
    for name, expected in original_frames.items():
        pd.testing.assert_frame_equal(result.stages[name].to_frame(), expected)
    assert SOURCE_PATH.read_bytes() == source_bytes
    assert SOURCE_PATH.stat().st_mtime_ns == source_mtime


def test_repeated_loaded_recipe_run_has_identical_lineage_and_tolerant_values() -> None:
    document = load_recipe(RECIPE_PATH)
    first = transform_source(document)
    second = transform_source(document)

    assert first.stages.names == second.stages.names
    assert [record.output_lineage_id for record in first.records] == [
        record.output_lineage_id for record in second.records
    ]
    assert [record.as_record() for record in first.records] == [
        record.as_record() for record in second.records
    ]
    for name in first.stages.names:
        pd.testing.assert_frame_equal(
            first.stages[name].to_frame(),
            second.stages[name].to_frame(),
            check_exact=False,
            rtol=1e-12,
            atol=1e-14,
        )


@pytest.mark.parametrize(
    ("mutation", "code"),
    [
        ("unknown_parameter", "OPERATION_PARAMETERS_INVALID"),
        ("missing_stage", "STAGE_REFERENCE_UNKNOWN"),
        ("missing_column", "COLUMN_REFERENCE_UNKNOWN"),
        ("duplicate_stage", "STAGE_OUTPUT_DUPLICATE"),
    ],
)
def test_static_failures_are_rejected_before_source_execution(
    mutation: str, code: str, tmp_path: Path
) -> None:
    mapping = copy.deepcopy(recipe_mapping())
    mapping["source"]["path"] = "does-not-exist.csv"  # type: ignore[index]
    transforms = mapping["transforms"]
    assert isinstance(transforms, list)
    if mutation == "unknown_parameter":
        transforms[0]["parameters"]["automatic"] = True
    elif mutation == "missing_stage":
        transforms[1]["input_stage"] = "absent"
    elif mutation == "missing_column":
        transforms[4]["parameters"]["input_column"] = "absent"
    else:
        transforms[1]["output_stage"] = "interpolated"

    with pytest.raises(RecipeValidationError) as caught:
        plan_recipe(recipe_bytes(mapping), recipe_directory=tmp_path)

    assert caught.value.diagnostics[0].code == code
    assert not (tmp_path / "does-not-exist.csv").exists()


def test_missing_provider_is_rejected_before_parameters_or_source_access(
    tmp_path: Path,
) -> None:
    descriptors = tuple(
        replace(item, provider_import="labrecipe_provider_that_does_not_exist")
        if item.name == "smooth.rolling"
        else item
        for item in builtin_transform_descriptors()
    )
    registry = OperationRegistry(descriptors)
    mapping = recipe_mapping()
    mapping["source"]["path"] = "does-not-exist.csv"  # type: ignore[index]

    with pytest.raises(UnknownOperationError) as caught:
        plan_recipe(
            recipe_bytes(mapping), recipe_directory=tmp_path, registry=registry
        )

    assert caught.value.diagnostics[0].code == "OPERATION_PROVIDER_UNAVAILABLE"
    assert not (tmp_path / "does-not-exist.csv").exists()


def test_late_scientific_failure_publishes_no_failed_stage_or_mutation() -> None:
    source_bytes = SOURCE_PATH.read_bytes()
    mapping = recipe_mapping()
    transforms = mapping["transforms"]
    assert isinstance(transforms, list)
    transforms[-1]["parameters"]["degree"] = 20

    with pytest.raises(TransformError) as caught:
        transform_source(recipe_bytes(mapping), recipe_directory=FIXTURES)

    assert caught.value.step_id == "subtract_baseline"
    assert caught.value.diagnostics[0].code == "BASELINE_FIT_INSUFFICIENT"
    assert caught.value.stage_store.names == (
        "raw",
        "interpolated",
        "converted",
        "smoothed",
        "filtered",
        "normalized",
    )
    assert len(caught.value.records) == 5
    raw = caught.value.stage_store["raw"].to_frame()
    assert raw.loc[8:9, "current_mA"].isna().all()
    raw.loc[:, "current_mA"] = -1.0
    assert caught.value.stage_store["raw"].to_frame().loc[8:9, "current_mA"].isna().all()
    assert SOURCE_PATH.read_bytes() == source_bytes


def test_phase_two_public_names_are_exported() -> None:
    for name in (
        "transform_source",
        "TransformRunResult",
        "TransformRecord",
        "FrameSnapshot",
        "StageStore",
        "PointMask",
        "MethodEvidence",
        "TransformError",
    ):
        assert name in labrecipe.__all__
        assert getattr(labrecipe, name) is not None
