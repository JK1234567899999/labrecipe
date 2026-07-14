---
phase: 02-scientific-transform-engine-and-lineage
verified: 2026-07-14T09:43:14Z
status: passed
score: 4/4 must-haves verified
---

# Phase 2: Scientific Transform Engine and Lineage Verification Report

**Phase Goal:** Turn inspected data into auditable derived stages through explicit, group-safe scientific preprocessing without mutating raw or prior stages.  
**Verified:** 2026-07-14T09:43:14Z  
**Status:** passed

## Goal Achievement

| # | Observable truth | Status | Independent evidence |
|---|---|---|---|
| 1 | Every transform reads a named stage, creates a distinct named stage, preserves group/replicate boundaries, and leaves raw/prior stages unchanged. | ✓ VERIFIED | Defensive `FrameSnapshot`, persistent `StageStore`, central first-seen partition/reassembly, source-row identity guards, lineage chaining, branch execution, successful-copy mutation probes, and second-group/late-step failure atomicity all pass. |
| 2 | Missing/non-finite, structural, and unit operations are explicit and expose masks, counts, columns, order, row deltas, and units. | ✓ VERIFIED | Error/flag/drop/bounded interpolation, crop/select, stable sort, duplicate policies, rename, and Pint conversion have strict parameter models, exact source-row evidence, planned schema effects, and analytic regression coverage. |
| 3 | Rolling/Savitzky-Golay smoothing, detrending, and Butterworth filtering have explicit scientific policies and guarded preconditions. | ✓ VERIFIED | Window/polyorder/sampling/edge/NaN evidence, filter frequency units/order/cutoff/phase/padding, exact SciPy comparisons, group isolation, and invalid axis/Nyquist/padding/short/non-finite diagnostics pass. |
| 4 | Reference/range normalization and curated baselines expose denominators, baseline/residual evidence, effective parameters, providers, diagnostics, and lineage. | ✓ VERIFIED | Scalar/column and group-local range normalization, NaN propagation, zero/infinite/incompatible denominator rejection, polynomial/rolling-quantile baseline evidence, rank/condition/residual/edge records, and the complete public pipeline pass. |

**Score:** 4/4 observable truths verified

## Automated Evidence

| Check | Result |
|---|---|
| `.venv/bin/python -m pytest -q -W error` | ✓ 174 passed in 2.01 s |
| `.venv/bin/python -m ruff check .` | ✓ all checks passed |
| `.venv/bin/python -m build --no-isolation` | ✓ sdist and wheel built |
| `git diff --check` | ✓ passed |
| 15 requirement-focused pytest probes | ✓ 15 passed in 0.94 s |
| Independent public-path invariant probe | ✓ all assertions passed |

## Targeted Probe Evidence

| Probe | Result |
|---|---|
| Raw and prior immutability | Mutating a returned final-stage dataframe did not alter `raw`, `normalized`, or any stored snapshot. Success-branch, second-group failure, and late-step failure tests independently pass. |
| Missing interpolation bounds and group boundaries | Interleaved group A logical row 9 interpolated to `140.0`; group B logical row 10 independently interpolated to `240.0`. Masks retain separate group/replicate keys and failed group gaps publish no stage. |
| Structural row identity | Focused crop/sort/duplicate/rename and grouped structural runner tests prove stable logical source-row IDs, exact filter/reorder evidence, row deltas, first-seen missing group handling, and no cross-partition moves. |
| Pint unit conversion | `mA` input converts to a distinct `A` output with exact source/target/provider evidence; raw/prior values remain unchanged and incompatible conversions fail during planning. |
| Smoothing | Rolling evidence reports explicit three-sample window and edge rows; Savitzky-Golay matches SciPy with explicit interval units, polynomial order, mode, edge mask, distortion summaries, and group isolation. |
| Filtering | Public recipe reports causal phase, `padding=none`, effective pad length `0`; focused zero-phase test validates exact padding behavior. Unit conversion to inverse-axis frequency, Nyquist, sampling, order, cutoff, gap, and non-finite guards pass. |
| Normalization | Public range normalization records group-local denominator count `9` and dimensionless output. Scalar/column denominators, unit conversion, zero tolerance, constant/all-missing/infinite failure, and exact NaN propagation pass. |
| Baseline evidence | Public polynomial baseline records fit count `9`, rank `2`, coefficients/condition/residual evidence, and provider version. Linear/quadratic recovery, fit ranges, exclusions, rolling-quantile edges/NaNs, and no-output failures pass. |
| Failed-stage atomicity | A second-group failure and an intentionally insufficient late polynomial fit retain only previously successful stages/records; the failed output is absent and raw remains unchanged. |
| Public integration and stable protocol | Default registry exposes exactly 14 ordered names. Public execution returns seven named stages, six complete records, source-row IDs `1..18`, preserved group/replicate cardinality, and a complete parent/output lineage chain. |

