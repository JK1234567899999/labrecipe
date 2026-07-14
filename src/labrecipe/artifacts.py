"""Contained single-writer evidence-bundle publication."""

from __future__ import annotations

import ctypes
import errno
import os
import re
import shutil
import sys
import tempfile
from collections.abc import Callable, Sequence
from pathlib import Path

from .bundle import BundleAssembly
from .diagnostics import Diagnostic, DiagnosticSeverity
from .errors import InventoryError, OutputExistsError, PublishError
from .hashing import hash_bytes, hash_file
from .provenance import (
    ArtifactRecord,
    ArtifactSpec,
    Manifest,
    RunResult,
    build_manifest,
    validate_manifest,
)
from .science import ScientificRunResult
from .serialization import canonical_json_bytes

FaultHook = Callable[[str, Path | None], None]
NoReplacePublisher = Callable[[Path, Path], None]

_SAFE_COMPONENT = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*$")


def _diagnostic(
    code: str,
    message: str,
    location: str,
    hint: str,
) -> Diagnostic:
    return Diagnostic(
        code=code,
        severity=DiagnosticSeverity.ERROR,
        stage="artifact_store",
        message=message,
        location=location,
        count=1,
        details={},
        hint=hint,
    )


def _inventory_failure(code: str, message: str, location: str, hint: str) -> None:
    raise InventoryError(diagnostics=[_diagnostic(code, message, location, hint)])


def _publish_failure(
    code: str,
    message: str,
    location: str,
    hint: str,
    *,
    cause: BaseException | None = None,
) -> None:
    error = PublishError(diagnostics=[_diagnostic(code, message, location, hint)])
    if cause is None:
        raise error
    raise error from cause


def _output_exists(target: Path, *, cause: BaseException | None = None) -> None:
    error = OutputExistsError(
        diagnostics=[
            _diagnostic(
                "ARTIFACT_TARGET_EXISTS",
                "The output target already exists and will not be overwritten.",
                target.as_posix(),
                "Choose a new nonexistent absolute output directory.",
            )
        ]
    )
    if cause is None:
        raise error
    raise error from cause


def _call_hook(hook: FaultHook | None, event: str, path: Path | None = None) -> None:
    if hook is not None:
        hook(event, path)


def _contains_symlink(path: Path) -> bool:
    current = Path(path.anchor)
    for part in path.parts[1:]:
        current /= part
        if os.path.lexists(current) and current.is_symlink():
            return True
    return False


def _paths_overlap(first: Path, second: Path) -> bool:
    return first == second or first in second.parents or second in first.parents


def _validate_target(target: Path, source_path: Path | None) -> Path:
    if not target.is_absolute() or target != Path(os.path.normpath(target)):
        _publish_failure(
            "ARTIFACT_TARGET_NOT_NORMALIZED",
            "Output target must be an absolute normalized path.",
            target.as_posix(),
            "Resolve the output path before publication.",
        )
    if _contains_symlink(target.parent):
        _publish_failure(
            "ARTIFACT_TARGET_SYMLINK",
            "Output target parentage contains a symbolic link.",
            target.as_posix(),
            "Use a real, non-symlink directory hierarchy.",
        )
    if not target.parent.exists() or not target.parent.is_dir():
        _publish_failure(
            "ARTIFACT_TARGET_PARENT_MISSING",
            "Output target parent must already exist as a directory.",
            target.parent.as_posix(),
            "Create and verify the parent directory before the run.",
        )
    if os.path.lexists(target):
        _output_exists(target)
    normalized = target.resolve(strict=False)
    if normalized != target:
        _publish_failure(
            "ARTIFACT_TARGET_ALIAS",
            "Output target is not the normalized physical path.",
            target.as_posix(),
            "Use the resolved physical target path.",
        )
    if source_path is not None:
        source = source_path.resolve(strict=False)
        if _paths_overlap(source, normalized):
            _publish_failure(
                "ARTIFACT_SOURCE_TARGET_OVERLAP",
                "Input source and output target overlap.",
                target.as_posix(),
                "Choose an output directory outside the input path.",
            )
    return normalized


