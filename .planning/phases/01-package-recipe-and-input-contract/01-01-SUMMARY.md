---
phase: 01-package-recipe-and-input-contract
plan: "01"
subsystem: recipe-contract
tags: [python, pydantic, pyyaml, hashing, diagnostics, hatchling]
requires: []
provides:
  - Buildable Python 3.12+ src-layout package
  - Strict immutable versioned recipe schema and bounded safe YAML loader
  - Stable diagnostics, canonical recipe identities, and I/O-free static planning
affects: [01-02, 01-03, phase-2, phase-3, phase-4]
tech-stack:
  added: [hatchling, pydantic, pyyaml, numpy, pandas, pint]
  patterns: [frozen-models, structured-diagnostics, explicit-operation-registry, canonical-json]
key-files:
  created:
    - pyproject.toml
    - src/labrecipe/diagnostics.py
    - src/labrecipe/recipe/models.py
    - src/labrecipe/recipe/loader.py
    - src/labrecipe/registry.py
    - src/labrecipe/plan.py
  modified:
    - src/labrecipe/__init__.py
key-decisions:
  - Canonical recipe identity contains normalized logical paths and defaults but excludes absolute paths and runtime facts.
  - Operation lookup is an explicit package-owned registry with no third-party discovery or source I/O.
  - Immutable mapping-backed recipe fields use explicit serializers so canonical output is warning-free.
requirements-completed: [REC-01, REC-02, REC-03, REC-04, QUAL-04]
duration: 8 min
completed: 2026-07-14
---

# Phase 1 Plan 01: Package, Recipe, and Input Contract Summary

**A buildable Python package with bounded safe YAML loading, immutable Pydantic recipes, stable SHA-256 identities and diagnostics, and source-free operation planning**

## Performance

- **Duration:** 8 min
- **Started:** 2026-07-14T08:12:31Z
- **Completed:** 2026-07-14T08:20:29Z
- **Tasks:** 3
- **Files modified:** 17

## Accomplishments

- Established Hatchling/PEP 621 packaging for Python 3.12+ with deterministic hashing and immutable structured diagnostics.
- Added a duplicate-key-rejecting, alias/depth-bounded SafeLoader and a complete frozen recipe schema that preserves submitted and canonical resolved identities.
- Added explicit operation registration and pure plan compilation that validates stages, columns, analyses, providers, and optional extras before source access.

## Task Commits

Each task was committed atomically:

1. **Task 1: Scaffold the buildable package and diagnostic primitives** - `543e1a2` (feat)
2. **Task 2: Implement safe immutable recipe loading and canonical resolution** - `12bc030` (feat)
3. **Task 3: Compile and validate operation references without I/O** - `30903f7` (feat)

## Files Created/Modified

- `.gitignore` - Excludes Python, test, coverage, and distribution artifacts.
- `pyproject.toml` - Defines the Python 3.12+ Hatchling package and quality-tool configuration.
- `src/labrecipe/diagnostics.py` - Immutable JSON-safe diagnostics, rendering, and warning promotion.
- `src/labrecipe/errors.py` - Typed public exceptions retaining diagnostic tuples.
- `src/labrecipe/hashing.py` - Exact-byte and canonical JSON SHA-256 helpers.
- `src/labrecipe/recipe/models.py` - Strict frozen recipe, source, column, operation, and output contracts.
- `src/labrecipe/recipe/loader.py` - Bounded safe YAML parsing with duplicate and recursive alias rejection.
- `src/labrecipe/recipe/canonical.py` - Submitted/resolved recipe preservation and stable identities.
- `src/labrecipe/registry.py` - Explicit deterministic operation/provider registry.
- `src/labrecipe/plan.py` - I/O-free static reference and provider compiler.
- `src/labrecipe/__init__.py` - Stable top-level Phase 1 public exports.
- `tests/test_*.py` - 35 focused contract, negative-fixture, hash, diagnostic, and planning tests.

## Decisions Made

- Source paths must remain inside the recipe directory; only their normalized logical form participates in canonical identity.
- Scientific operations are absent from the Phase 1 default registry and must be registered explicitly by later execution phases.
- YAML resource limits are enforced during event parsing before object construction, followed by a recursive-value guard.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] Configured pytest for the src layout**
- **Found during:** Task 1 verification
- **Issue:** The fresh package was not importable by pytest before installation.
- **Fix:** Added the explicit `src` pytest import path to package configuration.
- **Files modified:** `pyproject.toml`
- **Verification:** All 35 tests import the source package and pass.
- **Committed in:** `543e1a2`

**2. [Rule 1 - Bug] Removed immutable-mapping serialization warnings**
- **Found during:** Task 2 verification with warnings promoted to errors
- **Issue:** Pydantic required explicit serializers for mapping-proxy-backed immutable fields.
- **Fix:** Added deterministic serializers for parser dtypes and operation parameters.
- **Files modified:** `src/labrecipe/recipe/models.py`, `src/labrecipe/hashing.py`
- **Verification:** Recipe tests pass under `python -W error -m pytest`.
- **Committed in:** `12bc030`

---

**Total deviations:** 2 auto-fixed (1 blocking, 1 bug). **Impact:** Both preserve the planned package and immutability contracts without expanding scope.

## Issues Encountered

- The first isolated build could not download Hatchling under restricted networking. Re-running the exact build with approved network access succeeded and produced both sdist and wheel.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

- Recipe, diagnostic, hashing, registry, and planning contracts are ready for CSV/TSV ingestion and quality inspection in 01-02.
- No unresolved blockers; wheel import smoke test reports LabRecipe `0.1.0`.

---
*Phase: 01-package-recipe-and-input-contract*
*Completed: 2026-07-14*
