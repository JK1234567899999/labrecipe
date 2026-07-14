---
phase: 02-scientific-transform-engine-and-lineage
plan: "03"
subsystem: scientific-transforms
tags: [pandas, scipy, pint, smoothing, detrending, butterworth, lineage]

requires:
  - phase: 02-01
    provides: immutable transform snapshots, group isolation, descriptors, masks, and evidence
provides:
  - Explicit group-local rolling and Savitzky-Golay smoothing
  - Guarded SciPy detrending and Butterworth SOS filtering
  - Pint-aware sampling interval, frequency, and cutoff conversion
  - Edge masks and numerical distortion evidence for signal preprocessing
affects: [02-04, builtin-transform-registration, transform-api, scientific-figures]

tech-stack:
  added: []
  patterns:
    - Strict frozen Pydantic parameter models for every scientific choice
    - Group-local regular-sampling validation before SciPy execution
    - Derived columns with edge masks and JSON-safe numerical evidence

key-files:
  created:
    - src/labrecipe/transforms/smooth.py
    - src/labrecipe/transforms/signal.py
    - tests/test_smoothing_transforms.py
    - tests/test_signal_transforms.py
  modified: []

key-decisions:
  - "Sampling quantities are converted into the declared axis unit before numerical validation and SciPy calls."
  - "Zero-phase padding is resolved to an exact integer and checked against each group before filtering."
  - "Rolling NaN propagation marks every affected window and never interpolates implicitly."

patterns-established:
  - "Regular-grid guard: finite, increasing, unique, interval-compatible group axes are required before processing."
  - "Signal evidence: provider/version, effective units and parameters, edge rows, extrema, area, and energy accompany outcomes."

requirements-completed: [TRN-05, TRN-06, TRN-08]

duration: 26min
completed: 2026-07-14
---

# Phase 2 Plan 03: Guarded Signal Transforms Summary

**Group-isolated rolling, Savitzky-Golay, detrend, and Butterworth SOS transforms with explicit units, sampling guards, edge masks, and distortion evidence**

## Performance

- **Duration:** 26 min
- **Started:** 2026-07-14T08:55:00Z
- **Completed:** 2026-07-14T09:21:18Z
- **Tasks:** 2
- **Files modified:** 4

## Accomplishments

- Added strict rolling mean/median and Savitzky-Golay operations with explicit window, center, edge, mode, NaN, interval-unit, and sampling-tolerance choices.
- Added SciPy constant/linear detrending and low/high/band Butterworth SOS filtering with explicit cutoff, frequency, phase, padding, and group-length contracts.
- Captured exact edge-affected source rows plus provider, sampling, SOS, extrema, area, energy, and effective-sample evidence without mutating input columns.
- Verified analytic/reference arrays, equivalent units, interleaved group isolation, and stable failures for invalid axes, NaNs, Nyquist, cutoff ordering, and padding.

## Task Commits

Each task was committed atomically:

1. **Task 1: Implement explicit rolling and Savitzky-Golay smoothing** - `53b38f6` (feat)
2. **Task 2: Implement guarded detrending and Butterworth SOS filtering** - `f0c9958` (feat)

## Files Created/Modified

- `src/labrecipe/transforms/smooth.py` - Strict rolling/Savitzky-Golay parameters, transforms, descriptors, validation, masks, and evidence.
- `tests/test_smoothing_transforms.py` - pandas/SciPy references, unit equivalence, invalid-grid, NaN, short-group, and interleaved-group tests.
- `src/labrecipe/transforms/signal.py` - Strict detrend/Butterworth parameters, Pint conversion, SOS execution, phase/padding validation, masks, and evidence.
- `tests/test_signal_transforms.py` - Analytic detrend, direct SOS reference, unit, Nyquist, padding, non-finite, and isolation tests.

## Decisions Made

- Used declared axis metadata as the sole physical-unit authority; no interval or sampling frequency is inferred from names.
- Converted frequency and cutoff quantities to inverse-axis units so millisecond axes pass SciPy numerically consistent values.
- Marked the resolved padding span for zero-phase filters and an initial transient span for causal filters as edge affected.
- Preserved submitted quantities alongside effective numeric values and SciPy SOS coefficients for reproduction.

## Deviations from Plan

None - plan behavior and scope were implemented as specified. The plan's stale diagnostic/registry paths were resolved to the repository's current package-level modules without changing architecture.

## Issues Encountered

- pandas returned a read-only rolling array under the installed version; requesting a writable NumPy copy before explicit NaN propagation resolved it.
- Phase 02-02 commits landed concurrently; only Plan 02-03 files were staged and committed.

## Verification

- `pytest tests/test_smoothing_transforms.py tests/test_signal_transforms.py -q`: 20 passed
- `pytest tests/test_transform_contract.py tests/test_transform_runner.py -q`: 19 passed
- Ruff lint: passed
- Ruff format check: passed
- `git diff --check`: passed

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

- The four descriptors expose stable operation names for deterministic built-in registration in Plan 02-04.
- No shared roadmap, state, or requirements metadata was changed; the parent executor can update it after concurrent Phase 2 plans finish.

---
*Phase: 02-scientific-transform-engine-and-lineage*
*Completed: 2026-07-14*
