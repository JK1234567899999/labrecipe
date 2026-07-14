# Phase 4: Deterministic Evidence Bundle and User Surfaces - Context

**Gathered:** 2026-07-14
**Status:** Ready for planning
**Mode:** Auto-generated (user delegated implementation and verification decisions)

<domain>
## Phase Boundary

Expose the proven inspect-transform-analyze-render pipeline through equivalent Python and Click CLI surfaces and publish one complete evidence bundle atomically. This phase owns bounded named-sheet `.xlsx` input through an `excel` extra, deterministic serialization and operation-scoped RNG, artifact inventory and provenance manifest, staging/validation/hash/publication, failure cleanup, and public `inspect`, `validate`, `plan`/`explain`, and `run` behavior. It does not add new scientific methods, multi-file workflows, bundle re-execution/diff, RO-Crate/PROV export, or convenience Excel/HTML result formats.

</domain>

<decisions>
## Implementation Decisions

### Bounded Excel Input
- Add `excel = ["openpyxl>=3.1.5", "defusedxml>=0.7.1"]`; core installation continues to work without it. Missing providers fail during plan validation with `pip install labrecipe[excel]` before source access.
- Support `.xlsx` only, one explicitly named sheet, and one closed A1 range such as `A1:F1000`; reject numeric sheet indices, open-ended ranges, multiple sheets/ranges, `.xls`, `.xlsm`, and formula execution.
- Hash the exact workbook bytes before parsing and read only from that in-memory byte value. Preflight compressed size, ZIP member count, total uncompressed bytes, sheet count, selected rows, columns, and cells with fixed package limits recorded in parser facts.
- Use openpyxl explicitly in read-only mode with external links disabled. Inspect formula-form and data-only views when formula policy is `cached_value`; formulas, missing caches, merged cells intersecting the range, hidden selected sheets, hidden rows/columns, and range truncation produce stable diagnostics. Merged cells are never silently filled.
- Record engine/provider versions, named sheet, closed range, header position, data-only/formula policy, workbook limits, selected dimensions, and relevant warnings in resolved recipe, parser facts, and manifest.

### Deterministic Logical Artifacts
- Only the artifact store may write the final output tree. Scientific operations and renderers continue returning typed values/bytes in memory.
- JSON is UTF-8 with LF, sorted keys and compact separators, and rejects IEEE NaN/Infinity. CSV is UTF-8 with LF, fixed declared row/column order, `index=False`, `na_rep="NaN"`, deterministic quoting, and `float_format="%.17g"`.
- Exact equivalence covers schemas, keys/order, shapes, units, source-row IDs, group labels, diagnostic codes, and NaN masks. Every numeric table artifact records its own explicit `rtol`/`atol` policy; figure scientific equivalence is its canonical spec and plot-data reference, while rendered byte hashes remain environment-specific evidence.
- Derive a NumPy `PCG64` generator per stochastic operation from a domain-separated SHA-256 of run seed, operation kind, and stable operation ID. Record derivation algorithm, BitGenerator, derived entropy/seed, provider/algorithm version, resample count, and batch facts. Never use global `numpy.random` state.

### Bundle Inventory and Manifest
- A successful run contains exact submitted and resolved recipes; derived-stage CSV plus schema/NaN-mask metadata; normalized metric CSV/JSON and named analysis tables; all requested figure bytes; `reports/quality.md`; `reports/diagnostics.json`; and `manifest.json`.
- `manifest_version: 1` records deterministic run identity, input/recipe hashes, source/parser/workbook facts, LabRecipe/Python/platform and core provider versions, resolved plan, step parameters/lineage/masks/warnings/RNG, analysis and figure source references, equivalence policies, and every non-manifest artifact path/kind/media type/size/SHA-256.
- Every metric, table, and figure must trace through a named stage/lineage and columns to the raw input hash and resolved recipe hash. Missing links are publication errors.
- Avoid self-reference: manifest inventory covers every artifact except `manifest.json`; the returned `RunResult` may report the final manifest byte hash after publication.
- Execution timestamps are UTC observations and excluded from deterministic run identity. Never store usernames, home directories, environment variables, or absolute source paths by default.

### Atomic Publication
- Allocate a private same-parent staging directory; reject an existing target, target/source alias, unsafe artifact ID/path, symlink escape, and path traversal before writing.
- Serialize each artifact once, close it, hash its final bytes, validate the complete expected inventory and lineage, write/validate the manifest last, then atomically rename the staging directory to the previously nonexistent target.
- Any load, scientific, serialization, hash, manifest, or rename failure leaves no successful target and removes staging best-effort. Existing output is never overwritten. `RunResult` is returned only after successful publication.