def validate_publish_target(
    target: str | Path,
    *,
    source_path: str | Path | None = None,
) -> Path:
    """Preflight a final target without allocating or writing any path."""

    source = None if source_path is None else Path(source_path)
    return _validate_target(Path(target), source)


def _validate_relative_path(value: str) -> tuple[str, ...]:
    parts = tuple(value.split("/"))
    if (
        not value
        or value.startswith("/")
        or "\\" in value
        or any(part in {"", ".", ".."} for part in parts)
        or any(_SAFE_COMPONENT.fullmatch(part) is None for part in parts)
    ):
        _inventory_failure(
            "ARTIFACT_PATH_UNSAFE",
            f"Artifact path {value!r} is not a contained controlled path.",
            value or "artifacts",
            "Use only safe relative path components without aliases or traversal.",
        )
    if value == "manifest.json":
        _inventory_failure(
            "ARTIFACT_MANIFEST_PREDECLARED",
            "manifest.json must be created last by the artifact store.",
            value,
            "Exclude manifest.json from the non-manifest bundle assembly.",
        )
    return parts


def _validate_assembly(assembly: BundleAssembly) -> None:
    paths = [item.spec.path for item in assembly.artifacts]
    ids = [item.spec.id for item in assembly.artifacts]
    for path in paths:
        _validate_relative_path(path)
    if len(paths) != len(set(paths)) or len(paths) != len({path.casefold() for path in paths}):
        _inventory_failure(
            "ARTIFACT_PATH_COLLISION",
            "Artifact paths collide exactly or under case normalization.",
            "artifacts",
            "Use one globally unique controlled path per artifact.",
        )
    if len(ids) != len(set(ids)):
        _inventory_failure(
            "ARTIFACT_ID_COLLISION",
            "Artifact IDs are not globally unique.",
            "artifacts",
            "Use one globally unique ID per artifact.",
        )


def _mkdir_contained(root: Path, parts: Sequence[str]) -> Path:
    current = root
    for part in parts:
        current /= part
        if os.path.lexists(current):
            if current.is_symlink() or not current.is_dir():
                _publish_failure(
                    "ARTIFACT_COMPONENT_UNSAFE",
                    "An artifact parent component is not a real directory.",
                    current.as_posix(),
                    "Remove path aliases and non-directory components.",
                )
        else:
            current.mkdir(mode=0o700)
    return current


def _write_once(path: Path, data: bytes, hook: FaultHook | None) -> None:
    flags = os.O_CREAT | os.O_EXCL | os.O_WRONLY
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    _call_hook(hook, "before_write", path)
    try:
        descriptor = os.open(path, flags, 0o600)
        with os.fdopen(descriptor, "wb") as handle:
            written = handle.write(data)
            if written != len(data):
                _publish_failure(
                    "ARTIFACT_WRITE_SHORT",
                    "Artifact write did not consume the complete payload.",
                    path.as_posix(),
                    "Retry the run on a healthy local filesystem.",
                )
            handle.flush()
            os.fsync(handle.fileno())
            _call_hook(hook, "after_write", path)
    except FileExistsError as exc:
        _publish_failure(
            "ARTIFACT_FILE_EXISTS",
            "An artifact file appeared inside private staging.",
            path.as_posix(),
            "Inspect the parent filesystem for interference.",
            cause=exc,
        )
    except OSError as exc:
        _publish_failure(
            "ARTIFACT_WRITE_FAILED",
            f"Artifact bytes could not be written and closed: {exc}.",
            path.as_posix(),
            "Check local filesystem permissions and capacity.",
            cause=exc,
        )
    _call_hook(hook, "after_close", path)


def _disk_record(spec: ArtifactSpec, path: Path, expected: bytes) -> ArtifactRecord:
    byte_size = path.stat().st_size
    sha256 = hash_file(path)
    if byte_size != len(expected) or sha256 != hash_bytes(expected):
        _inventory_failure(
            "ARTIFACT_POST_WRITE_MISMATCH",
            "Closed artifact bytes differ from the assembled payload.",
            spec.path,
            "Publish only exact closed and re-hashed artifact bytes.",
        )
    return ArtifactRecord.model_validate(
        {
            **spec.model_dump(mode="python"),
            "byte_size": byte_size,
            "sha256": sha256,
        }
    )


