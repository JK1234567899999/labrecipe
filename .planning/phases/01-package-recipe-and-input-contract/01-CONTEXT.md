# Phase 1: Package, Recipe, and Input Contract - Context

**Gathered:** 2026-07-14
**Status:** Ready for planning
**Mode:** Auto-generated (user delegated all implementation decisions)

<domain>
## Phase Boundary

Make one local CSV/TSV source and its analysis recipe safe, explicit, inspectable, and stable enough to support all downstream scientific work. This phase owns package scaffolding, strict recipe/schema handling, immutable raw-byte fingerprinting, parser facts, roles and units, preflight inspection, and structured diagnostics. It does not implement scientific transforms, analyses, figures, final bundles, Excel input, or public release automation.

</domain>

<decisions>
## Implementation Decisions

### Runtime and Packaging
- Use Python 3.12+ with a `src/labrecipe` layout, PEP 621 metadata, Hatchling, and uv-managed development dependencies.
- Keep the public API small and library-first; CLI work beyond minimal importable entry-point scaffolding belongs to Phase 4.

### Recipe Contract
- Parse one YAML document with a safe loader, reject duplicate/unknown keys and executable tags, and validate frozen Pydantic models with `extra="forbid"`.
- Preserve submitted recipe bytes separately from canonical resolved JSON. Require `schema_version` and unique ordered step IDs.
- Validate static references and operation availability before source access. Do not execute arbitrary Python, shell, templates, environment interpolation, or plugin imports.

### Input and Inspection
- Support one explicitly configured CSV or TSV source in this phase. Hash source bytes before parsing and never modify the input path.
- Record encoding, delimiter, header, decimal/thousands, NA tokens, date policy, engine, source size, and hash as explicit parser facts.
- Column roles and units are declarations, not guesses. Inspection may suggest but execution never silently repairs or converts data.
- Diagnostics use stable codes, severities, stage, count, affected columns/groups, representative locations, and actionable hints.

### the agent's Discretion
- Exact internal module names, diagnostic code taxonomy, canonical JSON implementation, and test-fixture layout may be chosen for clarity as long as they preserve the contracts above.

</decisions>

<canonical_refs>
## Canonical References

- `.planning/PROJECT.md` — product value, constraints, and non-negotiable boundaries.
- `.planning/REQUIREMENTS.md` — ING-01, ING-03, ING-04, REC-01..04, QUAL-01..05 acceptance scope.
- `.planning/research/STACK.md` — current dependency and packaging decisions.
- `.planning/research/ARCHITECTURE.md` — fixed-stage architecture, recipe/data models, diagnostics, and build order.
- `.planning/research/PITFALLS.md` — parser, unit, YAML, and missing-data failure modes.
- `AGENTS.md` — scientific computing and verification invariants.

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- No implementation exists yet; the repository contains only planning and agent guidance.

### Established Patterns
- Planning requires strict transparency, no hidden data repair, immutable raw evidence, and exact/tolerance-aware verification.

### Integration Points
- Phase 2 will consume typed recipe, diagnostic, column metadata, loaded dataset, and inspection contracts from this phase.

</code_context>

<specifics>
## Specific Ideas

Build a thin but real vertical slice: load and inspect a dirty CSV/TSV through both the Python facade and internal pipeline, emit typed diagnostics and stable resolved recipe data in memory, and prove raw bytes remain unchanged.

</specifics>

<deferred>
## Deferred Ideas

- Scientific transforms and stage lineage: Phase 2.
- Analyses and figures: Phase 3.
- Final evidence bundle, full CLI parity, and `.xlsx`: Phase 4.
- Cross-platform release hardening and public documentation: Phase 5.

</deferred>

---
*Phase: 01-package-recipe-and-input-contract*
*Context gathered: 2026-07-14 via autonomous delegation*
