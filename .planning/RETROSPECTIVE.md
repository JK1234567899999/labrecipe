# v1.0 Initial Release Retrospective

**Shipped:** 2026-07-14  
**Scope:** Planning milestone v1.0; Python package 0.1.0; 5 phases, 18 plans, 42 tasks, 41 requirements

## What We Built

LabRecipe became an installable Python package for recipe-driven experimental analysis. It reads
bounded tabular sources without modifying them, applies explicit group-safe scientific transforms,
computes contextual analysis, renders evidence-bearing figures, and atomically publishes a
trace-complete bundle through equivalent Python and CLI interfaces.

## What Worked Well

- Goal-backward phase verification kept every requirement tied to executable evidence.
- Immutable named stages and a shared engine prevented API, CLI, and provenance drift.
- Synthetic controls made clean, dirty, grouped, and spreadsheet behavior reproducible offline.
- Exact structural checks before numerical tolerances exposed scientific-contract errors early.
- Independent phase and milestone audits found no orphaned requirements or disconnected flows.

## What Was Inefficient

- Validation metadata in early phases became stale and needed a final synchronization pass.
- Formatting and typing release baselines were integrated late, increasing final hardening work.
- The bundled Python environment required extra care when proving isolated wheel installs.
- Strict mypy currently covers the public correctness boundary rather than the entire historical package.

## Patterns to Keep

- Plan and validate all scientific operations before filesystem publication.
- Preserve source identity, masks, units, effective parameters, and provider facts at every stage.
- Compare logical structure and missingness exactly, then apply declared numeric tolerances.
- Build once, test the exact wheel, hash the artifact, and publish only those verified bytes.
- Treat exploratory scores as candidates with assumptions and sensitivity, never conclusions.

## Next Milestone Inputs

- Observe the full hosted compatibility matrix after a remote repository exists.
- Configure branch/tag protection, the protected PyPI environment, and Trusted Publisher.
- Collect real experimental-user feedback before expanding formats, transforms, or convenience outputs.
- Consider extending strict typing beyond the three public correctness-boundary modules.