def _disk_payloads(root: Path, paths: Sequence[str]) -> dict[str, bytes]:
    return {path: (root / path).read_bytes() for path in paths}


def _actual_files(root: Path) -> set[str]:
    return {
        path.relative_to(root).as_posix()
        for path in root.rglob("*")
        if path.is_file()
    }


def _renameat2_no_replace(source: Path, target: Path) -> None:
    libc = ctypes.CDLL(None, use_errno=True)
    function = getattr(libc, "renameat2", None)
    if function is None:
        _publish_failure(
            "ARTIFACT_ATOMIC_PRIMITIVE_UNAVAILABLE",
            "renameat2(RENAME_NOREPLACE) is unavailable.",
            target.as_posix(),
            "Use a supported Linux filesystem and C library.",
        )
    function.argtypes = [
        ctypes.c_int,
        ctypes.c_char_p,
        ctypes.c_int,
        ctypes.c_char_p,
        ctypes.c_uint,
    ]
    function.restype = ctypes.c_int
    result = function(
        -100,
        os.fsencode(source),
        -100,
        os.fsencode(target),
        1,
    )
    if result == 0:
        return
    error_number = ctypes.get_errno()
    if error_number in {errno.EEXIST, errno.ENOTEMPTY}:
        _output_exists(target, cause=OSError(error_number, os.strerror(error_number)))
    _publish_failure(
        "ARTIFACT_ATOMIC_PUBLISH_FAILED",
        f"renameat2(RENAME_NOREPLACE) failed: {os.strerror(error_number)}.",
        target.as_posix(),
        "Use a supported same-filesystem target parent.",
        cause=OSError(error_number, os.strerror(error_number)),
    )


def _renamex_no_replace(source: Path, target: Path) -> None:
    libc = ctypes.CDLL(None, use_errno=True)
    function = getattr(libc, "renamex_np", None)
    if function is None:
        _publish_failure(
            "ARTIFACT_ATOMIC_PRIMITIVE_UNAVAILABLE",
            "renamex_np(RENAME_EXCL) is unavailable.",
            target.as_posix(),
            "Use a supported macOS filesystem and C library.",
        )
    function.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_uint]
    function.restype = ctypes.c_int
    result = function(os.fsencode(source), os.fsencode(target), 0x00000004)
    if result == 0:
        return
    error_number = ctypes.get_errno()
    if error_number in {errno.EEXIST, errno.ENOTEMPTY}:
        _output_exists(target, cause=OSError(error_number, os.strerror(error_number)))
    _publish_failure(
        "ARTIFACT_ATOMIC_PUBLISH_FAILED",
        f"renamex_np(RENAME_EXCL) failed: {os.strerror(error_number)}.",
        target.as_posix(),
        "Use a supported same-filesystem target parent.",
        cause=OSError(error_number, os.strerror(error_number)),
    )


def _move_file_no_replace(source: Path, target: Path) -> None:
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    function = kernel32.MoveFileExW
    function.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_uint]
    function.restype = ctypes.c_int
    if function(str(source), str(target), 0x00000008):
        return
    error_number = ctypes.get_last_error()
    if error_number in {80, 183}:
        _output_exists(target, cause=OSError(error_number, "target exists"))
    _publish_failure(
        "ARTIFACT_ATOMIC_PUBLISH_FAILED",
        f"MoveFileExW without replacement failed with error {error_number}.",
        target.as_posix(),
        "Use a supported same-volume target parent.",
        cause=OSError(error_number, "MoveFileExW failed"),
    )


def atomic_publish_no_replace(source: Path, target: Path) -> None:
    """Publish a same-parent directory with a proven OS no-replace primitive."""

    if sys.platform.startswith("linux"):
        _renameat2_no_replace(source, target)
    elif sys.platform == "darwin":
        _renamex_no_replace(source, target)
    elif os.name == "nt":
        _move_file_no_replace(source, target)
    else:
        _publish_failure(
            "ARTIFACT_ATOMIC_PRIMITIVE_UNAVAILABLE",
            "No proven atomic no-replace directory primitive is available.",
            target.as_posix(),
            "Run on supported Linux, macOS, or Windows storage.",
        )


