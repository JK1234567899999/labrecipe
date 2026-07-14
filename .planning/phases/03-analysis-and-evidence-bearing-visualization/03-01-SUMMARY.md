---
phase: 03-analysis-and-evidence-bearing-visualization
plan: "01"
subsystem: scientific-analysis
tags: [summary-statistics, provenance, pint, segmentation, replicate-aggregation]
requires:
  - phase: 02-04
    provides: immutable named stages, source-row masks, transform evidence, and built-in registry
provides:
  - Frozen JSON-safe analysis, metric, table, and run-result contracts
  - Deterministic named-stage analysis dispatch with typed planning validation
  - Exact summary, extrema, area, and gradient operations with dimensional units
  - Missing, excluded, and acquisition-gap segmentation with source-row evidence
  - Equal-weight replicate-first group aggregation with explicit reducers and dispersion
affects: [03-02, 03-03, figures, diagnostics, artifact-provenance]
tech-stack:
  added: []
  patterns:
    - Immutable analysis records with complete source and experimental-unit context
    - Current-stage gap segmentation using the declared recipe gap factor
    - Replicate summaries before group reduction to prevent pseudoreplication
key-files:
  created:
    - src/labrecipe/analyses/models.py
    - src/labrecipe/analyses/common.py
    - src/labrecipe/analyses/runner.py
    - src/labrecipe/analyses/summary.py
    - src/labrecipe/analyses/builtins.py
    - tests/test_analysis_models.py
    - tests/test_summary_analysis.py
  modified:
    - src/labrecipe/analyses/__init__.py
    - src/labrecipe/registry.py
    - src/labrecipe/plan.py
key-decisions:
  - Every analysis resolves one explicitly named immutable stage and records its lineage rather than using an implicit latest frame.
  - Missing, excluded, and inferred acquisition-gap boundaries are never bridged by integration or differentiation.
  - Replicate aggregation gives each replicate equal weight after its own row-level summary and reports replicate count separately from contributing rows.
requirements-completed: [ANL-01, ANL-02]
duration: 15 min
completed: 2026-07-14
---

# Phase 3 Plan 01: Typed Analysis Foundation and Summary Operations Summary

**Named immutable stages now produce dimensionally valid, evidence-bearing summaries without crossing group, replicate, missing-data, or acquisition-gap boundaries**

## Performance

- **Duration:** 15 min
- **Started:** 2026-07-14T18:45:00+09:00
- **Completed:** 2026-07-14T19:00:10+09:00
- **Tasks:** 2
- **Files modified:** 10

## Accomplishments

- Added frozen `MetricRecord`, `AnalysisTable`, `AnalysisResult`, and `AnalysisRunResult` contracts with source stage/lineage, ordered columns and units, group and replicate keys, policies, exact source-row references, assumptions, diagnostics, experimental-unit basis, and effective sample count.
- Added typed `AnalysisDescriptor` registration, strict planning-time parameter and column validation, and recipe-ordered execution against deep-copy-isolated named snapshots while preserving stage, mask, and transform-record state.
- Implemented count, extrema, range, mean, median, sample standard deviation, raw/normal MAD, five controlled NumPy quantile methods, trapezoidal area, and gradient values/summaries with Pint-derived units.
- Implemented segment-local area and gradient calculations across missing, non-finite, transform-excluded, and current-stage acquisition-gap boundaries, recording exact exclusions, segment endpoints, and boundary row pairs.
- Implemented replicate-first group summaries with explicit mean/median reducers, sample-standard-deviation/raw-MAD/normal-MAD dispersion, equal replicate weighting, replicate `effective_n`, and separate contributing row counts.

## Task Commits

Each task was committed atomically:

1. **Task 1: Define immutable analysis records and named-stage execution** - `7babf14` (feat)
2. **Task 2: Implement dimensionally valid group and replicate summaries** - `6881b00` (feat)

## Files Created/Modified

