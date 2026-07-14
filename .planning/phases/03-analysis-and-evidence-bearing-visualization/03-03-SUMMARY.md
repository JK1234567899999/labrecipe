---
phase: 03-analysis-and-evidence-bearing-visualization
plan: "03"
subsystem: scientific-visualization
tags: [matplotlib, png, svg, pdf, plot-evidence, scientific-api]
requires:
  - phase: 03-01
    provides: immutable named-stage analysis results and lineage
  - phase: 03-02
    provides: exact distribution/scatter tables and candidate evidence
provides:
  - Strict resolved figure specifications and typed in-memory rendering results
  - Isolated PNG/SVG/PDF Matplotlib rendering with packaged style
  - Evidence-bearing trace overlays, distributions, and scatter figures
  - One analyze_source facade for transforms, analyses, and figures
affects: [04-01, artifact-store, manifest, cli-run, evidence-bundles]
tech-stack:
  added: [matplotlib]
  patterns:
    - Object-oriented Matplotlib figures inside rc_context with in-memory BytesIO assets
    - Exact analysis-table rendering without numerical recomputation
    - One non-publishing scientific orchestration path for Phase 4 reuse
key-files:
  created:
    - src/labrecipe/resources/labrecipe.mplstyle
    - src/labrecipe/visualization/models.py
    - src/labrecipe/visualization/renderer.py
    - src/labrecipe/visualization/builtins.py
    - src/labrecipe/science.py
    - tests/test_visualization.py
    - tests/test_scientific_api.py
  modified:
    - pyproject.toml
    - src/labrecipe/visualization/__init__.py
    - src/labrecipe/registry.py
    - src/labrecipe/plan.py
    - src/labrecipe/api.py
    - src/labrecipe/__init__.py
key-decisions:
  - Figure bytes remain in memory in Phase 3; only Phase 4 may publish final artifacts.
  - Distribution and scatter figures render the exact named AnalysisTable rows.
  - Semantic layers and data references define scientific equivalence independently of rendered bytes.
patterns-established:
  - "Rendering isolation: package style plus rc_context, object-oriented Figure, BytesIO, and unconditional clear."
  - "Plot provenance: canonical spec, stages, lineages, units, rows, masks, gaps, diagnostics, and semantic layers travel together."
requirements-completed: [VIZ-01, VIZ-02, VIZ-03]
duration: 10min
completed: 2026-07-14
---

# Phase 3 Plan 03: Evidence-Bearing Visualization and Scientific Facade Summary

**Declarative trace, distribution, and scatter specifications now produce isolated PNG/SVG/PDF bytes with semantic source evidence through one end-to-end in-memory scientific API**

## Performance

- **Duration:** 10 min
- **Started:** 2026-07-14T10:15:31Z
- **Completed:** 2026-07-14T10:25:52Z
- **Tasks:** 3
- **Files modified:** 13

## Accomplishments

- Added strict figure parameters and fully resolved specs covering stages, columns, grouping, dimensions, DPI, formats, labels, limits, style, and exact analysis/table references.
- Added deterministic object-oriented Matplotlib rendering under a packaged style and isolated `rc_context`, returning PNG, SVG, and PDF bytes without user-path writes or leaked figures/global settings.
- Added semantic trace layers that preserve first-seen groups, line breaks, acquisition gaps, missing/imputed/excluded/edge markers, units, stable source-row IDs, and derived-stage exclusions absent from current rows.
- Added distribution and scatter rendering directly from exact named `AnalysisTable` rows, with lineage, effective sample counts, exclusions, diagnostics, and table references.
- Added `ScientificRunResult`, internal `execute_science`, and public `analyze_source` so planning, inspection, transforms, analyses, and figures run once in order without publication.

## Task Commits

Each task was committed atomically:

1. **Task 1: Define strict figure specifications and isolated in-memory rendering** - `e370c64` (feat)
2. **Task 2: Render evidence-bearing traces, distributions, and scatter relationships** - `a7bcce0` (feat)
3. **Task 3: Integrate the Phase 3 in-memory scientific facade** - `0066533` (feat)

## Files Created/Modified

- `src/labrecipe/visualization/models.py` - Strict resolved specs and frozen asset/evidence/result contracts.
- `src/labrecipe/visualization/renderer.py` - OO Matplotlib trace/table rendering, semantic layers, masks, gaps, assets, and failure isolation.
- `src/labrecipe/visualization/builtins.py` - Deterministic typed registration for trace overlay, distribution, and scatter figures.
- `src/labrecipe/resources/labrecipe.mplstyle` - Packaged stable plotting style.
- `src/labrecipe/science.py` - Shared in-memory transform-analysis-render orchestration and result contract.
- `src/labrecipe/api.py` and `src/labrecipe/__init__.py` - Public `analyze_source` facade and stable Phase 3 types.
- `src/labrecipe/registry.py` and `src/labrecipe/plan.py` - Typed figure descriptors and pre-I/O figure/table/stage validation.
- `tests/test_visualization.py` and `tests/test_scientific_api.py` - Format signatures, isolation, semantic layers, exact tables, planning failures, provenance, and vertical-slice tests.

## Decisions Made

- Kept Figure objects entirely internal; public results expose only bytes and frozen semantic evidence.
- Used source-row masks retained on snapshots as the authority for point layers, with raw-stage fallback for excluded rows absent from a derived stage.
- Used analysis result tables as the authority for distribution bins and scatter pairs, preventing rendering-time denominator or calculation changes.
- Included Matplotlib provider versions in resolved planning identity so rendering dependencies participate in reproducibility evidence.

## Deviations from Plan

None - strict planning, isolated in-memory assets, all three figure kinds, semantic evidence, and the integrated scientific facade were delivered within scope.

## Issues Encountered

- Matplotlib reported an unwritable default user cache in the sandbox. Verification used a writable `MPLCONFIGDIR`; runtime rendering remained in-memory and the installed wheel smoke test succeeded.
- Repository-wide Ruff format checking still identifies unrelated pre-existing format differences; every Plan 03-03 file passes format and lint checks.

## Verification

- `.venv/bin/python -W error -m pytest -q`: 239 passed
- `.venv/bin/ruff check .`: passed
- Plan-file Ruff format check: passed
- `.venv/bin/python -m build --no-isolation`: sdist and wheel built successfully
- Installed-wheel smoke: public Phase 3 API and packaged mplstyle found successfully
- `git diff --check`: passed

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

- Phase 3 is complete; Phase 4 can serialize the exact `ScientificRunResult` through one artifact store without recomputing scientific results.
- Figure bytes, canonical specs, semantic layers, source references, diagnostics, and provider identities are ready for manifests and atomic publication.

---
*Phase: 03-analysis-and-evidence-bearing-visualization*
*Completed: 2026-07-14*
