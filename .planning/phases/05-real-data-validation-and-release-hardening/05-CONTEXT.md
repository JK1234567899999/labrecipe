# Phase 5: Real-Data Validation and Release Hardening - Context

**Gathered:** 2026-07-14
**Status:** Ready for planning
**Mode:** Auto-generated (user delegated all implementation and verification decisions)

<domain>
## Phase Boundary

Validate the complete LabRecipe workflow on representative clean and deliberately dirty time-series, grouped-sweep, and bounded `.xlsx` examples, then ship the documentation, community metadata, supported-platform CI, built-distribution tests, and trusted release automation needed for a responsible v1. This phase hardens and demonstrates the Phase 1–4 contracts; it does not add new scientific methods, change bundle semantics, introduce plugins, or implement v2 verification/export features.

</domain>

<decisions>
## Implementation Decisions

### Representative Example Corpus
- Commit four small redistributable instrument-style examples: clean time series, dirty time series, grouped sweep, and named-sheet/range `.xlsx`. Each has one executable recipe, a provenance/license record, and machine-readable expected diagnostics, masks, metrics with explicit tolerances, and artifact invariants.
- The dirty recipe must explicitly handle its missing/non-finite, duplicate/order, and gap facts; no fixture is made to pass by hiding, editing, or weakening diagnostics.
- Validate exact logical structure, units, group/replicate labels, source-row and NaN/mask facts, diagnostic codes/counts, lineage, inventory, and hashes. Validate floating results with per-metric tolerances and figures through plot specification/data references, not cross-platform rendered byte equality.
- Every tutorial recipe is executed in CI through the built package. The core install runs all non-Excel examples and proves the missing-extra diagnostic; `labrecipe[excel]` also runs the `.xlsx` example.

### Documentation and Community Contract
- Use Sphinx + MyST with warnings as errors. Provide quickstart, recipe/schema, CLI/API, method assumptions/caveats/citations, troubleshooting/diagnostics, and reproducibility-contract sections.
- Quickstart commands and snippets use the same committed recipes and are smoke-tested; schema resources are regenerated from the authoritative Pydantic recipe model and checked for drift.
- Provide Apache-2.0 `LICENSE`, `CONTRIBUTING.md`, `DEVELOPMENT.md`, Contributor Covenant `CODE_OF_CONDUCT.md`, `SECURITY.md`, `CITATION.cff`, changelog/release guidance, and complete package metadata. Do not invent user/adoption metrics or unsupported compatibility claims.

### Compatibility and Distribution
- Test the full Cartesian matrix: Python 3.12, 3.13, and 3.14 × Ubuntu, macOS, and Windows × core and `excel` installation modes (18 compatibility jobs).
- Build one pure-Python wheel and sdist from repository metadata, inspect them, install the wheel in a clean temporary environment outside the checkout, import the public API, run `labrecipe --help`, and execute representative API/CLI smoke recipes.
- Normal CI has read-only repository permissions. Third-party actions use full immutable commit SHAs with version comments; dependency updates are reviewed rather than applied inside scientific runs.

### Trusted Release
- Release only from a semantic `vX.Y.Z` tag matching package and citation versions. Build/test once, upload immutable distribution artifacts, then publish those exact artifacts in a separate protected `pypi` environment.
- Use PyPI Trusted Publishing through GitHub OIDC with `id-token: write` only on the publish job. Store no PyPI password/API token and do not rebuild in the publish job.
- The workflow checks wheel/sdist metadata, wheel install/import/CLI smoke, hashes, and attestations before publishing. Phase execution validates workflow structure but never performs a real public release.

### the agent's Discretion
- Exact documentation prose, example display names, CI job labels, and issue-template styling may be chosen for clarity as long as the contracts and automated checks above remain exact.

</decisions>

<canonical_refs>
## Canonical References

- `.planning/PROJECT.md` — project purpose, compatibility, license, and community integrity constraints.
- `.planning/REQUIREMENTS.md` — OSS-01..04 acceptance scope.
- `.planning/ROADMAP.md` — Phase 5 goal and release success criteria.
- `.planning/research/STACK.md` — supported Python/tooling, CI, packaging, security, and OIDC release decisions.
- `.planning/research/FEATURES.md` — examples, tutorials, contributor path, and tested-documentation expectations.
- `.planning/research/PITFALLS.md` — dirty-data, Excel, numerical/render equality, security, and “looks done” release traps.
- `.planning/research/SUMMARY.md` — representative-data, platform, documentation, and release-hardening priorities.
- `AGENTS.md` — scientific computing and verification invariants.
- `.planning/phases/04-deterministic-evidence-bundle-and-user-surfaces/04-04-PLAN.md` — final engine, API/CLI, wheel entry point, and parity contract Phase 5 validates.

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Phase 1–4 Assets
- The package uses a Python 3.12+ Hatchling `src/` layout with a built wheel.
- `run_recipe` and `labrecipe run` share one engine; inspect/validate/plan/explain have no-write contracts and typed exit classes.
- Completed bundles expose canonical stage/table/report/figure artifacts, manifest traceability, per-artifact equivalence rules, and atomic publication.
- The optional `excel` extra supplies bounded named-sheet `.xlsx` ingestion and parser/workbook diagnostics.

### Integration Points
- Example assertions should consume bundle manifest/equivalence records rather than create a second comparison implementation.
- Documentation and wheel smoke tests must import only stable public names and invoke the installed console entry point.
- Phase 5 must first require a passing Phase 4 verification; it may not patch missing scientific behavior under release/docs tasks.

</code_context>

<specifics>
## Specific Ideas

Use analytically checkable fixtures: a clean linear trace with known mean/area/gradient, a dirty trace whose explicit transforms leave visible masks and gap diagnostics, a multi-device/multi-replicate sweep proving no boundary leakage, and an equivalent bounded workbook. Store expected scientific values and tolerances beside each recipe so review does not depend on opaque golden images.

</specifics>

<deferred>
## Deferred Ideas

- Public plugin SDK, `labrecipe verify`, RO-Crate/PROV export, multi-file cohort workflows, HTML/Excel output, GUI/cloud, and telemetry remain post-v1.
- Actual PyPI publication, repository protection settings, and public name/trademark registration are release-owner operations; code provides a verified workflow and checklist without publishing during phase execution.

</deferred>

---
*Phase: 05-real-data-validation-and-release-hardening*
*Context gathered: 2026-07-14 via autonomous delegation*
