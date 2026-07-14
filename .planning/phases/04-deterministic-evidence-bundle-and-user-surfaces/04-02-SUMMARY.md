---
phase: 04-deterministic-evidence-bundle-and-user-surfaces
plan: "02"
subsystem: deterministic-artifacts-and-provenance
tags: [serialization, equivalence, rng, manifest, provenance]
requires:
  - phase: 03-03
    provides: complete in-memory ScientificRunResult with stages, analyses, figures, and diagnostics
  - phase: 04-01
    provides: common source/parser/workbook facts for CSV, TSV, and XLSX
provides:
  - Canonical JSON, CSV, stage-schema, diagnostic, and quality-report bytes
  - Expanded output stage/format/tolerance planning and strict equivalence validation
  - Domain-separated PCG64 operation RNG derivation and evidence
  - Frozen trace-complete artifact, manifest, environment, and run-result contracts
affects: [04-03, 04-04, artifact-store, bundle, cli-run]
tech-stack:
  added: []
  patterns:
    - Pure canonical serializers return bytes without filesystem state
    - Structural equivalence is checked before reference-oriented numeric tolerances
    - Every scientific artifact carries stage, lineage, columns, units, raw hash, and recipe hash
key-files:
  created:
    - src/labrecipe/serialization.py
    - src/labrecipe/randomness.py
    - src/labrecipe/provenance.py
    - tests/test_serialization.py
    - tests/test_randomness.py
    - tests/test_provenance.py
  modified:
    - src/labrecipe/errors.py
    - src/labrecipe/recipe/models.py
    - src/labrecipe/registry.py
    - src/labrecipe/plan.py
    - src/labrecipe/__init__.py
    - src/labrecipe/recipe/__init__.py
key-decisions:
  - Numeric comparison is reference-oriented and occurs only after exact shape, order, schema, units, groups, row IDs, and non-finite masks match.
  - Operation RNG entropy is a domain-separated SHA-256 of run seed, operation kind, and stable operation ID and never touches global NumPy state.
  - Manifest identity excludes observations and machine paths while retaining ordered provider versions and resolved recipe identity.
patterns-established:
  - "Artifact trace: artifact → generating analysis/figure/transform → named stage/lineage/columns/units → raw and resolved-recipe hashes."
  - "Manifest closure: expected non-manifest inventory, final byte hashes/sizes, unique paths/IDs, and graph references validate before publication."
requirements-completed: [EVD-02, EVD-03, EVD-04, EVD-05]
duration: 16min
completed: 2026-07-14
---

# Phase 4 Plan 02: Deterministic Artifacts, RNG, and Provenance Summary

**Stable logical bytes, operation-isolated randomness, and a versioned trace-complete manifest graph now make reproducibility constraints executable before filesystem publication**

## Performance

- **Duration:** 16 min
- **Completed:** 2026-07-14T10:58:55Z
- **Tasks:** 2
- **Files modified:** 12

## Accomplishments

- Expanded output recipes and plans with safe logical directories, ordered selected stages, formats, default/overridden per-column tolerances, and pre-I/O stage/tolerance/source-overlap validation.
- Added canonical UTF-8 JSON and CSV bytes with terminal LF, strict finite JSON, stable ordering, 17-digit floats, deterministic quoting, and explicit `NaN` representation.
- Added exact stage schemas containing ordered dtypes/roles/units, source-row IDs, group/replicate labels, and separate NaN/+inf/-inf masks, plus stable diagnostic JSON and quality Markdown.
- Added exact-first equivalence validation that rejects broadcasting, shape/order/schema/unit/group/mask drift before applying declared reference-oriented numeric tolerances.
- Added SHA-256-domain-separated PCG64 streams and frozen operation records; stochastic planning now requires seed, algorithm, provider, resample, and batch facts before execution.
- Added strict artifact/spec/environment/step/identity/manifest/run models, deterministic run IDs, expected-inventory and final-byte validation, sanitized environment capture, and complete analysis/figure trace validation.

## Task Commits

1. **Task 1: Serialize canonical logical artifacts and derive isolated operation RNGs** - `783cd4b` (feat)
2. **Task 2: Build and validate the complete versioned provenance graph** - `8e8447c` (feat)

## Files Created/Modified

- `src/labrecipe/serialization.py` - Canonical serializers, stage schemas, reports, equivalence policy, and comparison.
- `src/labrecipe/randomness.py` - Stable operation RNG derivation and evidence records.
- `src/labrecipe/provenance.py` - Artifact/manifest models, identity, builder, environment capture, and graph validation.
- `src/labrecipe/recipe/models.py` and `src/labrecipe/plan.py` - Effective output selection and numeric tolerance planning.
- `src/labrecipe/registry.py` - Static stochastic operation metadata required during planning.
- `src/labrecipe/errors.py` - Typed structured `SerializationError`.
- `tests/test_serialization.py`, `tests/test_randomness.py`, and `tests/test_provenance.py` - Golden bytes, isolation, corruption, privacy, identity, and trace coverage.

## Decisions Made

- Applied one deterministic default tolerance to scientific output columns while allowing stage/column overrides; setting the default to null requires complete explicit coverage.
- Stored both raw and resolved recipe hashes in trace references but derived `run_id` from raw hash, resolved hash, package version, and ordered providers; submitted formatting and observation time do not alter scientific identity.
- Kept `manifest.json` outside its own artifact inventory to avoid recursive self-hashing.

## Deviations from Plan

- Extended operation registry descriptors with static stochastic metadata so missing resample/batch facts can fail during ordinary planning, before any callable runs. This is the smallest integration required to enforce the planned RNG contract.

## Issues Encountered

None affecting the final contract. Generated synthetic scientific results exercised real analysis and figure outputs in provenance tests.

## Verification

- `.venv/bin/python -W error -m pytest -q`: 295 passed
- Plan 04-02 focused tests: 32 passed
- `.venv/bin/ruff check src tests`: passed
- `.venv/bin/python -m build --no-isolation`: sdist and wheel built successfully
- `git diff --check`: passed

## User Setup Required

None.

## Next Phase Readiness

- Plan 04-03 can write already-canonical bytes through `ArtifactSpec`/`ArtifactRecord`, validate the complete manifest, and atomically publish without recomputing scientific values.
- Plan 04-04 can expose the same resolved output policy and manifest identity through Python and CLI surfaces.

---
*Phase: 04-deterministic-evidence-bundle-and-user-surfaces*
*Completed: 2026-07-14*
