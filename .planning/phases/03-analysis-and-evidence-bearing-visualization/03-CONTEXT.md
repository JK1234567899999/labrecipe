# Phase 3: Analysis and Evidence-Bearing Visualization - Context

**Gathered:** 2026-07-14
**Status:** Ready for planning
**Mode:** Auto-generated (user delegated all implementation decisions)

<domain>
## Phase Boundary

Consume Phase 2 named immutable stages and their masks/lineage to compute transparent summaries, selected exploratory relationships, conservative anomaly/change-point candidates, and evidence-bearing Matplotlib figures. This phase returns typed in-memory scientific and rendered results. It does not publish the final evidence bundle, implement CLI parity, add Excel input, or make physical conclusions for the researcher.

</domain>

<decisions>
## Implementation Decisions

### Analysis Contract
- Every analysis names a source stage; no analysis may silently consume the latest mutable dataframe.
- Every metric record includes source stage and lineage, columns, units, missing/exclusion policy, effective sample count, grouping/replicate context, experimental-unit aggregation, assumptions, and relevant diagnostic codes.
- Summary units are derived explicitly: count is dimensionless; location/value summaries retain axis/signal units; area uses signal × axis; gradient uses signal / axis. Incompatible or invalid axis operations fail with diagnostics.
- Group and replicate roles determine experimental units. Replicate-aware aggregation first summarizes within each replicate and then aggregates replicate summaries; row count is never reported as replicate count.

### Exploratory Methods
- Distribution, scatter, Pearson, and Spearman analyses operate only on explicitly selected variables. Pairwise exclusions and multiplicity context are recorded; the engine never runs an undeclared all-pairs search.
- Robust outliers use a median/MAD score with an explicit threshold. Zero-MAD, too-short, and non-finite cases produce stable diagnostics rather than plausible-looking scores.
- The core change-point method is a conservative single-split robust median-shift score per group. It records the full score curve, minimum segment size, threshold, and threshold-sensitivity flags and labels output only as a `candidate`, never a transition or physical conclusion.

### Visualization Contract
- Figures are declarative and in-memory in this phase: source stage(s), x/y columns, grouping, size, DPI, PNG plus optional SVG/PDF, labels, limits, and style are fully resolved before rendering.
- Raw/processed comparison uses shared axes and explicitly represents missing, imputed, excluded, edge-affected, and acquisition-gap context from Phase 1/2 diagnostics and `PointMask` records.
- Every rendered result carries canonical plot specification, source stages/lineages/columns, units, sample/exclusion/mask counts, relevant diagnostic codes, and a stable plot-data reference. Phase 4 alone writes final files.
- Tests compare plot data/specification and selected Matplotlib structure. Cross-platform image-byte equality is not a scientific acceptance criterion.

### the agent's Discretion
- Exact diagnostic code suffixes, table column ordering beyond the required stable fields, package style details, and internal helper decomposition may be chosen for clarity.

</decisions>

<canonical_refs>
## Canonical References

- `.planning/PROJECT.md` — core value, scientific transparency, and reproducibility constraints.
- `.planning/REQUIREMENTS.md` — ANL-01..04 and VIZ-01..03 acceptance scope.
- `.planning/ROADMAP.md` — phase goal, dependency, and success criteria.
- `.planning/research/ARCHITECTURE.md` — analysis/result/renderer boundaries and fixed-stage execution model.
- `.planning/research/FEATURES.md` — summary, EDA, candidate, and evidence-bearing plot expectations.
- `.planning/research/PITFALLS.md` — pseudoreplication, missing denominator, candidate overclaim, and render-equivalence risks.
- `AGENTS.md` — scientific computing invariants and verification expectations.

</canonical_refs>

<code_context>
## Existing Code Insights

### Phase 2 Contracts to Consume
- `src/labrecipe/transforms/models.py` defines `FrameSnapshot`, `PointMask`, `MethodEvidence`, `TransformRecord`, `TransformOutcome`, `StageStore`, and `TransformRunResult`.
- Masks use stable source-row IDs and the names `missing`, `nonfinite`, `flagged`, `imputed`, `excluded`, and `edge_affected`.
- `src/labrecipe/transforms/lineage.py` supplies deterministic lineage identifiers; `grouping.py` centralizes group/replicate isolation; `runner.py` executes ordered stages.
- The public in-memory `transform_source` facade returns `TransformRunResult`. Phase 3 must select a named snapshot and preserve transform evidence rather than reading a mutable latest frame.

### Integration Points
- Phase 3 adds registered analysis and figure operations, typed result models, an analysis runner, an in-memory renderer, and a public scientific facade.
- Phase 4 will serialize these typed tables, plot specifications, rendered bytes, diagnostics, and source references through the artifact store.

</code_context>

<specifics>
## Specific Ideas

Use small deterministic fixtures with known group/replicate summaries, a selected correlation, one injected robust outlier, and one synthetic step. Produce a raw-versus-processed overlay whose semantic metadata proves exactly which masks, diagnostics, units, and lineage were shown.

</specifics>

<deferred>
## Deferred Ideas

- Inferential model catalogs, automatic method/parameter selection, causal interpretation, and public analysis plugins remain outside v1.
- Final artifact paths/hashes, atomic publication, manifest assembly, CLI parity, and `.xlsx` input belong to Phase 4.
- Cross-platform release/render calibration belongs to Phase 5.

</deferred>

---
*Phase: 03-analysis-and-evidence-bearing-visualization*
*Context gathered: 2026-07-14 via autonomous delegation*
