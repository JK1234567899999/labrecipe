from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import pandas as pd

from labrecipe.provenance import Manifest, validate_manifest
from labrecipe.recipe.models import NumericTolerance
from labrecipe.serialization import EquivalencePolicy, validate_equivalence

PROJECT = Path(__file__).parents[1]
EXAMPLES = PROJECT / "examples"


def load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_bytes())


def load_expected(example_id: str) -> dict[str, Any]:
    return load_json(EXAMPLES / example_id / "expected.json")


def source_path(example_id: str) -> Path:
    manifest = load_json(EXAMPLES / "data_manifest.json")
    record = next(item for item in manifest["datasets"] if item["id"] == example_id)
    return EXAMPLES / record["path"]


def source_record(example_id: str) -> dict[str, Any]:
    manifest = load_json(EXAMPLES / "data_manifest.json")
    return next(item for item in manifest["datasets"] if item["id"] == example_id)


def read_manifest(bundle: Path) -> Manifest:
    return Manifest.model_validate_json((bundle / "manifest.json").read_bytes())


def _diagnostics(manifest: Manifest) -> list[dict[str, Any]]:
    return [
        {"code": item.code, "severity": item.severity.value, "count": item.count}
        for item in manifest.diagnostics
    ]


def _masks(manifest: Manifest) -> list[dict[str, Any]]:
    return [
        {
            "step": step.id,
            "kind": mask["kind"],
            "column": mask["column"],
            "group": dict(mask["group_key"]),
            "source_row_ids": list(mask["source_row_ids"]),
        }
        for step in manifest.steps
        for mask in step.masks
    ]


def _metric_records(bundle: Path) -> list[dict[str, Any]]:
    return load_json(bundle / "tables/metrics.json")["records"]


def _metric_match(
    records: list[dict[str, Any]], expected: dict[str, Any]
) -> dict[str, Any]:
    matches = [
        record
        for record in records
        if record["analysis_id"] == expected["analysis_id"]
        and record["metric"] == expected["metric"]
        and record["group_key"] == expected["group"]
        and record["replicate_key"] == expected["replicate"]
    ]
    assert len(matches) == 1, expected
    return matches[0]


def _assert_metric(record: dict[str, Any], expected: dict[str, Any]) -> None:
    assert record["units"]["value"] == expected["unit"]
    assert record["effective_n"] == expected["effective_n"]
    assert record["source_stage"] == expected["source_stage"]
    if "experimental_unit" in expected:
        assert record["experimental_unit"] == expected["experimental_unit"]
    for field in ("source_row_ids", "excluded_source_row_ids"):
        if field in expected:
            assert record[field] == expected[field]

    reference_values = expected["value"]
    candidate_values = record["value"]
    if not isinstance(reference_values, list):
        reference_values = [reference_values]
        candidate_values = [candidate_values]
    reference = pd.DataFrame({"value": reference_values}, dtype=float)
    candidate = pd.DataFrame({"value": candidate_values}, dtype=float)
    schema = {
        "analysis_id": expected["analysis_id"],
        "metric": expected["metric"],
        "unit": expected["unit"],
        "group": expected["group"],
        "replicate": expected["replicate"],
    }
    validate_equivalence(
        reference,
        candidate,
        EquivalencePolicy(
            artifact_id=(
                f"expected:{expected['analysis_id']}:{expected['metric']}:"
                f"{expected['group']}:{expected['replicate']}"
            ),
            numeric_tolerances={
                "value": NumericTolerance(
                    rtol=float(expected["rtol"]),
                    atol=float(expected["atol"]),
                )
            },
        ),
        reference_schema=schema,
        candidate_schema=schema,
    )


def _assert_dirty_source_evidence(bundle: Path, expected: dict[str, Any]) -> None:
    diagnostics = read_manifest(bundle).diagnostics
    by_code = {item.code: item for item in diagnostics}
    evidence = expected["source_evidence"]
    assert [
        item["logical_record"]
        for item in by_code["COLUMN_MISSING_VALUES"].details["source_locations"]
    ] == evidence["missing_source_row_ids"]
    assert [
        item["logical_record"]
        for item in by_code["COLUMN_NONFINITE_VALUES"].details["source_locations"]
    ] == evidence["positive_infinity_source_row_ids"]
    assert [
        item["logical_record"]
        for item in by_code["AXIS_NON_MONOTONIC"].details["source_locations"]
    ] == evidence["nonmonotonic_source_row_ids"]
    assert [
        item["logical_record"]
        for item in by_code["AXIS_GAP"].details["source_locations"]
    ] == evidence["gap_right_source_row_ids"]

    raw = pd.read_csv(bundle / "data/stages/raw.csv", keep_default_na=False, na_values=[""])
    schema = load_json(bundle / "data/stages/raw.schema.json")
    raw["source_row_id"] = schema["source_row_ids"]
    duplicate = raw.duplicated(
        subset=["device", "replicate", "time_s"], keep=False
    )
    assert raw.loc[duplicate, "source_row_id"].tolist() == evidence[
        "duplicate_source_row_ids"
    ]


