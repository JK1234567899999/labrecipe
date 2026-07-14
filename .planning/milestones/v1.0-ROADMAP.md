# Roadmap: LabRecipe

## Overview

LabRecipe v1 follows the fixed scientific execution path: establish a trustworthy recipe and input contract, apply explicit non-destructive transforms, derive evidence-bearing analyses and figures, publish the complete result through shared API/CLI surfaces, and finally validate and release the package across supported environments. Each phase preserves the audit trail needed by the next; v2 exchange, plugin, multi-file, and convenience-output features remain outside this roadmap.

## Phases

**Phase Numbering:**
- Integer phases (1, 2, 3): Planned milestone work
- Decimal phases (2.1, 2.2): Urgent insertions (marked with INSERTED)

Decimal phases appear between their surrounding integers in numeric order.

- [x] **Phase 1: Package, Recipe, and Input Contract** - Establish faithful CSV/TSV ingestion, strict recipes, units, inspection, and structured diagnostics (completed 2026-07-14)
- [x] **Phase 2: Scientific Transform Engine and Lineage** - Apply explicit preprocessing through immutable named stages with group-aware lineage (completed 2026-07-14)
- [x] **Phase 3: Analysis and Evidence-Bearing Visualization** - Produce scientifically contextualized metrics, candidates, and publication-ready figures (completed 2026-07-14)
- [x] **Phase 4: Deterministic Evidence Bundle and User Surfaces** - Publish complete traceable bundles through one engine shared by Python and CLI, including optional Excel input (completed 2026-07-14)
- [x] **Phase 5: Real-Data Validation and Release Hardening** - Prove supported-platform behavior and ship a documented, contributor-ready open-source release (completed 2026-07-14)

## Phase Details

### Phase 1: Package, Recipe, and Input Contract
**Goal**: Make one local CSV/TSV source and its analysis recipe safe, explicit, inspectable, and stable enough to support all downstream scientific work.
**Depends on**: Nothing (first phase)
**Requirements**: [ING-01, ING-03, ING-04, REC-01, REC-02, REC-03, REC-04, QUAL-01, QUAL-02, QUAL-03, QUAL-04, QUAL-05]
**UI hint**: no
**Success Criteria** (what must be TRUE):
  1. User can declare source settings, column roles and units, validation, transforms, analyses, figures, and outputs in a versioned YAML recipe and inspect its immutable fully resolved form.
  2. User can load an explicitly configured CSV or TSV while the system preserves the original bytes, records their SHA-256 and size before parsing, and reports the parser facts actually used.
  3. Unsafe, ambiguous, or invalid recipes and incompatible unit relationships fail before execution with a precise location and actionable hint.
  4. User can review whole-dataset and per-group quality findings as stable structured diagnostics and a readable report, with selected warning codes promotable to errors and no automatic data repair.
**Plans**: 4 plans

### Phase 2: Scientific Transform Engine and Lineage
**Goal**: Turn inspected data into auditable derived stages through explicit, group-safe scientific preprocessing without mutating raw or prior stages.
**Depends on**: Phase 1
**Requirements**: [TRN-01, TRN-02, TRN-03, TRN-04, TRN-05, TRN-06, TRN-07, TRN-08]
**UI hint**: no
**Success Criteria** (what must be TRUE):
  1. Each transform reads a named stage, creates a distinct named stage, preserves group and replicate boundaries, and leaves raw and prior stages unchanged.
  2. User can explicitly handle missing/non-finite values, selection, cropping, sorting, duplicates, renaming, and compatible unit conversion while reviewing affected masks, counts, columns, and row deltas.
  3. User can run guarded rolling or Savitzky-Golay smoothing, detrending, and supported filters with explicit sampling, window, edge, phase, padding, and NaN policies; invalid preconditions produce diagnostics.
  4. User can run reference/range normalization and curated baseline methods and inspect denominators, baseline/residual or convergence evidence, effective parameters, provider versions, diagnostics, and lineage.
**Plans**: 4 plans

