---
phase: 01-package-recipe-and-input-contract
plan: "02"
subsystem: ingestion-quality
tags: [pandas, pint, csv, tsv, diagnostics, sampling]
requires: [01-01]
provides:
  - Single-read byte-fingerprinted CSV and TSV ingestion
  - Exact column-role and physical-unit validation
  - Non-mutating whole-dataset and group-local quality inspection
affects: [01-03, phase-2, phase-3, phase-4]
tech-stack:
  added: [pandas, pint, numpy]
  patterns: [defensive-dataframe-copy, explicit-parser-facts, group-local-inspection]
key-files:
  created:
    - src/labrecipe/data/models.py
    - src/labrecipe/data/sources.py
    - src/labrecipe/data/validate.py
    - src/labrecipe/data/inspect.py
    - src/labrecipe/units.py
  modified:
    - src/labrecipe/recipe/models.py
key-decisions:
  - Source bytes are read exactly once and that same immutable value is both hashed and parsed.
  - LoadedDataset returns defensive dataframe copies while retaining immutable source, parser, row, and column facts.
  - Sampling is computed within first-seen groups with missing group keys retained.
requirements-completed: [ING-01, ING-03, ING-04, QUAL-01, QUAL-02, QUAL-03, QUAL-05]
duration: 4 min
completed: 2026-07-14
---

# Phase 1 Plan 02: Faithful Ingestion and Quality Inspection Summary

**Single-read CSV/TSV fingerprinting with explicit parser facts, Pint-backed column validation, and non-mutating group-local quality diagnostics**

## Performance

- **Duration:** 4 min
- **Started:** 2026-07-14T08:25:35Z
- **Completed:** 2026-07-14T08:29:47Z
- **Tasks:** 3
- **Files modified:** 14

## Accomplishments

- Added a byte-faithful source adapter that hashes and parses one in-memory byte value, preserves source rows, records every parser fact, and rejects ambiguous headers or paths.
- Added exact column declaration checks and package-owned Pint dimensionality validation without converting or mutating values.
- Added structured whole-dataset and first-seen-group inspection for missing/non-finite values, duplicates, constants, sampling intervals, resets, jitter, gaps, and minimum observations.

## Task Commits

Each task was committed atomically:

1. **Task 1: Fingerprint and explicitly parse CSV and TSV sources** - `12dc086` (feat)
2. **Task 2: Enforce declared roles and unit relationships** - `0cf7151` (feat)
3. **Task 3: Produce stable whole-dataset and group-local inspection findings** - `08fc623` (feat)

## Files Created/Modified

- `src/labrecipe/data/models.py` - Immutable source/parser/column facts and defensive loaded dataset.
- `src/labrecipe/data/sources.py` - Exact-byte CSV/TSV fingerprinting, preflight, and parsing.
- `src/labrecipe/data/validate.py` - Exact role, column, dtype, and dimensionality checks.
- `src/labrecipe/data/inspect.py` - Whole-dataset and group-local quality evidence.
- `src/labrecipe/units.py` - Package-owned Pint registry and compatibility helpers.
- `src/labrecipe/recipe/models.py` - Explicit ISO date-column parser declarations.
- `tests/fixtures/*` - Clean, dirty, TSV, and grouped experimental fixtures.
- `tests/test_sources.py` - Raw identity, parser option, ambiguity, and immutability tests.
- `tests/test_units.py` - Role, unitless, derived-unit, and incompatibility tests.
- `tests/test_inspection.py` - Dirty/grouped diagnostic and non-mutation tests.

## Decisions Made

- Duplicate headers are parsed with the standard CSV reader before pandas can mangle them.
- Every parsed source column must be declared, including metadata and ignored columns.
- Diagnostic warning promotion changes severity in the report but never repairs or suppresses the underlying finding.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 2 - Missing Critical] Added explicit date-column declarations**
- **Found during:** Task 1 source adapter implementation
- **Issue:** A date policy alone cannot identify which source columns pandas should parse.
- **Fix:** Added immutable `date_columns` parser configuration and recorded it in ParserFacts.
- **Files modified:** `src/labrecipe/recipe/models.py`, `src/labrecipe/data/models.py`, `src/labrecipe/data/sources.py`
- **Verification:** ISO-8601 fixture test confirms only the declared date column is parsed.
- **Committed in:** `12dc086`

---

**Total deviations:** 1 auto-fixed (1 missing critical). **Impact:** The addition makes the planned explicit date policy executable and auditable without expanding source formats.

## Issues Encountered

- The initial TSV fixture contained escaped tab text rather than tab bytes; correcting the fixture made the first focused suite pass 7/7.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

- The public facade can now compose recipe planning, source loading, declared metadata validation, and inspection in 01-03.
- Full suite passes 52 tests; Ruff, whitespace checks, and isolated sdist/wheel builds succeed.

---
*Phase: 01-package-recipe-and-input-contract*
*Completed: 2026-07-14*