## Requirements Coverage

| Requirement | Status | Evidence |
|---|---|---|
| TRN-01 | ✓ SATISFIED | `FrameSnapshot` owns deep copies (`src/labrecipe/transforms/models.py:89`), `StageStore` is persistent and rejects aliases/duplicates (`:130`), and `run_transforms` publishes only a complete validated output (`runner.py:381-422`). Raw and prior stages survive success and failure probes unchanged. |
| TRN-02 | ✓ SATISFIED | `MissingParams` and `handle_missing` (`missing.py:19,130`) implement explicit error, flag, drop, and bounded inside-only group-local interpolation with before/after counts, missing/non-finite/imputed/excluded masks, run lengths, maximum axis gaps, and source-row IDs. |
| TRN-03 | ✓ SATISFIED | Named crop/select, stable multikey sort, duplicate error/flag/drop-first/drop-last, and collision-safe rename operations preserve stable row IDs and emit row/column/order/removal evidence. Planner schema propagation rejects stale or invalid references before execution. |
| TRN-04 | ✓ SATISFIED | `UnitConvertParams`/`convert_units` (`convert.py:21,165`) require exact declared source unit, compatible Pint dimensionality, a new output column, and record source/target units, scale/offset, provider version, masks, counts, and unchanged source data. |
| TRN-05 | ✓ SATISFIED | Rolling and Savitzky-Golay models/operations (`smooth.py:32-55,189,340`) require explicit windows, polynomial order where applicable, sampling interval/tolerance, mode, edge, minimum-period, and NaN policies; evidence includes units, interval/window duration, summaries, provider version, and edge masks. |
| TRN-06 | ✓ SATISFIED | Explicit constant/linear detrending and Butterworth SOS filtering validate finite data, group length, increasing regular axes, frequency units, sampling, cutoff ordering/Nyquist, phase and padding. Evidence records design SOS, effective sampling/cutoffs/padding, provider, edges, and input/output summaries. |
| TRN-07 | ✓ SATISFIED | Reference/range normalization records exact denominator source/min/max/count/units and NaN rows. Polynomial and rolling-quantile baselines preserve the signal, emit named baseline/corrected columns, and record coefficients/units, fit/rank/condition, exclusions, residuals, edges, area/extrema deltas, and provider versions. |
| TRN-08 | ✓ SATISFIED | Central partitioning/reassembly (`grouping.py:120,237`) enforces group/replicate keys and stable source-row membership. Every `TransformRecord` (`models.py:216`) contains provider/API/version, fully defaulted parameters, input/output stage/lineage/columns/units, row/column/group/replicate counts and deltas, masks, evidence, and diagnostics. |

**Coverage:** 8/8 Phase 2 requirements satisfied

## Artifact and Wiring Verification

All four Phase 2 plans and summaries exist, and every declared implementation/test artifact is substantive. The critical links are verified directly:

- public `transform_source` (`api.py:126`) → Phase 1 load/validate/inspect → shared plan → ordered transform runner;
- strict registry descriptor → effective parameter validation and planned column/unit schema → group-local callable;
- immutable input snapshot → central group/replicate partition → validated source-row reassembly;
- complete outcomes only → deterministic derived lineage and record → persistent stage publication;
- explicit built-in descriptor tuple (`builtins.py:23`) → exactly 14 stable operations without discovery or decorator side effects.

No verification conclusion relies only on plan summaries; the implementation, test assertions, full suite, numeric focused tests, and public integration were executed independently.

## Remaining Gaps

None for the Phase 2 goal or TRN-01 through TRN-08.

## Human Verification Required

None. All phase acceptance conditions are deterministic structural, numeric-tolerance, failure, and provenance checks.

## Verification Metadata

**Approach:** Goal-backward verification against ROADMAP Phase 2, REQUIREMENTS TRN-01..08, Plans/Summaries 02-01..04, validation map, actual implementation/tests, warning-free full suite, lint/build, focused probes, and a separate public-path invariant script.  
**Verifier changes:** This report only; no implementation or test files were modified and no commit was created.  
**Verifier:** independent Phase 2 implementation verification agent.

---
*Verified: 2026-07-14T09:43:14Z*