### Shared Engine and User Surfaces
- Create one application engine with explicit modes. Python facade functions and Click commands are thin adapters over the same load/resolve/inspect/execute/publish contracts and defaults.
- Python exposes `load_recipe`, `validate_recipe`, `plan_recipe`/`explain_recipe`, `inspect_source`, and `run_recipe`. CLI exposes `validate`, `inspect`, `plan` plus identical `explain` alias, and `run --output`.
- `validate` and `plan` perform no source/scientific/output writes; `inspect` may read the declared source but writes no bundle; only `run` publishes artifacts. Commands never prompt or reinterpret recipe defaults.
- CLI exit codes are `0` success/non-promoted warnings, `2` usage/recipe/registry, `3` source/data/transform/analysis, and `4` render/serialization/artifact publication. Python callers receive typed exceptions with structured diagnostics.

### the agent's Discretion
- Internal module decomposition, stable diagnostic code suffixes, readable report wording, transient staging-directory suffix, and environment fact normalization may be chosen for clarity as long as the contracts above remain exact and tested.

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Project and Requirements
- `.planning/PROJECT.md` — product value, constraints, and scope.
- `.planning/REQUIREMENTS.md` — ING-02, EVD-01..06, and API-01..03 acceptance scope.
- `.planning/ROADMAP.md` — Phase 4 goal, dependency, and success criteria.
- `AGENTS.md` — scientific reproducibility and verification invariants.

### Architecture, Stack, and Risk
- `.planning/research/ARCHITECTURE.md` — one engine, artifact store, bundle layout, manifest, failure, determinism, API, CLI, and exit-code contracts.
- `.planning/research/FEATURES.md` — evidence-bundle, parity, optional-provider, and dry-run expectations.
- `.planning/research/PITFALLS.md` — Excel ambiguity, partial publication, path safety, stochastic, provenance, and equivalence failure modes.
- `.planning/research/STACK.md` — Click core dependency and openpyxl/defusedxml `excel` extra.

### Upstream Contracts
- `.planning/phases/01-package-recipe-and-input-contract/01-02-PLAN.md` — raw-byte hashing, source/parser facts, and `LoadedDataset` contract.
- `.planning/phases/01-package-recipe-and-input-contract/01-03-PLAN.md` — initial Python facade and no-write plan/inspect behavior.
- `.planning/phases/02-scientific-transform-engine-and-lineage/02-04-PLAN.md` — `TransformRunResult`, stages, masks, RNG-ready records, and transform facade.
- `.planning/phases/03-analysis-and-evidence-bearing-visualization/03-03-PLAN.md` — `ScientificRunResult`, typed analysis results, rendered bytes, canonical figure evidence, and `execute_science` path.

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- Phase 1 provides submitted/resolved recipe identities, strict source models, raw hashes, parser facts, diagnostics, and preflight planning.
- Phase 2 provides immutable stages, transform records, lineage identifiers, source-row masks, and group-safe execution.
- Phase 3 provides `ScientificRunResult`, JSON-safe metrics/tables, in-memory rendered assets, plot evidence/specifications, and one no-write scientific orchestration path.

### Integration Points
- Extend the source union and loader with a bounded Excel adapter while returning the same `LoadedDataset`/inspection contract.
- Wrap or evolve `execute_science` into one mode-aware engine rather than duplicating computation in API, CLI, or publication code.
- The artifact layer consumes typed Phase 1-3 results and is the only component permitted to allocate final paths or write bytes.

</code_context>

<specifics>
## Specific Ideas

The decisive proof is one recipe executed by Python and Click into two distinct output directories. Both runs must have the same deterministic identity, resolved plan, scientific artifact inventory and hashes, NaN/unit/lineage facts, while manifest observation timestamps may differ. Fault injection before every publication boundary must leave neither a final target nor staging debris.

</specifics>

<deferred>
## Deferred Ideas

- `labrecipe verify`, semantic rerun diff, and RO-Crate/PROV export: v2.
- Multi-file/cohort workflows, Parquet, self-contained HTML, and Excel result export: v2.
- Cross-platform CI matrix, public tutorials, governance, and release automation: Phase 5.

</deferred>

---
*Phase: 04-deterministic-evidence-bundle-and-user-surfaces*
*Context gathered: 2026-07-14 via autonomous delegation*
