---
phase: 04-deterministic-evidence-bundle-and-user-surfaces
plan: "01"
subsystem: excel-ingestion
tags: [xlsx, openpyxl, defusedxml, zip, source-diagnostics]
requires:
  - phase: 01-02
    provides: byte-faithful source hashing and common LoadedDataset contract
  - phase: 01-03
    provides: pre-I/O planning and inspection facade
provides:
  - Strict closed-range named-sheet XlsxSourceSpec behind the excel extra
  - Same-byte bounded ZIP, XML, and openpyxl workbook adapter
  - Formula, merged-cell, hidden-state, archive, and dimension diagnostics
  - XLSX parser facts and cell-aware source locations on LoadedDataset
affects: [04-02, 04-03, 04-04, manifest, engine, cli]
tech-stack:
  added: [openpyxl, defusedxml]
  patterns:
    - Optional providers validated before source access and imported only on xlsx dispatch
    - Exact input bytes feed independent formula and cached-value workbook views
    - Closed A1 range bounds every worksheet value read
key-files:
  created:
    - src/labrecipe/data/excel.py
    - tests/test_excel_source.py
  modified:
    - pyproject.toml
    - src/labrecipe/recipe/models.py
    - src/labrecipe/data/models.py
    - src/labrecipe/data/sources.py
    - src/labrecipe/plan.py
key-decisions:
  - XLSX input requires one exact worksheet name and one finite closed A1 range; active-sheet and index selection are impossible.
  - Formula values are never evaluated; cached mode rejects every formula lacking a saved cache.
  - Merged non-anchor cells remain missing and are never filled from an anchor.
patterns-established:
  - "Workbook trust boundary: fingerprint once, preflight ZIP/XML, then parse independent BytesIO views of those exact bytes."
  - "Optional reader boundary: core metadata has no unmarked Excel dependency and planning emits the install hint before I/O."
requirements-completed: [ING-02]
duration: 12min
completed: 2026-07-14
---

# Phase 4 Plan 01: Bounded XLSX Source Adapter Summary

**One explicitly named worksheet and closed A1 range now enter the ordinary LabRecipe inspection pipeline from fingerprinted workbook bytes, with bounded resources and stable spreadsheet diagnostics**

## Performance

- **Duration:** 12 min
- **Completed:** 2026-07-14T10:43:06Z
- **Tasks:** 2
- **Files modified:** 7

## Accomplishments

- Added the exact `excel` extra while keeping `openpyxl` and `defusedxml` out of unmarked core dependencies, plus pre-source provider validation and resolved provider versions.
- Added a frozen discriminated `XlsxSourceSpec` requiring `.xlsx`, one string sheet name, one closed non-reversed A1 range, an in-range zero-based header, explicit formula/merged policies, fixed engine, and bounded limits.
- Added same-byte ZIP preflight for compressed size, archive members, encryption, total uncompressed bytes, worksheet count, safe relationships, and defused XML parsing.
- Added read-only, no-external-link formula and cached-value workbook views, exact selected-cell reads, formula-cache blocking, merged non-anchor blanks, hidden-state/range/dimension findings, and cell-aware source locations.
- Returned ordinary `LoadedDataset` values with source hash/size, workbook/provider facts, limits, findings, and the same role/unit/inspection path as CSV.

## Task Commits

1. **Task 1: Define the optional bounded xlsx recipe and parser contract** - `f7a8a57` (feat)
2. **Task 2: Fingerprint and read one bounded sheet range with workbook diagnostics** - `3489302` (feat)

## Files Created/Modified

- `src/labrecipe/data/excel.py` - Bounded ZIP/XML/openpyxl adapter and stable workbook findings.
- `src/labrecipe/recipe/models.py` - Strict discriminated XLSX source schema and fixed resource limits.
- `src/labrecipe/data/models.py` - XLSX source/parser facts and optional cell coordinates.
- `src/labrecipe/data/sources.py` - Same-read XLSX dispatch into the common source contract.
- `src/labrecipe/plan.py` - Pre-I/O Excel provider validation and resolved provider evidence.
- `pyproject.toml` - Optional `excel` dependency group.
- `tests/test_excel_source.py` - Generated clean and adversarial workbook contract coverage.

## Decisions Made

- Kept optional workbook imports below the XLSX dispatch boundary so installing/importing core does not require the Excel engine.
- Used defused XML only for bounded archive metadata and ambiguity diagnostics; openpyxl remains the sole declared cell-value engine.
- Preserved explicit blank cells and selected trailing cells instead of dropping or repairing workbook data.

## Deviations from Plan

None - the optional schema, pre-I/O provider check, same-byte bounded reader, common dataset contract, and adversarial diagnostics were delivered within scope.

## Issues Encountered

- Openpyxl-generated formulas do not contain cached results. The cached-value test edits only the generated worksheet XML to provide a saved cache and proves that the adapter reads it without evaluating the formula.
- Pillow may import `defusedxml` transitively through Matplotlib when it happens to be installed; wheel metadata verification therefore proves the core boundary by checking that both Excel requirements are marked only with `extra == 'excel'`, while blocking direct openpyxl import during the core smoke test.

## Verification

- `.venv/bin/python -W error -m pytest -q`: 263 passed
- XLSX/source/inspection focused suite: 41 passed
- `.venv/bin/ruff check src tests`: passed
- `.venv/bin/python -m build --no-isolation`: sdist and wheel built successfully
- Installed core wheel: imports with openpyxl blocked; Excel dependencies occur only behind the `excel` marker
- Installed Excel wheel path: provider planning and generated-workbook load passed
- `git diff --check`: passed

## User Setup Required

Install `labrecipe[excel]` only when `.xlsx` sources are required.

## Next Phase Readiness

- Plan 04-02 can serialize the common source/parser facts without a source-format branch.
- Plan 04-03 manifests can record exact workbook limits, provider versions, selected range, findings, and raw workbook identity.

---
*Phase: 04-deterministic-evidence-bundle-and-user-surfaces*
*Completed: 2026-07-14*