def assert_example_bundle(example_id: str, bundle: Path) -> Manifest:
    expected = load_expected(example_id)
    manifest = read_manifest(bundle)
    actual_files = {
        path.relative_to(bundle).as_posix() for path in bundle.rglob("*") if path.is_file()
    }
    assert actual_files == set(expected["required_artifacts"])
    assert list(manifest.artifacts) and [item.path for item in manifest.artifacts] == [
        path for path in expected["required_artifacts"] if path != "manifest.json"
    ]
    payloads = {item.path: (bundle / item.path).read_bytes() for item in manifest.artifacts}
    validate_manifest(manifest, artifact_payloads=payloads)
    for item in manifest.artifacts:
        content = payloads[item.path]
        assert item.byte_size == len(content)
        assert item.sha256 == hashlib.sha256(content).hexdigest()

    source_meta = source_record(example_id)
    assert manifest.identity.raw_sha256 == source_meta["sha256"]
    assert manifest.source["facts"]["byte_size"] == source_meta["byte_size"]
    recipe = EXAMPLES / example_id / "recipe.yaml"
    assert manifest.identity.submitted_recipe_hash == hashlib.sha256(
        recipe.read_bytes()
    ).hexdigest()
    assert _diagnostics(manifest) == expected["diagnostics"]
    assert _masks(manifest) == expected["masks"]

    records = _metric_records(bundle)
    for metric in expected["metrics"]:
        _assert_metric(_metric_match(records, metric), metric)

    stages = {metric["source_stage"] for metric in expected["metrics"]}
    for stage in stages:
        schema = load_json(bundle / f"data/stages/{stage}.schema.json")
        assert schema["group_columns"] == expected["groups"]["group_columns"]
        assert schema["replicate_columns"] == expected["groups"]["replicate_columns"]
        if expected["groups"].get("groups"):
            assert sorted({tuple(item.values()) for item in schema["group_labels"]}) == [
                (value,) for value in expected["groups"]["groups"]
            ]
        if expected["groups"].get("replicates"):
            assert sorted({tuple(item.values()) for item in schema["replicate_labels"]}) == [
                (value,) for value in expected["groups"]["replicates"]
            ]

    for reference in expected["lineage_references"]:
        artifact = next(
            item for item in manifest.artifacts if item.path.endswith(reference["artifact"])
        )
        assert any(
            item.stage == reference["stage"]
            and list(item.columns) == reference["columns"]
            and item.raw_sha256 == manifest.identity.raw_sha256
            and item.resolved_recipe_hash == manifest.identity.resolved_recipe_hash
            for item in artifact.source_references
        )

    figure = next(item for item in manifest.artifacts if item.kind == "figure")
    figure_expected = expected["figure"]
    assert figure.generator_id == figure_expected["id"]
    assert figure.evidence["spec"]["source_stages"] == figure_expected["source_stages"]
    assert figure.evidence["spec"]["x_column"] == figure_expected["x_column"]
    assert figure.evidence["spec"]["y_columns"] == figure_expected["y_columns"]
    assert [item["stage"] for item in figure.evidence["plot"]["data_references"]] == (
        figure_expected["source_stages"]
    )
    if example_id == "dirty_time_series":
        _assert_dirty_source_evidence(bundle, expected)
    if "parser" in expected:
        for key, value in expected["parser"].items():
            assert manifest.source["parser"][key] == value
    return manifest


def assert_api_cli_equivalent(api: Manifest, cli: Manifest) -> None:
    assert api.identity == cli.identity
    assert api.source == cli.source
    assert api.recipe == cli.recipe
    assert api.resolved_plan == cli.resolved_plan
    assert api.steps == cli.steps
    assert api.diagnostics == cli.diagnostics
    assert api.environment == cli.environment

    def scientific_inventory(manifest: Manifest) -> list[dict[str, Any]]:
        records = []
        for item in manifest.artifacts:
            record = item.model_dump(mode="json", exclude_none=False)
            if item.kind == "figure":
                record.pop("sha256")
                record.pop("byte_size")
            records.append(record)
        return records

    assert scientific_inventory(api) == scientific_inventory(cli)
