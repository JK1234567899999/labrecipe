---
phase: 02-scientific-transform-engine-and-lineage
plan: "02"
subsystem: explicit-data-handling-transforms
tags: [missing-data, interpolation, structural-transforms, pint, source-row-evidence]
requires: [02-01]
provides:
  - Explicit error, flag, drop, and bounded group-local interpolation policies
  - Group-safe crop/select, stable sort, duplicate handling, and column rename transforms
  - Metadata-checked compatible Pint conversion into new derived columns
  - Exact source-row masks, row/column deltas, and method evidence for every operation
affects: [02-04, phase-3, phase-4]
tech-stack:
  added: []
  patterns: [dynamic-row-semantics, bounded-interpolation, stable-source-row-evidence, explicit-unit-conversion]
key-files:
  created:
    - src/labrecipe/transforms/missing.py
    - src/labrecipe/transforms/structural.py
    - src/labrecipe/transforms/convert.py
    - tests/test_missing_transforms.py
    - tests/test_structural_transforms.py
    - tests/test_unit_transform.py
  modified:
    - src/labrecipe/registry.py
    - src/labrecipe/transforms/runner.py
key-decisions:
  - Missing values and positive/negative infinity remain distinct source-row masks throughout handling.
  - Interpolation is interior-only, group-local, and bounded by explicit sample and physical-axis limits.
  - Structural transforms preserve protected group/replicate columns and never aggregate duplicates.
  - Unit conversion requires an exact source metadata string and compatible dimensions, and always creates a new column.
requirements-completed: [TRN-02, TRN-03, TRN-04, TRN-08]
duration: 14 min
completed: 2026-07-14
---

# Phase 2 Plan 02: Explicit Data-Handling Transforms Summary

**Named missing-value, structural, and unit operations now replace hidden cleanup with group-safe execution and exact scientific evidence**

## Performance

- **Duration:** 14 min
- **Started:** 2026-07-14T09:10:00Z
- **Completed:** 2026-07-14T09:23:59Z
- **Tasks:** 3
- **Files modified:** 8

## Accomplishments

- Implemented strict `missing.handle` error, flag, drop, and bounded linear interpolation policies that distinguish NaN from infinities and report exact missing, non-finite, flagged, imputed, and excluded source rows per group.
- Implemented inclusive crop/select, stable multi-key sort, explicit duplicate policies, and collision-free metadata-preserving rename with protected grouping columns and exact row/column/order evidence.
- Implemented `unit.convert` through the package Pint registry with exact source-metadata matching, dimensional validation, affine conversion support, unchanged input values, new target-unit metadata, scale/offset facts, and non-finite masks.
- Proved endpoint and over-limit gap rejection, group isolation, equal-key sort stability, every duplicate policy, four unit families, failure atomicity, strict parameters, and immutable prior stages.

## Task Commits

Each task was committed atomically:

1. **Task 1: Handle missing and non-finite values with explicit bounded policies** - `b5ea138` (feat)
2. **Task 2: Implement explicit crop, select, stable sort, duplicate, and rename operations** - `8f6c22a` (feat)
3. **Task 3: Convert compatible units without hidden inference or overwrite** - `93d7aea` (feat)

## Files Created/Modified

- `src/labrecipe/transforms/missing.py` - Strict policies, bounded interpolation, masks, diagnostics, and descriptor.
- `src/labrecipe/transforms/structural.py` - Crop/select, stable sort, duplicate, rename operations and schema effects.
- `src/labrecipe/transforms/convert.py` - Explicit metadata-checked Pint conversion and conversion evidence.
- `src/labrecipe/registry.py` - Canonical strict parameter revalidation and parameter-dependent row-semantics support.
- `src/labrecipe/transforms/runner.py` - Resolves row semantics from validated effective parameters.
- `tests/test_missing_transforms.py` - Dirty, bounded-gap, endpoint, axis, policy, and grouped isolation coverage.
- `tests/test_structural_transforms.py` - Exact order, row-ID, schema, delta, collision, and protected-column coverage.
- `tests/test_unit_transform.py` - Prefix, affine, derived-unit, mask, metadata, planner, and runner coverage.

## Decisions Made

- Dynamic row semantics are resolved from validated parameters because missing and duplicate handlers preserve or filter rows according to their explicit policy.
- Parameter models are revalidated from canonical JSON so strict tuple-backed models receive the same representation during planning and execution.
- `drop_first` removes earlier duplicate occurrences and `drop_last` removes later occurrences, always within the central group/replicate partition.
- Unit conversion applies Pint only to finite values; NaN and infinities remain unchanged and are represented by output-column point masks.

## Deviations from Plan

### Auto-fixed Issues

**1. Added parameter-dependent row-semantics resolution**
- **Found during:** Task 1
- **Issue:** The foundation accepted only static row semantics, but `missing.handle` and `duplicates.handle` change between preserve and filter based on policy.
- **Fix:** Allowed a typed deterministic resolver on `TransformDescriptor` and resolved it after effective parameter validation in the runner.
- **Files modified:** `src/labrecipe/registry.py`, `src/labrecipe/transforms/runner.py`
- **Verification:** Missing, structural, transform-contract, and runner tests all pass warning-free.

**2. Revalidated effective parameters through canonical JSON**
- **Found during:** Task 1
- **Issue:** Planned JSON arrays were rejected when execution revalidated strict tuple fields as Python lists.
- **Fix:** Used canonical JSON validation for identical planning/runtime parameter semantics.
- **Files modified:** `src/labrecipe/registry.py`
- **Verification:** Strict tuple parameters execute through the full recipe runner without coercion or drift.

## Issues Encountered

None beyond the two foundation contract corrections documented above.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

- Plan 02-04 can register all explicit data-handling transforms in the built-in registry and combine them with signal and baseline stages.
- Full combined verification passes 141 warning-free tests, Ruff, diff checks, and no-isolation sdist/wheel builds.
- No automatic inference, cross-group interpolation, hidden aggregation, in-place unit conversion, or prior-stage mutation was introduced.

---
*Phase: 02-scientific-transform-engine-and-lineage*
*Completed: 2026-07-14*