def publish_bundle(
    assembly: BundleAssembly,
    result: ScientificRunResult,
    target: str | Path,
    *,
    source_path: str | Path | None = None,
    fault_hook: FaultHook | None = None,
    no_replace: NoReplacePublisher = atomic_publish_no_replace,
) -> RunResult:
    """Validate, stage, manifest, and atomically publish one evidence bundle."""

    destination = validate_publish_target(target, source_path=source_path)
    _validate_assembly(assembly)
    _call_hook(fault_hook, "before_staging", destination)

    staging: Path | None = None
    published = False
    try:
        staging = Path(
            tempfile.mkdtemp(
                prefix=f".{destination.name}.labrecipe-staging-",
                dir=destination.parent,
            )
        )
        staging.chmod(0o700)
        _call_hook(fault_hook, "after_staging", staging)

        records: list[ArtifactRecord] = []
        for item in assembly.artifacts:
            parts = _validate_relative_path(item.spec.path)
            parent = _mkdir_contained(staging, parts[:-1])
            artifact_path = parent / parts[-1]
            try:
                artifact_path.resolve(strict=False).relative_to(staging)
            except ValueError:
                _inventory_failure(
                    "ARTIFACT_PATH_ESCAPE",
                    "Artifact path escapes private staging.",
                    item.spec.path,
                    "Use only controlled relative artifact paths.",
                )
            _write_once(artifact_path, item.data, fault_hook)
            _call_hook(fault_hook, "before_hash", artifact_path)
            records.append(_disk_record(item.spec, artifact_path, item.data))
            _call_hook(fault_hook, "after_hash", artifact_path)

        _call_hook(fault_hook, "before_inventory", staging)
        expected_paths = set(assembly.paths)
        if _actual_files(staging) != expected_paths:
            _inventory_failure(
                "ARTIFACT_DISK_INVENTORY_MISMATCH",
                "Staged files do not match the exact assembled inventory.",
                staging.as_posix(),
                "Create every and only declared non-manifest artifact.",
            )
        payloads = _disk_payloads(staging, assembly.paths)
        _call_hook(fault_hook, "before_manifest", staging)
        manifest = build_manifest(result, records, assembly.specs)
        validate_manifest(
            manifest,
            expected_specs=assembly.specs,
            artifact_payloads=payloads,
        )
        manifest_bytes = canonical_json_bytes(manifest.as_record())
        manifest_path = staging / "manifest.json"
        _write_once(manifest_path, manifest_bytes, fault_hook)
        _call_hook(fault_hook, "after_manifest_write", manifest_path)
        stored_manifest_bytes = manifest_path.read_bytes()
        if stored_manifest_bytes != manifest_bytes:
            _inventory_failure(
                "ARTIFACT_MANIFEST_BYTES_MISMATCH",
                "Closed manifest bytes differ from canonical manifest bytes.",
                "manifest.json",
                "Publish only the canonical validated manifest.",
            )
        stored_manifest = Manifest.model_validate_json(stored_manifest_bytes)
        validate_manifest(
            stored_manifest,
            expected_specs=assembly.specs,
            artifact_payloads=_disk_payloads(staging, assembly.paths),
        )
        if stored_manifest.as_record() != manifest.as_record():
            _inventory_failure(
                "ARTIFACT_MANIFEST_REREAD_MISMATCH",
                "Re-read manifest differs from the validated manifest.",
                "manifest.json",
                "Publish only the exact re-read validated manifest.",
            )
        if _actual_files(staging) != {*expected_paths, "manifest.json"}:
            _inventory_failure(
                "ARTIFACT_FINAL_INVENTORY_MISMATCH",
                "Final staging inventory is not exact.",
                staging.as_posix(),
                "Keep only declared artifacts and manifest.json.",
            )
        _call_hook(fault_hook, "before_publish", destination)
        no_replace(staging, destination)
        published = True
        return RunResult(
            manifest=stored_manifest,
            manifest_sha256=hash_bytes(stored_manifest_bytes),
            artifact_paths=(*assembly.paths, "manifest.json"),
        )
    finally:
        if staging is not None and not published and os.path.lexists(staging):
            shutil.rmtree(staging, ignore_errors=True)
