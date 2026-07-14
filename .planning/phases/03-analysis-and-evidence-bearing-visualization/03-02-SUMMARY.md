---
phase: 03-analysis-and-evidence-bearing-visualization
plan: "02"
subsystem: scientific-analysis
tags: [histogram, scatter, pearson, spearman, robust-mad, change-candidate]
requires:
  - phase: 03-01
    provides: immutable analysis records, named-stage dispatch, group isolation, and source-row evidence
provides:
  - Explicit selected-variable distributions and paired scatter tables
  - Pearson and Spearman correlations with pairwise exclusions and multiplicity context
  - Robust MAD outlier scores with stable source-row candidate flags
  - Conservative split-score change candidates with sensitivity evidence
affects: [03-03, figures, evidence-bundles, analysis-documentation]
tech-stack:
  added: []
  patterns:
    - Explicit selected-variable analysis with exact retained and excluded row identities
    - Candidate scores labeled candidate_not_conclusion with threshold sensitivity
key-files:
  created:
    - src/labrecipe/analyses/eda.py
    - src/labrecipe/analyses/candidates.py
    - tests/test_eda_analysis.py
    - tests/test_candidate_analysis.py
  modified:
    - src/labrecipe/analyses/builtins.py
key-decisions:
  - Correlations execute only declared ordered pairs and record the complete comparison-family context.
  - Missing values split change-score segments instead of being bridged after exclusion.
  - Candidate analyses preserve score curves and thresholds without emitting scientific conclusions.
patterns-established:
  - "Pairwise evidence: every retained and excluded source-row ID is recorded with effective n."
  - "Candidate evidence: formula, parameters, score, source location, and sensitivity accompany interpretation labels."
requirements-completed: [ANL-03, ANL-04]
duration: 14min
completed: 2026-07-14
---

# Phase 3 Plan 02: Explicit EDA and Candidate Analysis Summary

**Selected-variable EDA and group-local robust candidate scoring now expose exact sample sets, multiplicity, formulas, thresholds, and sensitivity without hidden searches or conclusions**

## Performance

- **Duration:** 14 min
- **Started:** 2026-07-14T10:01:29Z
- **Completed:** 2026-07-14T10:15:31Z
- **Tasks:** 2
- **Files modified:** 5

## Accomplishments

- Added explicitly binned distributions and source-row-aligned scatter tables with units, exact exclusions, and effective sample counts.
- Added ordered Pearson/Spearman requests using SciPy with alternatives, assumptions, planned-comparison families, and explicit no-correction context.
- Added group-local robust MAD outlier scores with every retained score, source-row identity, threshold, median, MAD, and candidate flag.
- Added conservative single-split change-candidate score curves, internal-gap segmentation, best-split evidence, and threshold sensitivity at 0.8, 1.0, and 1.2 multipliers.
- Added stable errors for nonnumeric, missing, all-missing, constant, short, duplicate-axis, and nonmonotonic-axis inputs plus an informational no-candidate control diagnostic.

## Task Commits

Each task was committed atomically:

1. **Task 1: Implement selected distributions, scatter tables, and correlations** - `c02a151` (feat)
2. **Task 2: Implement robust outlier and conservative change candidates** - `0822ccf` (feat)

## Files Created/Modified

- `src/labrecipe/analyses/eda.py` - Strict EDA parameters, selected-pair execution, exclusion evidence, SciPy correlations, and descriptors.
- `src/labrecipe/analyses/candidates.py` - Robust outlier and change-candidate formulas, segmentation, score tables, sensitivity, diagnostics, and descriptors.
- `src/labrecipe/analyses/builtins.py` - Deterministic registration for all five new analysis operations.
- `tests/test_eda_analysis.py` - Exact histogram, scatter, correlation, missing-policy, multiplicity, and group-isolation proofs.
- `tests/test_candidate_analysis.py` - Exact robust-score, split-location, sensitivity, control, gap, invalid-axis, and terminology proofs.

## Decisions Made

- Histogram bin edges are either explicitly supplied or deterministically resolved from an explicit positive bin count and preserved in result evidence.
- Correlation pair filtering is performed once against both selected columns, so coefficients, p-values, retained rows, and effective n use the identical sample set.
- Change scoring evaluates only contiguous retained segments and never constructs a split across an internal excluded point.
- A below-threshold best score is retained for audit but has `candidate=false`, no candidate split, and a stable informational diagnostic.

## Deviations from Plan

None - the requested EDA and candidate operations, policies, evidence, controls, and registrations were implemented within Plan 03-02 scope.

## Issues Encountered

- Repository-wide Ruff format checking reports pre-existing formatting differences in 26 files. All five Plan 03-02 files pass Ruff format and lint checks; unrelated files were not rewritten.

## Verification

- `.venv/bin/python -W error -m pytest -q`: 223 passed
- `.venv/bin/ruff check .`: passed
- Plan-file Ruff format check: passed
- `.venv/bin/python -m build --no-isolation`: sdist and wheel built successfully
- `git diff --check`: passed

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

- Plan 03-03 can render distribution, scatter, candidate, and trace evidence without recalculating hidden sample sets.
- Candidate records expose stable source rows, score curves, units, parameters, sensitivity, and nonconclusive interpretation for downstream figures and bundles.

---
*Phase: 03-analysis-and-evidence-bearing-visualization*
*Completed: 2026-07-14*
