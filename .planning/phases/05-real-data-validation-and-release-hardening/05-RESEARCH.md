# Phase 5 Research: Real-Data Validation and Release Hardening

**Researched:** 2026-07-14
**Status:** Complete
**Confidence:** HIGH for packaging, CI, documentation, community, and release contracts; MEDIUM for future performance thresholds requiring larger user exports

## Phase Objective

Phase 5 proves the already-built product rather than extending it. The release is credible only if committed recipes survive dirty scientific inputs, the built wheel works outside the checkout on every supported Python/OS/extra combination, documentation examples execute, and publication cannot substitute a different artifact or long-lived credential.

## Upstream Readiness Gate

Require Phase 4 verification to pass API-01..03 and EVD-01..06 before release work. Phase 5 examples may expose a core defect, but fixes must be routed back to the owning phase or a focused gap plan; docs, fixtures, or tolerances must not conceal a failing scientific contract.

## Representative Corpus Design

Commit four compact examples with source data, recipe, `expected.json`, and README/source-license metadata:

1. `clean_time_series`: finite regular axis and linear signal, giving exact known mean, slope/gradient, extrema, and trapezoidal area.
2. `dirty_time_series`: explicit missing/positive-infinity values, duplicate/out-of-order coordinates, an acquisition gap, and multiple replicates. The recipe names sort, duplicate, and missing policies and keeps their masks/diagnostics visible.
3. `grouped_sweep`: at least two devices and two replicates with interleaved source rows and known current/voltage relationships, proving group isolation and experimental-unit counts.
4. `xlsx_named_range`: a committed `.xlsx` with visible `SweepData` sheet and closed range, plus another non-selected sheet, executed only with the `excel` extra and matched semantically to a delimited counterpart.

`expected.json` is authoritative for exact diagnostic codes/severities/counts, group/mask/source-row facts, artifact path inventory, units, and named trace links; each floating metric names `rtol` and `atol`. Tests re-hash original inputs before/after, run into temporary new directories, validate the manifest/inventory, compare through package equivalence policies, and never compare cross-platform PNG/PDF bytes.

## Documentation Architecture

Use Sphinx with MyST Markdown. Build with warnings as errors and keep the main navigation small:

- install and five-minute quickstart using one committed recipe through CLI and Python;
- complete recipe/schema reference with generated JSON Schema and examples of strict errors;
- CLI/API reference for validate, inspect, plan/explain, and run plus exit codes and no-write behavior;
- method assumptions/caveats/citations covering sampling, missing policies, smoothing/filtering, normalization/baselines, summaries/correlation, candidates, and figure evidence;
- troubleshooting organized by stable diagnostic codes and optional extras;
- reproducibility contract separating exact logical/mask/unit facts, tolerance-based numeric facts, and environment-specific rendered bytes;
- contributor development/test/build/docs/release instructions.

Tests should build docs, verify internal links/schema drift, execute quickstart recipes, and assert documented public names/commands exist. Documentation cannot claim `verify`, plugins, or unsupported formats.

## Community and Package Metadata

Use the complete Apache License 2.0 text and PEP 621 metadata pointing to `LICENSE`, README, supported Python classifiers 3.12–3.14, repository/docs/issues URLs, and typed package resources. Add Contributor Covenant 2.1, contribution/development rules, private security reporting and supported-version policy, `CITATION.cff`, changelog, and a release checklist. Scientific-method contributions require references, parameter/precondition documentation, dirty/control fixtures, no-mutation/group-isolation proof, and provenance/diagnostic hooks.

## CI and Built-Wheel Validation

Use one quality job plus a compatibility matrix with exact dimensions:

```text
os = ubuntu-latest, macos-latest, windows-latest
python = 3.12, 3.13, 3.14
install = core, excel
```

Every matrix job builds the wheel, installs that wheel outside the checkout, imports LabRecipe, runs the console help, and executes the applicable examples. Core runs all non-Excel examples and the missing-`excel` preflight failure; Excel runs all four. A quality job runs Ruff, mypy, full pytest, docs warnings-as-errors, build, distribution metadata checks, workflow static checks, and source/wheel/sdist inventory checks. Normal jobs use `contents: read`; action references are immutable 40-hex commits.

## Trusted Release Workflow

Trigger on `v*.*.*`. A build job verifies tag equals `v{project.version}`, tests, builds one sdist and pure-Python wheel, runs metadata checks and installed-wheel smoke, writes SHA-256 sums, and uploads immutable artifacts. A separate publish job downloads only those artifacts, verifies hashes, uses a protected `pypi` environment with `id-token: write`, and calls the official PyPI publish action once. It never checks out/rebuilds and contains no token secret. Repository tests parse workflow YAML to assert trigger, permissions, environment, artifact handoff, full-SHA pins, and absence of password/token fields.

Actual publication is not an automated phase test. `RELEASING.md` records one-time PyPI Trusted Publisher setup, protected environment/tag configuration, package-name/trademark recheck, changelog/version/citation synchronization, and post-release install verification.

## Validation Architecture

### Test Layers

1. **Example semantic integration:** all committed recipes, exact diagnostics/masks/units/inventory/trace, per-metric tolerances, no source mutation.
2. **Documentation:** warnings-as-errors build, schema drift, link/public-name checks, and executable quickstart recipes.
3. **Distribution:** wheel/sdist metadata and inventory; clean installed-wheel import, CLI, core and Excel smoke.
4. **Compatibility:** 18-job Python/OS/install matrix with example invariants.
5. **Workflow/security:** static YAML checks for immutable actions, least permissions, OIDC, protected environment, build/publish separation, and no long-lived secret.

### Requirement-to-Test Map

| Requirement | Primary automated proof |
|-------------|-------------------------|
| OSS-01 | 18-job matrix plus clean built-wheel core/Excel install, import, CLI, and recipe smoke |
| OSS-02 | parameterized example test over clean/dirty/grouped/xlsx expected invariants |
| OSS-03 | Sphinx `-W` build, schema/public-command drift tests, and executable quickstart |
| OSS-04 | repository-file checks, metadata validation, workflow static tests, build/twine checks, and OIDC separation |

### Commands

```bash
.venv/bin/python -m pytest tests/test_examples.py -q
.venv/bin/python -m pytest tests/test_docs.py -q
.venv/bin/python -m sphinx -W --keep-going -b html docs docs/_build/html
.venv/bin/python -m pytest tests/test_distribution.py tests/test_workflows.py -q
.venv/bin/python -m build
.venv/bin/python -m twine check dist/*
```

## Planning Implications

Use three plans with separate ownership:

1. Representative example corpus and semantic scientific-invariant harness.
2. User/developer documentation, schema drift tests, license, contribution, conduct, security, citation, and release guidance.
3. Package metadata/lock, 18-job CI, clean built-wheel smoke, and trusted OIDC PyPI workflow.

Plan 2 depends on the committed example paths from Plan 1; Plan 3 depends on both so CI executes the complete corpus and docs.

## Sources

- `.planning/research/STACK.md`
- `.planning/research/FEATURES.md`
- `.planning/research/PITFALLS.md`
- `.planning/research/SUMMARY.md`
- `.planning/research/ARCHITECTURE.md`
- `.planning/REQUIREMENTS.md`
- Phase 1–4 executable plans under `.planning/phases/`

---
*Phase 5 research complete: 2026-07-14*
