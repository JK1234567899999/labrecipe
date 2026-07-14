---
phase: 04-deterministic-evidence-bundle-and-user-surfaces
plan: "03"
subsystem: evidence-bundle-publication
tags: [bundle, inventory, artifact-store, atomic-publish, no-overwrite]
requires:
  - phase: 04-02
    provides: canonical bytes, ArtifactSpec/ArtifactRecord, and trace-validating manifest contracts
provides:
  - Pure exact evidence-bundle assembly from ScientificRunResult
  - Normalized metric and analysis-table artifacts with complete source evidence
  - Private same-parent staging with final-byte disk hashes and manifest-last validation
  - OS-specific atomic no-replace publication and failure cleanup
affects: [04-04, api-run, cli-run, release-validation]
tech-stack:
  added: []
  patterns:
    - Assemble and validate every logical artifact before allocating final output paths
    - Only the artifact store opens final bundle files or publishes a success directory
    - Use proven OS no-replace primitives and fail closed when unavailable
key-files:
  created:
    - src/labrecipe/bundle.py
    - src/labrecipe/artifacts.py
    - tests/test_bundle.py
    - tests/test_artifact_store.py
  modified:
    - src/labrecipe/errors.py
    - src/labrecipe/plan.py
    - src/labrecipe/provenance.py
key-decisions:
  - The non-manifest inventory is immutable and complete before staging; manifest.json is never self-inventoried and is written last.
  - Analysis tables inherit explicit resolved source-stage numeric tolerances while structural evidence stays exact.
  - Linux renameat2, macOS renamex_np, and Windows MoveFileExW are the only accepted publication adapters.
patterns-established:
  - "Pure assembly: ScientificRunResult → ordered ArtifactSpec plus immutable bytes, with no filesystem writes."
  - "Atomic success: private staging → close and disk-rehash → exact inventory/manifest validation → no-replace directory publish."
requirements-completed: [EVD-01, EVD-06]
duration: 12min
completed: 2026-07-14
---

# Phase 4 Plan 03: Deterministic Evidence Bundle and Atomic Publication Summary

**A complete trace-validated evidence directory now becomes visible in one no-overwrite atomic step, while every failure removes private staging and preserves existing targets**

## Performance

- **Duration:** 12 min
- **Completed:** 2026-07-14T11:10:12Z
- **Tasks:** 2
- **Files modified:** 7

## Accomplishments

- Added a pure bundle assembler that emits the exact ordered submitted/resolved recipes, selected stage CSV/schema pairs, normalized metric CSV/JSON, named analysis tables, unchanged figures, and quality/diagnostic reports.
- Preserved source stage, lineage, columns, units, exclusions, effective n, group/replicate identity, assumptions, diagnostics, row identities, plot spec, and data references on artifact records.
- Rejected missing/extra results, unsafe or colliding IDs/paths, absent tolerances, invalid formats, non-JSON evidence, and lineage mismatch before filesystem publication.
- Added the only final-output writer with absolute normalized target validation, source overlap and symlink rejection, owner-only same-parent staging, exclusive contained writes, close/fsync, and disk re-hashing.
- Built and re-read `manifest.json` only after exact non-manifest inventory validation, then published with Linux, macOS, or Windows atomic no-replace semantics and no replacing rename fallback.
- Proved existing and racing targets remain unchanged and injected failures or byte corruption leave neither a success target nor staging debris.

## Task Commits

1. **Task 1: Assemble the exact deterministic evidence inventory from typed science results** - `032b0a6` (feat)
2. **Task 2: Validate, hash, clean up, and atomically publish through one artifact store** - `53c0543` (feat)

## Files Created/Modified

- `src/labrecipe/bundle.py` - Pure ordered bundle assembly, normalized metrics, policies, and pre-I/O inventory validation.
- `src/labrecipe/artifacts.py` - Single contained writer, final-byte records, manifest-last validation, cleanup, and atomic no-replace adapters.
- `src/labrecipe/errors.py` - Typed artifact, inventory, existing-output, and publication failures.
- `src/labrecipe/plan.py` and `src/labrecipe/provenance.py` - All-source-stage tolerance evidence and artifact evidence records.
- `tests/test_bundle.py` and `tests/test_artifact_store.py` - Exact inventory, trace, path security, fault, corruption, race, and cleanup coverage.

## Decisions Made

- Kept assembly filesystem-free and gave only `artifacts.py` authority to allocate, open, hash, manifest, and publish final bundle paths.
- Used case-normalized collision checks even on case-sensitive hosts so a valid bundle remains portable across supported filesystems.
- Failed closed when an OS no-replace primitive is unavailable rather than weakening the non-overwrite contract.

## Deviations from Plan

- Expanded resolved numeric tolerance coverage to every available source stage, not only exported stages, because analysis tables can legally derive from a stage that is not selected for stage CSV output.
- Added structured evidence directly to `ArtifactSpec` so the expected inventory and final manifest compare the same analysis/plot/report evidence exactly.

## Issues Encountered

None affecting the final contract. The macOS `renamex_np(RENAME_EXCL)` adapter was exercised by the successful and racing-target tests.

## Verification

- `.venv/bin/python -m pytest -W error -q`: 312 passed
- Plan 04-03 focused bundle/artifact/provenance/serialization tests: 44 passed
- `.venv/bin/ruff check src tests`: passed
- `.venv/bin/python -m build --no-isolation`: sdist and wheel built successfully
- `git diff --check`: passed

## User Setup Required

None.

## Next Phase Readiness

- Plan 04-04 can expose `assemble_bundle` and `publish_bundle` through one Python/CLI run engine without duplicating scientific execution or output logic.
- Typed artifact failures already distinguish existing output, invalid inventory, and publication failure for documented CLI exit statuses.

---
*Phase: 04-deterministic-evidence-bundle-and-user-surfaces*
*Completed: 2026-07-14*
