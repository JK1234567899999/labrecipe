---
phase: 02-scientific-transform-engine-and-lineage
plan: "04"
subsystem: transform-integration
tags: [normalization, polynomial-baseline, rolling-quantile, builtin-registry, public-api]
requires:
  - phase: 02-01
    provides: immutable stages, lineage, grouping, typed registry, and atomic runner
  - phase: 02-02
    provides: missing, structural, and unit transforms
  - phase: 02-03
    provides: smoothing, detrending, and Butterworth filtering
provides:
  - Denominator-safe scalar/column reference and group-local range normalization
  - Polynomial and rolling-quantile baseline estimates with corrected columns and evidence
  - Deterministic registration of exactly 14 stable Phase 2 transforms
  - Public in-memory transform_source facade and complete grouped recipe proof
affects: [phase-3, phase-4, scientific-analysis, provenance-bundles]
tech-stack:
  added: []
  patterns:
    - Conditional schema validation for explicit normalization references
    - Group-local denominator, fit, residual, edge, and provider evidence
    - One default registry and one public load-plan-inspect-transform path
key-files:
  created:
    - src/labrecipe/transforms/normalize.py
    - src/labrecipe/transforms/baseline.py
    - src/labrecipe/transforms/builtins.py
    - tests/fixtures/grouped-transform.csv
    - tests/fixtures/recipe-transforms.yaml
    - tests/test_normalize_baseline.py
    - tests/test_transform_api.py
  modified:
    - src/labrecipe/registry.py
    - src/labrecipe/api.py
    - src/labrecipe/__init__.py
key-decisions:
  - Compatible scalar and column references are converted into the input unit before division, producing an explicitly unitless normalization output.
  - NaN propagation is explicit while infinity and zero or near-zero denominators always fail.
  - Polynomial coefficients are reported in descending power order with derived physical units and full rank/condition evidence.
  - Default built-ins are registered in protocol order through an explicit function without decorators or discovery side effects.
requirements-completed: [TRN-01, TRN-02, TRN-03, TRN-04, TRN-05, TRN-06, TRN-07, TRN-08]
duration: 14 min
completed: 2026-07-14
---

# Phase 2 Plan 04: Normalization, Baseline, and Public Transform Integration Summary

**Denominator-safe normalization and transparent baselines now run with every curated transform through one immutable public in-memory recipe path**

## Performance

- **Duration:** 14 min
- **Started:** 2026-07-14T09:25:00Z
- **Completed:** 2026-07-14T09:39:06Z
- **Tasks:** 2
- **Files modified:** 10

## Accomplishments

- Added strict scalar/column reference and group-local min-max normalization with Pint-compatible denominator conversion, exact zero tolerance, unitless outputs, NaN policies, source-row masks, and denominator evidence.
- Added explicit polynomial least-squares and rolling-quantile baselines that preserve source signals, emit named baseline/corrected columns, and record coefficients/units, fit/rank/condition, residual, edge, area, provider, and exclusion evidence.
- Registered exactly 14 stable Phase 2 operations in deterministic protocol order and made them the fresh default registry used by planning, inspection, and execution.
- Added public `transform_source` plus an interleaved two-group/replicate recipe proving bounded interpolation, unit conversion, rolling smoothing, Butterworth filtering, range normalization, polynomial correction, deterministic lineage, prior-stage isolation, and late-failure atomicity.

## Task Commits

Each task was committed atomically:

1. **Task 1: Implement denominator-aware normalization and evidence-bearing baselines** - `096895b` (feat)
2. **Task 2: Register all built-ins and prove the complete public transform path** - `cb1ce14` (feat)

## Files Created/Modified

- `src/labrecipe/transforms/normalize.py` - Reference and range parameter models, schema guards, group operations, masks, and denominator evidence.
- `src/labrecipe/transforms/baseline.py` - Polynomial and rolling-quantile models, operations, output metadata, diagnostics, and method evidence.
- `src/labrecipe/transforms/builtins.py` - Explicit deterministic descriptor tuple and registration function for all 14 operations.
- `src/labrecipe/registry.py` - Fresh default registry assembly from curated built-ins.
- `src/labrecipe/api.py` - Public load-plan-inspect-transform facade using the shared runner.
- `src/labrecipe/__init__.py` - Stable transform facade, result, stage, record, mask, evidence, and error exports.
- `tests/fixtures/grouped-transform.csv` - Interleaved grouped dirty time-series with bounded interior gaps.
- `tests/fixtures/recipe-transforms.yaml` - Complete named-stage preprocessing recipe with explicit scientific parameters.
- `tests/test_normalize_baseline.py` - Analytic denominators, units, NaNs, group equivalence, fits, edges, and failure coverage.
- `tests/test_transform_api.py` - Exact registry, planning, integration, lineage, evidence, repeatability, wheel-facing API, and atomic failure coverage.

## Decisions Made

- Required reference normalization denominators to be dimensionally compatible with the signal and converted their magnitudes before division; range normalization is always unitless.
- Allowed `propagate` to carry NaN only. Positive/negative infinity, incompatible units, and denominators within the declared tolerance remain hard errors.
- Used explicit Vandermonde least squares instead of warning-emitting polynomial convenience APIs, with `fit_count > degree` and numerical rank checks before publication.
- Computed area evidence over contiguous finite segments so omitted points never create an undocumented bridge across a missing interval.
- Kept `transform_source` in memory and reused the Phase 1 inspection pipeline before calling the same ordered runner; no CLI, files, metrics, figures, or manifest behavior was added.

## Deviations from Plan

The plan executed as written. The default-registry change to `src/labrecipe/registry.py` was explicitly required by the Task 2 action even though that integration file was omitted from the frontmatter file list.

### Auto-fixed Issues

**1. [Rule 1 - Bug] Corrected stale GSD phase progress rendering**
- **Found during:** Plan metadata synchronization
- **Issue:** GSD correctly counted 4/4 summaries and 44% milestone progress in its command results, but the existing roadmap row and state percentage remained at 3/4 and 28%.
- **Fix:** Updated the Phase 2 checklist/table, current position, progress bar, and accumulated execution metrics to match the completed summaries.
- **Files modified:** `.planning/STATE.md`, `.planning/ROADMAP.md`
- **Verification:** Phase 2 now reads 4/4 complete, TRN-01 through TRN-08 are complete, and state reads 8/18 plans (44%).

---

**Total deviations:** 1 auto-fixed (1 bug).
**Impact on plan:** Metadata-only correctness fix; implementation scope and scientific behavior are unchanged.

## Issues Encountered

- A grouped rolling-quantile test initially expected zero at a partial two-sample edge, but the declared median policy correctly produces 3.0 for `[0, 6]`; the analytic expectation and per-group edge evidence assertions were corrected.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

- Phase 2 is complete: every TRN-01 through TRN-08 operation executes through named immutable stages with group isolation, exact masks/deltas/units, provider facts, diagnostics, and deterministic lineage.
- Full verification passes 174 warning-free tests, Ruff, diff checks, no-isolation sdist/wheel builds, and an installed-wheel execution of `recipe-transforms.yaml` through `labrecipe.transform_source`.
- Phase 3 can consume stable stage snapshots, masks, evidence, and column units for metrics, diagnostics, and figures.

---
*Phase: 02-scientific-transform-engine-and-lineage*
*Completed: 2026-07-14*