### Phase 3: Analysis and Evidence-Bearing Visualization
**Goal**: Produce transparent scientific summaries, exploratory candidates, and figures whose assumptions and source evidence remain visible.
**Depends on**: Phase 2
**Requirements**: [ANL-01, ANL-02, ANL-03, ANL-04, VIZ-01, VIZ-02, VIZ-03]
**UI hint**: no
**Success Criteria** (what must be TRUE):
  1. User can compute dimensionally valid time-series, sweep, group, and replicate summaries whose records identify source stage, units, exclusion policy, effective sample count, and experimental-unit aggregation.
  2. User can request selected distributions, scatter relationships, and Pearson or Spearman correlations and review assumptions, sample counts, and multiplicity context.
  3. User can obtain robust outlier and conservative offline change-point scores that are explicitly labeled candidates and include parameters, scores, and sensitivity context rather than physical conclusions.
  4. User can generate configurable PNG and optional SVG/PDF figures that compare raw and processed data, identify missing/imputed/excluded/edge/gap context, show axis units, and retain a reproducible plot specification or source-data reference.
**Plans**: 3 plans (3 complete)

### Phase 4: Deterministic Evidence Bundle and User Surfaces
**Goal**: Expose the proven engine through equivalent Python and CLI workflows and atomically publish a complete, deterministic, traceable evidence bundle.
**Depends on**: Phase 3
**Requirements**: [ING-02, EVD-01, EVD-02, EVD-03, EVD-04, EVD-05, EVD-06, API-01, API-02, API-03]
**UI hint**: no
**Success Criteria** (what must be TRUE):
  1. User can run the same recipe through Python or CLI against CSV/TSV or an explicitly bounded named-sheet `.xlsx` source (with the `excel` extra) and receive equivalent resolved behavior from one execution engine.
  2. A successful run contains cleaned/derived data, metrics, figures, quality evidence, submitted/resolved recipes, diagnostics, and a manifest that traces every artifact to the raw hash and named stages/columns.
  3. Repeated runs use recorded operation-specific randomness and stable CSV/JSON ordering so structure, NaN masks, and units compare exactly and numerical artifacts compare under declared tolerances.
  4. Outputs become visible only after the complete staged inventory and hashes validate; a failed run leaves no successful directory and never overwrites an existing result.
  5. Python and CLI both provide `inspect`, `validate`, `plan`/`explain`, and `run`; dry-run actions write no scientific artifacts, while typed exceptions, structured diagnostics, and documented CLI exit statuses distinguish failure classes.
**Plans**: 4 plans (4 complete)

### Phase 5: Real-Data Validation and Release Hardening
**Goal**: Validate the complete workflow on representative clean and dirty datasets and ship an installable, documented, responsibly maintained v1 release.
**Depends on**: Phase 4
**Requirements**: [OSS-01, OSS-02, OSS-03, OSS-04]
**UI hint**: no
**Success Criteria** (what must be TRUE):
  1. User can install the built LabRecipe core wheel on Python 3.12-3.14, while core and the `excel` extra pass CI on macOS, Linux, and Windows.
  2. Clean/dirty time-series, grouped-sweep, and `.xlsx` examples execute in CI and preserve their expected scientific outputs and diagnostic invariants.
  3. A new user can complete the quickstart and find usable recipe-schema, CLI/API, method-assumption, troubleshooting, and reproducibility documentation.
  4. The public repository includes Apache-2.0 licensing, contribution and development guidance, a Code of Conduct, security and citation metadata, and a trustworthy PyPI release workflow.
**Plans**: 3 plans (3 complete)

## Progress

**Execution Order:**
Phases execute in numeric order: 1 → 2 → 3 → 4 → 5

| Phase | Plans Complete | Status | Completed |
|-------|----------------|--------|-----------|
| 1. Package, Recipe, and Input Contract | 4/4 | Complete    | 2026-07-14 |
| 2. Scientific Transform Engine and Lineage | 4/4 | Complete    | 2026-07-14 |
| 3. Analysis and Evidence-Bearing Visualization | 3/3 | Complete    | 2026-07-14 |
| 4. Deterministic Evidence Bundle and User Surfaces | 4/4 | Complete    | 2026-07-14 |
| 5. Real-Data Validation and Release Hardening | 3/3 | Complete    | 2026-07-14 |
