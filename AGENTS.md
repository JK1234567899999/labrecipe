# LabRecipe Agent Guide

## Project Context

LabRecipe is an open-source Python package for recipe-driven, reproducible analysis of local experimental time-series and parameter-sweep data.

Before changing the repository, read:

1. `.planning/STATE.md`
2. `.planning/PROJECT.md`
3. `.planning/REQUIREMENTS.md`
4. `.planning/ROADMAP.md`
5. The active phase context and plan, when present

The core value is that the same raw data and resolved recipe reproduce the same preprocessing, scientific results, figures, diagnostics, and provenance within the documented equivalence contract.

## Workflow

- Use the GSD workflow so plans, requirements, and project state remain synchronized.
- Use `$gsd-discuss-phase N` before planning a phase, `$gsd-plan-phase N` to create executable plans, and `$gsd-execute-phase N` to implement them.
- Use `$gsd-quick` only for genuinely small, self-contained changes and `$gsd-debug` for investigations.
- Do not implement future-phase or v2 features while executing the current phase.
- Keep commits scoped to the active plan and preserve unrelated user changes.

## Scientific Computing Rules

Act as a data scientist and scientific computing assistant.

1. Inspect dataset structure first: columns, units, sampling intervals, grouping, missing/non-finite values, duplicates, and ordering.
2. Make preprocessing explicit: missing-data handling, filtering, smoothing, normalization, unit conversion, resampling, and baseline correction must be named and parameterized.
3. Provide exploratory analysis: relevant time series, distributions, scatter/correlation views, summaries, and quality diagnostics.
4. Use appropriate statistical and signal-analysis methods and surface their assumptions, effective sample counts, warnings, and limitations.
5. Prefer clear Python built from NumPy, pandas, SciPy, Matplotlib, Pydantic, PyYAML, Pint, and Click.
6. Explain results in terms of the experiment; do not turn anomaly or change-point candidates into physical conclusions automatically.
7. Ensure analyses can be reproduced from raw input, resolved recipe, code, environment facts, and generated artifacts.
8. Avoid unnecessary complexity. Prefer transparent methods and narrow, testable interfaces.

## Non-Negotiable Invariants

- Raw inputs are immutable and hashed before parsing.
- No hidden sort, drop, interpolation, dtype coercion, unit inference, smoothing, baseline choice, or parameter tuning.
- YAML recipes are safely loaded, strictly validated, versioned, and preserved in submitted and resolved forms.
- Transforms create named logical stages and do not mutate raw or prior stages.
- Group and replicate boundaries are preserved unless an explicit operation says otherwise.
- Every metric and figure identifies its source stage, columns, units, exclusions, and relevant diagnostics.
- CLI and Python API call the same execution engine and use the same defaults.
- Only the artifact store writes final outputs; runs publish atomically after the complete inventory and hashes validate.
- Reproducibility distinguishes exact logical structure, tolerance-based numerical equivalence, and environment-specific rendered bytes.
- Third-party plugins and executable recipe content are not part of v1.

## Verification Expectations

- Add focused unit tests for every operation and edge condition.
- Use dirty-data fixtures for parser ambiguity, missing/non-finite values, duplicate or irregular axes, short groups, and unit errors.
- Verify transforms do not mutate inputs and grouped execution does not cross group boundaries.
- Test CLI/API parity, failure cleanup, artifact traceability, and the built wheel.
- Use semantic and tolerance-aware plot/numeric tests; do not treat cross-platform image-byte equality as scientific correctness.