- `src/labrecipe/analyses/models.py` - Frozen JSON-safe metric, table, result, and run-result models.
- `src/labrecipe/analyses/common.py` - Immutable invocation evidence and stable ordered-column helper.
- `src/labrecipe/analyses/runner.py` - Named-stage, prevalidated, copy-isolated recipe-order analysis runner.
- `src/labrecipe/analyses/summary.py` - Strict summary policies, metrics, units, segmentation, and replicate reducers.
- `src/labrecipe/analyses/builtins.py` - Deterministic package-owned summary registration.
- `src/labrecipe/analyses/__init__.py` - Public analysis contracts, runner, error, and parameter exports.
- `src/labrecipe/registry.py` - Typed analysis descriptor and default-registry integration.
- `src/labrecipe/plan.py` - Analysis parameter defaults and parameter-derived column validation.
- `tests/test_analysis_models.py` - Serialization, planning, stage selection, ordering, and non-mutation proofs.
- `tests/test_summary_analysis.py` - Exact statistic, unit, gap, group, replicate, and diagnostic fixtures.

## Decisions Made

- Analysis callables receive only an isolated `FrameSnapshot` plus immutable invocation evidence; they cannot obtain an owned stage dataframe.
- Acquisition gaps are reidentified on the selected current-stage axis with `recipe.validation.gap_factor` and explicitly labeled with boundary source-row pairs because Phase 2's `TransformRunResult` does not retain the inspection report.
- Integration sums signed segment areas and gradient arrays concatenate only segment-local derivatives; no derivative or trapezoid spans a recorded boundary.
- Replicate aggregation reduces the same requested metric calculated inside each replicate and never pools unequal replicate row counts.

## Deviations from Plan

### Auto-fixed Issues

**1. Carried the declared gap factor into immutable analysis invocation evidence**
- **Found during:** Task 2
- **Issue:** `TransformRunResult` retains masks and transform records but not the Phase 1 sampling report, so an analysis could not apply the recipe's declared acquisition-gap threshold.
- **Fix:** Added `gap_factor` to `AnalysisInvocation`, reidentified gaps on the selected current-stage axis, and recorded both the threshold and exact boundary source-row pairs.
- **Files modified:** `src/labrecipe/analyses/common.py`, `src/labrecipe/analyses/runner.py`, `src/labrecipe/analyses/summary.py`
- **Verification:** Missing, transform-excluded, and acquisition-gap fixtures prove error and segment policies never bridge boundaries.

**2. Exported the strict summary parameter contract publicly**
- **Found during:** Task 2
- **Issue:** The frontmatter omitted `analyses/__init__.py` from Task 2 although users and tests need one stable import for the effective parameter model.
- **Fix:** Exported `SummaryParams` alongside the analysis runner and result contracts.
- **Files modified:** `src/labrecipe/analyses/__init__.py`
- **Verification:** Full import, test, Ruff, and package-build checks pass.

---

**Total deviations:** 2 auto-fixed (2 missing contract/integration details).
**Impact on plan:** Both fixes are required evidence plumbing; no future-phase feature or artifact writing was introduced.

## Issues Encountered

None beyond the two contract corrections documented above.

## Verification

- `.venv/bin/python -W error -m pytest -q`: 199 passed
- `.venv/bin/ruff check .`: passed
- `.venv/bin/python -m build --no-isolation`: sdist and wheel built successfully
- `git diff --check`: passed

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

- Plan 03-02 can build diagnostics and scientific analysis methods on immutable, contextual records with stable group/replicate semantics.
- Plan 03-03 can consume the same named-stage/lineage/units/exclusion evidence for figures without recomputing hidden analysis state.
- Current-stage gap inference is explicitly distinguished from retained raw inspection evidence; a future run-context extension can carry the inspection report without changing metric semantics.

---
*Phase: 03-analysis-and-evidence-bearing-visualization*
*Completed: 2026-07-14*
