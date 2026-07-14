---
phase: 04-deterministic-evidence-bundle-and-user-surfaces
plan: "04"
subsystem: unified-engine-and-user-surfaces
tags: [engine, python-api, click, parity, randomness, deterministic-rendering]
requires:
  - phase: 04-03
    provides: pure bundle assembly and atomic no-overwrite artifact publication
provides:
  - One mode-aware execution engine for validate, inspect, plan, analyze, and run
  - Equivalent Python and Click facades with typed failures and documented exit classes
  - Operation-scoped RNG contexts and stable same-environment PNG/SVG/PDF bytes
  - Installed-wheel CSV and bounded-XLSX execution proof
affects: [phase-05, validation, documentation, release]
tech-stack:
  added: [click]
  patterns:
    - Every public surface constructs one EngineRequest and delegates to execute
    - Dry modes stop at explicit source, science, and publication boundaries
    - Stochastic operations receive only a stable operation-derived Generator
key-files:
  created:
    - src/labrecipe/engine.py
    - src/labrecipe/cli.py
    - tests/fixtures/recipe-complete.yaml
    - tests/test_engine_modes.py
    - tests/test_cli.py
    - tests/test_cli_api_parity.py
  modified:
    - src/labrecipe/api.py
    - src/labrecipe/registry.py
    - src/labrecipe/randomness.py
    - src/labrecipe/visualization/renderer.py
    - pyproject.toml
key-decisions:
  - Python and CLI are formatting adapters over the same frozen EngineRequest and typed mode results.
  - Run validates the final target before scientific execution and publishes exactly once after one science pass.
  - Renderer bytes are stable within one environment while cross-environment equivalence remains semantic and tolerance-aware.
patterns-established:
  - "One engine: safe load and resolution → explicit mode boundary → optional science → optional atomic publication."
  - "One error model: typed Python exceptions map deterministically to CLI exit 2, 3, or 4 without traceback or partial success."
requirements-completed: [ING-02, EVD-01, EVD-02, EVD-03, EVD-04, EVD-05, EVD-06, API-01, API-02, API-03]
duration: 13min
completed: 2026-07-14
---

# Phase 4 Plan 04: Unified Engine, Python API, and Click CLI Summary

**Python and the installed `labrecipe` command now execute the same mode-aware engine, produce equivalent CSV/XLSX evidence bundles, and preserve deterministic scientific and publication boundaries**

## Performance

- **Duration:** 13 min
- **Completed:** 2026-07-14T11:25:31Z
- **Tasks:** 2
- **Files modified:** 19

## Accomplishments

- Added frozen validate, inspect, plan, analyze, and run modes with one request/result contract and one safe loader, registry, resolver, planner, science path, bundle assembler, and publisher.
- Enforced mode boundaries: validate and plan do not read the source, inspect reads without scientific execution or output, analyze runs in memory, and run alone preflights then atomically publishes.
- Refactored every Python facade to delegate to the engine, including exact plan/explain behavior and a stable `run_recipe` result.
- Added run-scoped operation contexts that derive stochastic generators from seed, category, and stable operation ID and record complete RNG evidence without consulting global NumPy state.
- Stabilized same-environment PNG, SVG, and PDF bytes through canonical renderer identity and fixed metadata while retaining semantic cross-environment comparison evidence.
- Added the Click console entry point with validate, inspect, plan, explain, and run commands, canonical JSON or readable text, and expected-failure exits 2/3/4 without tracebacks.
- Proved API/CLI parity for complete CSV and bounded named-sheet XLSX recipes, including run identity, science, inventory, diagnostics, provenance, workbook facts, and artifact hashes.

## Task Commits

1. **Task 1: Route validate, inspect, plan/explain, and run through one engine** - `21ed0b6` (feat)
2. **Task 2: Add thin Click commands, exit codes, wheel entry point, and API/CLI parity** - `7e402ab` (feat)

## Files Created/Modified

- `src/labrecipe/engine.py` - Unified mode-aware orchestration and typed results.
- `src/labrecipe/api.py` and `src/labrecipe/__init__.py` - Stable Python facades and exports over the engine.
- `src/labrecipe/registry.py`, `src/labrecipe/randomness.py`, and science runners - Typed stochastic descriptors, operation contexts, and one run-scoped randomness service.
- `src/labrecipe/visualization/renderer.py` and models - Stable renderer configuration, bytes, and environment evidence.
- `src/labrecipe/artifacts.py` and `src/labrecipe/bundle.py` - Pre-science target validation and renderer evidence propagation.
- `src/labrecipe/cli.py`, `src/labrecipe/errors.py`, and `pyproject.toml` - Click commands, exit taxonomy, and installed console script.
- `tests/fixtures/recipe-complete.yaml` and three new test modules - Complete mode, determinism, error, distribution, and API/CLI parity coverage.

## Decisions Made

- Kept source selection, defaults, planning, science, and output behavior inside the engine; CLI commands only call a facade once and serialize its typed return.
- Rejected invalid, existing, aliased, or symlinked output targets before science so run cannot spend computation on an impossible publication.
- Gave stochastic operations a cached operation-derived generator and verified plan/runtime RNG evidence before manifest assembly.
- Treated renderer byte identity as same-environment evidence only and retained canonical plot spec/data plus declared tolerances as the cross-environment scientific contract.

## Deviations from Plan

- Added output-target preflight before scientific execution so existing or unsafe targets fail without invoking science; this closes the plan's explicit no-partial-computation acceptance boundary.
- Introduced Recipe, Source, and Render base error classes so the exact documented CLI exit taxonomy can be expressed without catch-and-recompute logic.

## Issues Encountered

- macOS exposes `/tmp` through a symbolic link, and the artifact-store security contract correctly rejected it. Installed-wheel publication smoke tests used the canonical `/private/tmp` target instead.
- The temporary wheel environment inherited no project dependencies, so the built wheel was installed with `--no-deps` and exercised against the already locked workspace dependency set without importing LabRecipe from the checkout.

## Verification

- `.venv/bin/python -m pytest -W error -q`: 326 passed
- Plan 04-04 focused engine/CLI/parity tests: 14 passed
- `.venv/bin/ruff check src tests`: passed
- `.venv/bin/python -m build --no-isolation`: sdist and wheel built successfully
- Installed-wheel `labrecipe` help/validate/inspect/run CSV smoke: passed
- Installed-wheel plan/inspect/run bounded-XLSX smoke with openpyxl: passed
- `git diff --check`: passed

## User Setup Required

None.

## Next Phase Readiness

- Phase 4 is complete: ingestion through atomic evidence publication is now exposed identically through Python and CLI.
- Phase 5 can focus on supported-platform CI, representative clean/dirty datasets, documentation, repository governance, and release hardening.

---
*Phase: 04-deterministic-evidence-bundle-and-user-surfaces*
*Completed: 2026-07-14*
