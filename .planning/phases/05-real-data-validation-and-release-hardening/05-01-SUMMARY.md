---
phase: 05-real-data-validation-and-release-hardening
plan: "01"
subsystem: representative-example-validation
tags: [examples, scientific-validation, csv, tsv, xlsx, provenance, equivalence]
requires:
  - phase: 04-deterministic-evidence-bundle-and-user-surfaces
    provides: unified API/CLI engine, semantic equivalence, trace-valid bundles, and atomic publication
provides:
  - Four licensed synthetic instrument-style source/recipe/expected example sets
  - Exact provenance, diagnostic, mask, metric, lineage, and inventory acceptance contracts
  - Reusable semantic bundle assertion layer using LabRecipe EquivalencePolicy
  - API/CLI execution proof with unchanged sources and no staging debris
affects: [05-02, 05-03, docs, ci, release-validation]
tech-stack:
  added: []
  patterns:
    - Keep expected scientific facts beside each immutable source and complete recipe
    - Compare exact structure and evidence before tolerance-aware numerical values
    - Disambiguate repeated grouped analysis tables with stable result ordinals
key-files:
  created:
    - examples/data_manifest.json
    - examples/dirty_time_series/expected.json
    - tests/example_assertions.py
    - tests/test_examples.py
  modified:
    - src/labrecipe/bundle.py
    - src/labrecipe/diagnostics.py
    - pyproject.toml
key-decisions:
  - Synthetic examples are CC0-1.0 controls with analytical intent, not measurements or physical conclusions.
  - Expected contracts name stable codes, masks, identities, units, and per-metric tolerances without matching diagnostic prose or rendered image bytes.
  - Multiple tables from one grouped analysis retain the legacy path when unique and receive deterministic result-0001 ordinals only when repeated.
patterns-established:
  - "Example contract: immutable source + complete recipe + machine-readable expected semantic invariants."
  - "Acceptance order: inventory/hash/trace → structure/masks/units/groups → reference-oriented numeric tolerance → figure spec/data reference."
requirements-completed: [OSS-02]
duration: 15min
completed: 2026-07-14
---

# Phase 5 Plan 01: Representative Scientific Example Corpus Summary

**Four executable clean, dirty, grouped-sweep, and bounded-XLSX controls now prove complete bundle semantics through exact evidence and declared numerical tolerances**

## Performance

- **Duration:** 15 min
- **Started:** 2026-07-14T11:33:08Z
- **Completed:** 2026-07-14T11:48:14Z
- **Tasks:** 2
- **Files modified:** 22

## Accomplishments

- Added four small CC0-1.0 synthetic datasets with complete explicit recipes and reviewable expected contracts for analytical linear time series, deliberate dirty data, interleaved grouped sweeps, and a visible bounded workbook range.
- Recorded exact committed source SHA-256/size, synthetic provenance, scientific intent, expected diagnostics, source-row masks, groups/replicates, units, metrics with asymmetric tolerances, artifact inventory, and lineage references.
- Exercised all four recipes through the public engine and published complete trace-valid bundles; core examples additionally prove API/CLI identity and scientific inventory equivalence.
- Added reusable assertions that call `validate_manifest` and `validate_equivalence`, verify closed bytes and every disk hash, reject structural drift before numerical comparison, and inspect canonical figure specs/data references rather than image bytes.
- Proved source bytes and mtimes remain unchanged, missing Excel providers fail during plan with the exact installation hint, and neither successful nor failed execution leaves staging debris.

## Task Commits

1. **Task 1: Commit four reviewable instrument-style datasets, recipes, and expected contracts** - `abeaa5d` (feat)
2. **Task 2: Execute every example and verify semantic scientific/bundle invariants** - `8f5aa46` (test)

## Files Created/Modified

- `examples/README.md` and `examples/data_manifest.json` - Corpus purpose, CC0 dedication, immutable hashes/sizes, provenance, and scientific intent.
- `examples/clean_time_series/` - Exact `2t+1` control with mean 5 V, area 20 V·s, and gradient 2 V/s.
- `examples/dirty_time_series/` - Two-replicate order, duplicate, missing, infinity, and gap evidence with explicit sort/drop/interpolate policies.
- `examples/grouped_sweep/` - Two devices by two replicates with analytical slopes 1–4 A/V.
- `examples/xlsx_named_range/` - Non-macro workbook with selected visible `SweepData!A1:D13` and non-selected `Notes`.
- `tests/test_example_inventory.py` - Offline corpus, license, hash/size, workbook-bound, and expected-contract validation.
- `tests/example_assertions.py` and `tests/test_examples.py` - Public-engine execution, manifest/disk trace checks, semantic tolerance assertions, API/CLI parity, and immutability/cleanup proof.
- `src/labrecipe/diagnostics.py` and `src/labrecipe/bundle.py` - Nested diagnostic serialization and stable grouped-table publication fixes.

## Decisions Made

- Used compact analytical controls so every expected scientific value and dirty-data decision can be reviewed without opaque golden images.
- Kept diagnostic acceptance on code/severity/count and source evidence, never localized or changeable message text.
- Used `EquivalencePolicy` for expected numeric values and compared figure specification/data references rather than rendered hashes across platforms.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Serialize recursively frozen diagnostic details**
- **Found during:** Task 1 complete dirty-data engine run
- **Issue:** A manifest containing nested diagnostic details failed Pydantic JSON serialization on an internal `mappingproxy`.
- **Fix:** Added an explicit JSON-safe field serializer for diagnostic details and a focused canonical-JSON regression test.
- **Files modified:** `src/labrecipe/diagnostics.py`, `tests/test_provenance.py`
- **Verification:** Dirty example publishes; focused regression and full warning-free suite pass.
- **Committed in:** `abeaa5d`

**2. [Rule 1 - Bug] Disambiguate repeated grouped analysis tables**
- **Found during:** Task 1 grouped-sweep engine run
- **Issue:** Four legitimate gradient tables emitted by one grouped analysis collided on the same artifact ID/path.
- **Fix:** Counted repeated `(analysis_id, table_name)` results and appended stable `result-0001` ordinals only when needed, preserving existing unique paths.
- **Files modified:** `src/labrecipe/bundle.py`, `tests/test_bundle.py`
- **Verification:** Grouped TSV/XLSX bundles publish four trace-valid tables; focused regression and full suite pass.
- **Committed in:** `abeaa5d`

---

**Total deviations:** 2 auto-fixed (2 bugs). **Impact:** Both fixes were required to execute supported dirty and grouped workflows; existing unique-table naming and public interfaces remain compatible.

## Issues Encountered

The representative corpus exposed the two latent Phase 4 serialization/publication defects documented above; both were fixed with focused regressions rather than hidden by fixture or tolerance changes.

## Verification

- `.venv/bin/python -m pytest tests/test_example_inventory.py -q`: 4 passed
- `.venv/bin/python -m pytest -W error tests/test_examples.py -q`: 5 passed
- `.venv/bin/python -m pytest -W error -q`: 337 passed
- `.venv/bin/python -m ruff check src tests`: passed
- `.venv/bin/python -m build --no-isolation`: sdist and wheel built successfully
- `git diff --check`: passed

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

- Plan 05-02 can use the committed recipes for executable quickstart, schema, API/CLI, method, troubleshooting, and reproducibility documentation.
- Plan 05-03 can run these same semantic checks through built core and Excel wheels in the compatibility matrix.

---
*Phase: 05-real-data-validation-and-release-hardening*
*Completed: 2026-07-14*
