from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import pytest
from test_bundle import scientific_result

from labrecipe.artifacts import publish_bundle
from labrecipe.bundle import BundleAssembly, assemble_bundle
from labrecipe.errors import InventoryError, OutputExistsError, PublishError
from labrecipe.hashing import hash_bytes


def prepared(tmp_path: Path):
    source_root = tmp_path / "source"
    source_root.mkdir()
    result = scientific_result(source_root)
    return result, assemble_bundle(result), source_root / "data.csv"


def staging_paths(target: Path) -> list[Path]:
    return list(target.parent.glob(f".{target.name}.labrecipe-staging-*"))


def test_store_publishes_complete_hashed_manifest_last(tmp_path: Path) -> None:
    result, bundle, source = prepared(tmp_path)
    target = tmp_path / "run"

    run = publish_bundle(bundle, result, target, source_path=source)

    assert run.artifact_paths == (*bundle.paths, "manifest.json")
    assert target.is_dir()
    assert not staging_paths(target)
    manifest_bytes = (target / "manifest.json").read_bytes()
    assert run.manifest_sha256 == hash_bytes(manifest_bytes)
    manifest = json.loads(manifest_bytes)
    assert manifest["status"] == "complete"
    assert "manifest.json" not in {item["path"] for item in manifest["artifacts"]}
    for artifact in run.manifest.artifacts:
        content = (target / artifact.path).read_bytes()
        assert artifact.byte_size == len(content)
        assert artifact.sha256 == hash_bytes(content)


def test_existing_or_racing_target_is_never_changed(tmp_path: Path) -> None:
    result, bundle, source = prepared(tmp_path)
    existing = tmp_path / "existing"
    existing.mkdir()
    (existing / "sentinel").write_bytes(b"keep")
    with pytest.raises(OutputExistsError):
        publish_bundle(bundle, result, existing, source_path=source)
    assert (existing / "sentinel").read_bytes() == b"keep"

    racing = tmp_path / "racing"

    def race(event: str, path: Path | None) -> None:
        if event == "before_publish":
            assert path == racing
            racing.mkdir()
            (racing / "sentinel").write_bytes(b"race")

    with pytest.raises(OutputExistsError):
        publish_bundle(bundle, result, racing, source_path=source, fault_hook=race)
    assert (racing / "sentinel").read_bytes() == b"race"
    assert not staging_paths(racing)


@pytest.mark.parametrize(
    "event",
    [
        "before_staging",
        "after_staging",
        "before_write",
        "after_close",
        "before_hash",
        "before_inventory",
        "before_manifest",
        "after_manifest_write",
    ],
)
def test_faults_leave_no_target_or_staging(tmp_path: Path, event: str) -> None:
    result, bundle, source = prepared(tmp_path)
    target = tmp_path / f"run-{event}"

    def fail(current: str, _path: Path | None) -> None:
        if current == event:
            raise RuntimeError("injected")

    with pytest.raises(RuntimeError, match="injected"):
        publish_bundle(bundle, result, target, source_path=source, fault_hook=fail)
    assert not target.exists()
    assert not staging_paths(target)


def test_hash_mismatch_prevents_publication(tmp_path: Path) -> None:
    result, bundle, source = prepared(tmp_path)
    target = tmp_path / "run"
    changed = False

    def corrupt(event: str, path: Path | None) -> None:
        nonlocal changed
        if event == "after_write" and not changed:
            assert path is not None
            path.write_bytes(b"corrupt")
            changed = True

    with pytest.raises(InventoryError, match="differ"):
        publish_bundle(bundle, result, target, source_path=source, fault_hook=corrupt)
    assert not target.exists()
    assert not staging_paths(target)


def test_unsafe_inventory_and_target_paths_fail_before_writing(tmp_path: Path) -> None:
    result, bundle, source = prepared(tmp_path)
    first = bundle.artifacts[0]
    unsafe_spec = first.spec.model_copy(update={"path": "../escape"})
    unsafe = BundleAssembly((replace(first, spec=unsafe_spec), *bundle.artifacts[1:]))
    target = tmp_path / "unsafe"
    with pytest.raises(InventoryError, match="contained"):
        publish_bundle(unsafe, result, target, source_path=source)
    assert not target.exists()

    with pytest.raises(PublishError, match="absolute normalized"):
        publish_bundle(bundle, result, Path("relative"), source_path=source)
    overlap = tmp_path / "overlap-run"
    with pytest.raises(PublishError, match="overlap"):
        publish_bundle(bundle, result, overlap, source_path=tmp_path)


def test_symlink_parent_is_rejected(tmp_path: Path) -> None:
    result, bundle, source = prepared(tmp_path)
    real = tmp_path / "real"
    real.mkdir()
    alias = tmp_path / "alias"
    alias.symlink_to(real, target_is_directory=True)
    target = alias / "run"
    with pytest.raises(PublishError, match="symbolic link"):
        publish_bundle(bundle, result, target, source_path=source)
    assert not (real / "run").exists()
