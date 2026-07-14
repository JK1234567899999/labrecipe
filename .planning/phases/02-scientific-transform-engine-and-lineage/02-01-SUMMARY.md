---
phase: 02-scientific-transform-engine-and-lineage
plan: "01"
subsystem: transform-engine-foundation
tags: [immutable-stages, lineage, grouping, pydantic, atomic-runner, scipy]
requires: [01-package-recipe-and-input-contract]
provides:
  - Copy-isolated named dataframe snapshots and persistent stage store
  - Deterministic raw and derived lineage identifiers with complete transform records
  - Central group/replicate partitioning and validated row-semantics reassembly
  - Typed transform registry, pure stage-schema planning, and failure-atomic runner
affects: [02-02, 02-03, 02-04, phase-3, phase-4]
tech-stack:
  added: [scipy>=1.15]
  patterns: [persistent-stage-store, stable-source-row-ids, typed-schema-effects, publish-after-validation]
key-files:
  created:
    - src/labrecipe/transforms/__init__.py
    - src/labrecipe/transforms/models.py
    - src/labrecipe/transforms/lineage.py
    - src/labrecipe/transforms/grouping.py
    - src/labrecipe/transforms/runner.py
    - tests/test_transform_contract.py
    - tests/test_transform_runner.py
  modified:
    - pyproject.toml
    - src/labrecipe/errors.py
    - src/labrecipe/registry.py
    - src/labrecipe/plan.py
key-decisions:
  - StageStore is persistent and insertion ordered so failed transforms cannot mutate or partially publish prior state.
  - Source logical-record IDs, not pandas indexes, are authoritative for masks, partitioning, filtering, and reordering.
  - TransformDescriptor combines strict parameters, explicit row semantics, deterministic schema effects, provider facts, preconditions, and one pure callable.
  - Planning propagates ordered stage schemas before source I/O; runtime publication requires an exact match to that schema.
requirements-completed: [TRN-01, TRN-08]
duration: 10 min
completed: 2026-07-14
---

# Phase 2 Plan 01: Immutable Transform Engine Foundation Summary

**Persistent named snapshots, deterministic lineage, group-safe row handling, and typed atomic execution form the non-mutating foundation for every scientific transform**

## Performance

- **Duration:** 10 min
- **Started:** 2026-07-14T09:00:05Z
- **Completed:** 2026-07-14T09:09:30Z
- **Tasks:** 3
- **Files modified:** 11

## Accomplishments

- Added frozen `FrameSnapshot`, `PointMask`, `MethodEvidence`, `TransformOutcome`, `TransformRecord`, `TransformRunResult`, and persistent `StageStore` contracts with defensive dataframe ownership.
- Added domain-separated canonical raw/derived lineage identities whose inputs include source, recipe, parser, column, parent, provider, effective parameter, and stage-schema facts.
- Implemented one first-seen group-then-replicate policy preserving missing keys and stable source-row IDs, with exact preserve/filter/reorder reassembly evidence and structured isolation failures.
- Extended registry/planning with strict Pydantic transform parameters and deterministic add/drop/rename/preserve schema effects, including pre-I/O column collision, stale reference, and unit compatibility rejection.
- Implemented ordered transform execution that validates every partition and runtime schema before publishing one complete output snapshot and record; failures expose only raw and previously successful stages.

## Task Commits

Each task was committed atomically:

1. **Task 1: Define copy-isolated snapshots, stage records, masks, and deterministic lineage** - `2969955` (feat)
2. **Task 2: Enforce one stable group and replicate partition policy** - `3e99588` (feat)
3. **Task 3: Extend the registry and execute transforms atomically in recipe order** - `47fa65d` (feat)

## Files Created/Modified

- `pyproject.toml` - Adds SciPy as the Phase 2 core numerical dependency.
- `src/labrecipe/errors.py` - Structured `TransformError` with step/group and safe partial-state evidence.
- `src/labrecipe/registry.py` - Typed transform descriptors, column schemas, and deterministic schema effects.
- `src/labrecipe/plan.py` - Strict effective parameter validation and ordered stage-schema propagation.
- `src/labrecipe/transforms/models.py` - Immutable snapshot, mask, evidence, record, outcome, store, and result contracts.
- `src/labrecipe/transforms/lineage.py` - Canonical raw and parent-derived lineage IDs.
- `src/labrecipe/transforms/grouping.py` - Stable partition contexts and validated row reassembly.
- `src/labrecipe/transforms/runner.py` - Group-safe ordered execution and publish-after-validation atomicity.
- `src/labrecipe/transforms/__init__.py` - Stable transform foundation exports.
- `tests/test_transform_contract.py` - Mutation, JSON safety, lineage, registry, and pure planning proofs.
- `tests/test_transform_runner.py` - Partition, reassembly, branching, failure atomicity, and grouped equivalence proofs.

## Decisions Made

- Kept legacy static `RegistryEntry` support for Phase 1 planning while requiring `TransformDescriptor` for executable transform runtime entries.
- Used a persistent `StageStore.publish()` return value rather than in-place insertion so exceptions retain an unmodified prior store by construction.
- Reassembled row-preserving transforms by original source-row identity, while filter/reorder results concatenate in first-seen partition order and record removed/order facts.
- Made the planned role/unit schema authoritative and reconstructed runtime metadata from actual dtypes only after exact output-column validation.
- Allowed accumulated exclusion masks to reference source rows no longer present in a filtered snapshot, preserving audit evidence across stages.

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered

None.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

- Plans 02-02 and 02-03 can register missing/structural/unit and signal operations against the same descriptor, grouping, outcome, and runner contracts.
- Full verification passes 86 warning-free tests, Ruff, no-isolation sdist/wheel build, and diff checks.
- No filesystem output, CLI, analysis, rendering, artifact, or general-DAG behavior was introduced.

---
*Phase: 02-scientific-transform-engine-and-lineage*
*Completed: 2026-07-14*
