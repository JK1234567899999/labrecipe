# Phase 2: Scientific Transform Engine and Lineage - Context

**Gathered:** 2026-07-14
**Status:** Ready for planning
**Mode:** Auto-generated (user delegated implementation and verification decisions)

<domain>
## Phase Boundary

Turn the inspected `LoadedDataset` from Phase 1 into auditable derived stages through explicit, ordered, group-safe preprocessing. This phase owns immutable stage snapshots, row/mask evidence, deterministic lineage identifiers, missing/non-finite handling, structural transforms, unit conversion, smoothing, detrending, filtering, normalization, and a small transparent baseline set. It does not own scientific metrics, figures, final bundle publication, Excel input, CLI parity, or release automation.

</domain>

<decisions>
## Implementation Decisions

### Stage and Lineage Contract
- Reserve `raw` as the initial stage. Every recipe transform names one existing `input_stage` and a unique `output_stage`; a transform may not mutate, replace, or alias a prior stage.
- Store pandas data behind a `FrameSnapshot` copy boundary: construction takes an owned deep copy, access returns a copy, and built-in operations receive independent group copies. Correctness and auditability take priority over copy optimization in v1.
- Carry stable source-row identifiers separately from the dataframe index. Masks and exclusions are recorded as source-row identifiers so evidence remains meaningful after sorting or dropping.
- Derive each `lineage_id` from the parent lineage identifier plus canonical step ID, operation/provider/version, fully resolved parameters, input/output stages, and declared input/output columns. A lineage identifier is not presented as a dataframe content hash.
- Every transform record includes provider/version, effective parameters, stage and lineage references, input/output columns and units, row/column counts and deltas, group/replicate cardinality, point masks/counts, method evidence, and structured diagnostics.

### Group and Replicate Isolation
- Partition centrally by the ordered tuple of declared group and replicate columns, retaining first-seen group order and missing keys. Operations cannot choose a different grouping policy.
- Row-preserving operations are reassembled at original positions. Row-reordering or row-removing operations return partitions in stable first-seen group order and record the ordering/count change explicitly.
- Preconditions such as monotonicity, unique axis, sampling interval, minimum length, and finite values are checked per group/replicate, never only globally.

### Explicit Structural and Missing-Value Operations
- Support `missing.handle` with `error`, `flag`, `drop`, or bounded linear `interpolate`. Interpolation requires an axis, operates only inside groups, never extrapolates, and enforces explicit sample-count and/or physical-axis maximum-gap limits.
- Distinguish parser missing values, IEEE NaN, positive/negative infinity, flagged, imputed, excluded, and edge-affected points in evidence.
- Support explicit crop/select, stable sort, duplicate error/flag/drop-first/drop-last, column rename, and compatible Pint unit conversion. No automatic sort, deduplication, interpolation, drop, rename, or conversion is allowed.

### Signal Preprocessing
- Add SciPy as a core dependency and expose a deliberately small set: rolling mean/median, Savitzky-Golay smoothing, constant/linear detrending, and Butterworth second-order-section filtering.
- Require window length, polynomial order, sampling interval/frequency, cutoff, filter order, causal/zero-phase behavior, padding, edge mode, and NaN policy as applicable. Library defaults that can alter scientific meaning must be copied into the resolved parameters.
- Validate regular sampling, increasing unique axis, Nyquist cutoff, group length, window/polyorder, padding length, and finite-value preconditions before calling SciPy. Invalid input yields stable diagnostics, not a partially transformed stage.
- Record window duration, effective filter coefficients/shape, edge-affected masks, and raw-versus-processed summary evidence for downstream figures.

### Normalization and Baseline Evidence
- Support explicit scalar/column reference normalization and group-local min-max range normalization. Record denominators and block zero, non-finite, or dimensionally invalid denominators.
- Provide two core transparent baseline methods: polynomial least-squares baseline and rolling-quantile baseline. Both emit a named estimated-baseline column and corrected-signal column, residual/error summaries, fit-point counts, effective parameters, and edge evidence where applicable.
- Do not auto-select methods, parameters, fit regions, polynomial degree, quantile, or window. Specialist `pybaselines` adapters remain optional and are not required to satisfy Phase 2.

### the agent's Discretion
- Exact frozen model implementation, internal immutable mapping type, diagnostic code suffixes, and helper organization may be chosen for clarity as long as the decisions and testable contracts above are preserved.

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Project and Requirements
- `.planning/PROJECT.md` — core value, constraints, and v1 boundaries.
- `.planning/REQUIREMENTS.md` — TRN-01 through TRN-08 acceptance scope.
- `.planning/ROADMAP.md` — Phase 2 goal, dependencies, and success criteria.
- `AGENTS.md` — scientific computing invariants and verification expectations.

### Architecture and Scientific Risk
- `.planning/research/ARCHITECTURE.md` — functional core, `FrameSnapshot`, transform runner, registry, and deterministic lineage model.
- `.planning/research/FEATURES.md` — required preprocessing set, method-aware evidence, and non-destructive transform expectations.
- `.planning/research/PITFALLS.md` — irregular/grouped sampling, missing-value, mutation, baseline, edge, and provenance failure modes.
- `.planning/research/STACK.md` — SciPy, pandas/NumPy, Pint, and optional baseline dependency policy.

### Phase 1 Contracts
- `.planning/phases/01-package-recipe-and-input-contract/01-CONTEXT.md` — strict recipe, input, unit, and diagnostic decisions.
- `.planning/phases/01-package-recipe-and-input-contract/01-01-PLAN.md` — recipe, registry, plan, hashing, and diagnostics interfaces Phase 2 extends.
- `.planning/phases/01-package-recipe-and-input-contract/01-02-PLAN.md` — `LoadedDataset`, column metadata, grouping, units, and inspection interfaces Phase 2 consumes.
- `.planning/phases/01-package-recipe-and-input-contract/01-03-PLAN.md` — public facade and integration boundary.

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- Phase 1 is expected to provide strict resolved operation specs, explicit registry descriptors, `LoadedDataset`, source row locations, column metadata, a package-owned Pint registry, stable diagnostics, canonical JSON hashing, and a public inspect facade.

### Established Patterns
- Registry and recipe validation occur before source access.
- Data inspection is descriptive and non-mutating.
- Scientific choices are represented by explicit recipe operations and stable structured diagnostics.

### Integration Points
- Extend Phase 1 registry descriptors with typed transform parameters, provider/version, preconditions, and callable contracts.
- Convert a validated `LoadedDataset` into the reserved `raw` `FrameSnapshot`, execute the compiled ordered transform list, and return an in-memory `TransformRunResult` for Phase 3 consumers.
- Phase 4 will reuse these records and stages when constructing the complete manifest and atomic evidence bundle.

</code_context>

<specifics>
## Specific Ideas

The decisive vertical proof is a grouped dirty time-series recipe that flags and bounded-interpolates short gaps, converts units, smooths and filters each replicate independently, normalizes and subtracts a baseline, then exposes every named stage, source-row mask, parameter, diagnostic, and lineage link while proving `raw` and all earlier stages are unchanged.

</specifics>

<deferred>
## Deferred Ideas

- Scientific summary/correlation/outlier/change-point analysis and plots: Phase 3.
- Final serialized stage artifacts, manifest, API/CLI `run`, and atomic output publication: Phase 4.
- Optional third-party transform plugins, automatic parameter tuning, general DAGs, and resampling catalogs: v2 or later demand-driven work.

</deferred>

---
*Phase: 02-scientific-transform-engine-and-lineage*
*Context gathered: 2026-07-14 via autonomous delegation*
