---
phase: 01-package-recipe-and-input-contract
plan: "03"
subsystem: public-api-distribution
tags: [python-api, integration, wheel, documentation, inspection]
requires: [01-01, 01-02]
provides:
  - Stable load, validate, plan, and inspect Python facade
  - End-to-end clean and dirty recipe fixtures
  - Built-wheel public API smoke verification and honest Phase 1 documentation
affects: [phase-2, phase-3, phase-4, phase-5]
tech-stack:
  added: []
  patterns: [plan-before-io, immutable-inspection-result, wheel-contract-test]
key-files:
  created:
    - src/labrecipe/api.py
    - tests/test_public_api.py
    - tests/fixtures/recipe-clean.yaml
    - tests/fixtures/recipe-dirty.yaml
    - README.md
  modified:
    - src/labrecipe/__init__.py
key-decisions:
  - inspect_source always compiles recipe references before opening the declared source.
  - InspectionResult carries recipe/source/parser/column/quality evidence and exposes only a defensive raw dataframe copy.
  - Phase 1 documentation names unavailable transform, analysis, figure, bundle, Excel, and CLI behavior explicitly.
requirements-completed: [ING-01, ING-03, ING-04, REC-01, REC-02, REC-03, REC-04, QUAL-01, QUAL-02, QUAL-03, QUAL-04, QUAL-05]
duration: 3 min
completed: 2026-07-14
---

# Phase 1 Plan 03: Public API and Distribution Summary

**A plan-before-I/O Python facade returning immutable recipe, raw fingerprint, parser, column, and quality evidence from tested source and wheel installations**

## Performance

- **Duration:** 3 min
- **Started:** 2026-07-14T08:33:59Z
- **Completed:** 2026-07-14T08:36:27Z
- **Tasks:** 2
- **Files modified:** 6

## Accomplishments

- Integrated `load_recipe`, `validate_recipe`, `plan_recipe`, and `inspect_source` into one stable top-level facade with reference validation guaranteed before source access.
- Added realistic clean and dirty YAML recipes proving exact hashes, parser facts, promoted diagnostics, byte preservation, and defensive dataframe behavior.
- Added an isolated wheel build/install/import contract test and an executable README that states the Phase 1 boundary and no-repair guarantee.

## Task Commits

Each task was committed atomically:

1. **Task 1: Integrate the public recipe and inspection facade** - `fd35383` (feat)
2. **Task 2: Verify source and wheel usage and document the contract** - `cfbeb33` (docs)

## Files Created/Modified

- `src/labrecipe/api.py` - Typed facade and immutable `InspectionResult` composition.
- `src/labrecipe/__init__.py` - Stable top-level Phase 1 exports.
- `tests/fixtures/recipe-clean.yaml` - Fully explicit clean CSV inspection recipe.
- `tests/fixtures/recipe-dirty.yaml` - Dirty grouped inspection recipe with warning promotion.
- `tests/test_public_api.py` - End-to-end ordering, evidence, immutability, exports, and wheel tests.
- `README.md` - Install, schema, Python usage, diagnostics, and current-boundary guide.

## Decisions Made

- Facade inputs accept recipe paths, UTF-8 bytes, or existing validated `RecipeDocument` values.
- The supplied or default registry is selected explicitly and passed through the same pure compiler.
- Inspection remains an in-memory dry operation and does not create the configured output directory.

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered

- The first manual wheel import used `--no-deps` in a truly isolated environment and correctly failed on missing PyYAML; installing the declared runtime dependencies made the independent wheel import pass.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

- All Phase 1 recipe, ingestion, unit, diagnostic, planning, and public API requirements have integrated automated coverage.
- Full suite passes 57 tests with warnings treated as errors; Ruff, build, and independent wheel import all pass.
- Phase 2 can consume `InspectionResult`, `LoadedDataset`, column metadata, unit registry, diagnostics, and the operation registry without changing Phase 1 contracts.

---
*Phase: 01-package-recipe-and-input-contract*
*Completed: 2026-07-14*
