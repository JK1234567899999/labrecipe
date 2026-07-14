# Project Research Summary

**Project:** LabRecipe
**Domain:** Recipe-driven, reproducible analysis of local experimental time-series and parameter-sweep data
**Researched:** 2026-07-14
**Confidence:** HIGH for the v1 product boundary, core stack, and execution model; MEDIUM for exact specialist methods, resource thresholds, and post-v1 extensions

## Executive Summary

LabRecipe should be a small scientific Python package that turns one immutable local experimental table plus one strict YAML recipe into an auditable evidence bundle. Its value is not a large algorithm catalog: it is the fixed, reviewable chain from raw-byte identity through inspection, explicit preprocessing, analysis, figures, diagnostics, and provenance. Experts would build this as a modular monolith with a library-first, fixed-stage engine—not a notebook runtime, workflow scheduler, mutable dataframe script, or general experiment-management system.

Adopt Python **3.12+**, superseding the initial Python 3.10+ assumption in `PROJECT.md` when requirements are updated. Publish a deliberately small core around NumPy, pandas, SciPy, Matplotlib, Pydantic, PyYAML, Pint, and Click; keep Excel, specialist baselines, advanced statistics, Parquet, HTML, and change-point libraries behind named extras or later validation gates. Build the CSV/TSV vertical slice first, but support explicitly configured `.xlsx` input before v1 release through an optional `excel` extra. Excel output is deferred and must never be authoritative.

The main risks are silent parser reinterpretation, incorrect unit/sampling assumptions, preprocessing artifacts, mutable stage leakage, incomplete provenance, and misleading statistical claims. Prevent them architecturally: hash before parsing; forbid unknown recipe fields and hidden repairs; use named immutable logical stages; require method-aware unit, sampling, group, and missing-data contracts; centralize all writes in an atomic artifact store; and test scientific equivalence per artifact rather than promising universal byte identity.

## Key Findings

### Decision Resolutions

| Question | Decision for requirements and roadmap | Rationale |
|----------|---------------------------------------|-----------|
| Python floor | Require Python `>=3.12`; test 3.12–3.14 | The current scientific/docs stack supports 3.12 cleanly. A 3.10/3.11 lane would force older dependencies and a larger matrix before demand is proven. |
| Core dependencies | Core: NumPy, pandas, SciPy, Matplotlib, Pydantic, PyYAML, Pint, Click | These implement the product's universal data, schema, units, analysis, plotting, and CLI contracts. Maintainer tools and feature-specific readers/algorithms stay out of runtime core. |
| v1 algorithm breadth | Ship one or a few representative, guarded methods per required need; do not pursue exhaustive breadth | Every public method needs typed parameters, precondition checks, diagnostics, lineage, citations, and numerical fixtures. Trust coverage matters more than method count. |
| Unit conversion | Explicit declared conversion is v1; inferred or automatic conversion is not | This reconciles the need for unit-aware analysis with the prohibition on hidden scientific correction. |
| Excel | Named, bounded `.xlsx` input is v1 through `labrecipe[excel]`, after the CSV/TSV engine works; legacy `.xls`, implicit multi-sheet merging, formula recalculation, and Excel output are deferred | Excel is common enough to validate the product, but workbook semantics and security should not shape the core engine. |
| Change points | Provide one conservative NumPy/SciPy change-score candidate in core; keep `ruptures` optional and interpreter-gated | This meets exploratory v1 scope without making a Python `<3.14` dependency part of the core contract. Results are always labeled candidates. |
| Baselines and statistics | Core supports transparent reference/window baseline and SciPy-based summaries; spectroscopy baselines and advanced models use `baseline`/`stats` extras | Specialist dependencies and assumptions should be activated only by recipes that need them. |
| Plugins | Stabilize a typed internal registry in v1; do not promise a public entry-point SDK until at least two real out-of-tree requests fit one contract | Early public plugins would freeze unstable unit, lineage, diagnostic, and security boundaries. Provisional in-process injection may support tests and advanced users. |
| Reproduction verification | Build semantic-equivalence rules and tests in v1; defer a polished `labrecipe verify` command to v1.x | Bundle correctness must be tested at launch, while real bundles are needed to finalize the user-facing diff contract. |

### Recommended Stack

Build a pure-Python `src/`-layout package with PEP 621 metadata, Hatchling builds, and a committed `uv.lock` for contributors and CI. Publish compatible lower bounds rather than exact runtime pins or speculative upper caps; lock maintainer environments and record the versions actually used in every run.

**Core technologies:**

- Python 3.12+ — supported greenfield baseline; develop on 3.13 and test 3.12–3.14.
- pandas and NumPy — canonical tabular model and numerical kernel boundary.
- SciPy — curated signal and statistical implementations with explicit parameters.
- Matplotlib — deterministic, static, publication-oriented figures under a package style.
- Pydantic + PyYAML — strict versioned recipe models over safe YAML parsing; YAML is not the execution model.
- Pint — dimensional validation and explicit conversions while dataframe columns remain numeric.
- Click — thin CLI calling the same engine as the Python API.
- Standard library — hashing, stable JSON, environment capture, paths, temporary staging, and atomic publication.

**Optional, not core:**

- `excel`: openpyxl + defusedxml for bounded, named-sheet `.xlsx` input.
- `baseline`: pybaselines for curated specialist baseline methods.
- `changepoint`: ruptures only on supported Python versions; core functionality cannot depend on it.
- `stats`, `parquet`, `html-report`, and `uncertainty`: add only when a recipe or validated use case needs them.
- No indiscriminate `all` extra; no Jupyter, xarray, Dask, GUI, or generic provenance framework in core.

### Expected Features

**Must have (v1 table stakes):**

- Immutable CSV/TSV and explicit `.xlsx` ingestion with pre-parse SHA-256 and recorded parser/workbook facts.
- Strict, versioned YAML recipe with unknown-key rejection, submitted and resolved forms, and exported JSON Schema.
- Explicit axis, signal, group, replicate, and metadata roles plus unit declarations and dimensional checks.
- Preflight inspection of shape, dtypes/coercions, missing/non-finite values, duplicates, order, sampling intervals, gaps, and groups.
- Ordered, non-destructive transforms with named stages, effective parameters, row/column deltas, and structured diagnostics.
- Narrow preprocessing set: explicit missing policy, select/crop/sort/deduplicate, rolling and Savitzky–Golay smoothing, detrend/filter, reference/range normalization, and a small baseline path.
- Group-aware time/sweep summaries, distributions, selected correlations, raw/processed overlays, and publication-configurable figures.
- One robust outlier candidate and one conservative change-point candidate with method/score/sensitivity context.
- Atomic bundle containing canonical CSV/JSON, figures, quality report, submitted/resolved recipes, lineage, environment facts, warnings, and artifact hashes.
- One execution engine exposed through API and CLI with `inspect`, `validate`, `plan`/`explain`, and `run` parity.
- Tested clean and dirty examples, tutorials, method caveats, CI, packaging, citation metadata, and contributor documents.

**Should have (v1 differentiators):**

- Transform-level lineage from raw hash and named stage to every metric and figure.
- Units-aware method guards, derived units, plot labels, and conversion provenance.
- Method-aware sampling, edge, missing-data, grouping, and denominator diagnostics.
- Quality evidence attached beside results, not only in console logs.
- Explainable resolved execution plan before numerical work or artifact writes.
- Messy-export example corpus with stable diagnostic-code and invariant tests.

**Defer until validation (v1.x or later):**

- User-facing semantic `verify`/artifact-diff command.
- Public transform/analyzer plugin SDK and domain plugin collections.
- HTML and Excel summary exports; Excel remains a convenience copy, never authority.
- Legacy/multi-sheet Excel modes, Parquet-by-default workflows, RO-Crate/PROV export, multi-file cohort analysis, and additional specialist algorithms.
- GUI/cloud, distributed or streaming execution, experiment catalogs, acquisition control, and general workflow scheduling.

### Architecture Approach

Use a modular monolith with a fixed acyclic plan: `parse -> resolve -> fingerprint -> load -> inspect/check -> transform* -> analyze* -> render -> finalize provenance -> atomic publish`. Transform order remains explicit and sequential. Analyses fan out from a named final stage but cannot mutate data or depend silently on one another. Configuration, scientific computation, and side effects remain separate; only the artifact store writes files, and provenance observes typed plans/outcomes rather than being handwritten by operations.

**Major components:**

1. Recipe loader, typed models, registry, and plan compiler — validate all static references and operation parameters before data access.
2. Source adapters, inspector, and dataset validator — hash raw bytes, parse explicitly, and diagnose without repairing.
3. Snapshot-based transform runner — apply typed operations in recipe order with group isolation, unit/sampling guards, and append-only lineage.
4. Analysis runner and renderer — produce serializable results and figures from explicitly named stages without hidden scientific computation.
5. Diagnostic collector and provenance builder — carry stable codes, effective parameters, environment, RNG, and derivations across every stage.
6. Artifact store — allocate contained paths, stage stable bytes, hash and validate the full inventory, then atomically publish.
7. Public API and CLI — thin, parity-tested interfaces over the same application facade.

### Critical Pitfalls

1. **Parser defaults redefine the experiment** — hash first, record every parse choice, inspect raw-token coercions, and test dirty fixtures.
2. **Units, sampling, or groups violate method assumptions** — validate per group before each method; require explicit resampling, sorting, conversion, and missing policies.
3. **Preprocessing manufactures features** — validate windows/edges, preserve raw and baseline/residual evidence, show overlays, and include sensitivity checks for high-impact parameters.
4. **Mutable stages or hidden defaults break lineage** — freeze resolved recipes, use distinct engine-owned snapshots, require named source stages, and mutation-test every operation.
5. **Provenance is incomplete or partial output looks successful** — design lineage IDs early, centralize writes, fault-test staging, and publish only a complete hashed bundle.
6. **Plots, p-values, and change points overstate evidence** — expose effective `n`, experimental unit, assumptions, exclusions, effect/CI where applicable, gaps, and cautious candidate terminology.
7. **Local recipes, paths, Excel files, or plugins are assumed safe** — safe-load and bound inputs, reject executable recipe content/path traversal, make extensions opt-in, and state that plugins execute code.

## Implications for Roadmap

### Phase 1: Package, Recipe, and Input Contract

**Rationale:** Every later scientific result depends on stable configuration and faithful ingestion.
**Delivers:** Python 3.12 package skeleton; diagnostics/value models; canonical JSON/hashing; safe strict recipe/schema; internal operation descriptors and fixed-plan compiler; immutable CSV/TSV fingerprinting; roles, units, inspection, and data validation.
**Avoids:** Parser reinterpretation, mutable/default-drift recipes, unsafe YAML, and global schema ambiguity.

### Phase 2: Scientific Transform Engine and Lineage

**Rationale:** Named stages, group isolation, and method contracts are expensive to retrofit after analyses exist.
**Delivers:** Engine-owned snapshots; explicit unit conversion; missing/sort/deduplicate/select/crop primitives; narrow smoothing/filter/normalization/baseline vertical slices; sampling and group preconditions; structured outcomes; lineage identifiers; staging-store and manifest skeleton.
**Avoids:** Raw/derived leakage, cross-replicate operations, invisible denominator changes, and feature-manufacturing preprocessing.

### Phase 3: Analysis and Evidence-Bearing Visualization

**Rationale:** Metrics and plots can be trusted only after source-stage and transform contracts are stable.
**Delivers:** Time/sweep/group summaries, distributions and selected correlations; robust outlier and conservative core change-point candidates; effective sample counts and assumptions; declarative raw/processed plots with unit, gap, imputation, edge, and diagnostic context.
**Avoids:** Pseudoreplication, overclaimed transitions, misleading plots, broad unvalidated algorithm scope, and fragile method defaults.

### Phase 4: Deterministic Evidence Bundle and User Surfaces

**Rationale:** The product promise is the complete bundle; interfaces should wrap a proven engine rather than create alternate behavior.
**Delivers:** Stable CSV/JSON/figure/report serialization; complete provenance and artifact hashes; atomic publication and failure cleanup; API/CLI parity; documented exit states; semantic-equivalence test rules; named-sheet `.xlsx` adapter through the optional `excel` extra.
**Avoids:** Partial-success directories, command-only provenance, output-path escape, API/CLI drift, and incorrect universal byte-equality claims.

### Phase 5: Real-Data Validation and Release Hardening

**Rationale:** Scientific thresholds and cross-platform behavior require representative exports and packaged-wheel testing.
**Delivers:** Dirty CSV/TSV/XLSX corpus; Windows/macOS/Linux and Python matrix; resource/security limits; performance budgets; built-wheel tests; documentation/tutorial execution; contributor/release/security workflow; v1 acceptance on representative lab datasets.
**Avoids:** Demo-only correctness, Excel platform surprises, unbounded memory/rendering, broken examples, and an unmaintainable release process.

### Phase Ordering Rationale

- Follow the fixed execution stages: recipe and identity before parsing; inspection before repair; transforms before analyses; renderers before publication; interfaces after engine behavior is fixed.
- Introduce the artifact-store/manifest skeleton during the first transform slice so lineage is not retrofitted, but complete publication only after analysis/render outputs exist.
- Add Excel after the CSV/TSV end-to-end path so workbook complexity remains an adapter concern, while still making `.xlsx` input a v1 acceptance requirement.
- Stabilize built-in operation contracts and golden fixtures before any public plugin API; post-v1 extensions must reuse the same unit, diagnostic, determinism, and provenance contracts.
- Treat semantic comparison as internal v1 verification; productize `verify`, HTML/Excel outputs, and plugins only from observed bundles and requests.

### Research Flags

Phases likely needing targeted validation during planning:

- **Phase 1:** parser policies, Excel formula/merged-cell policy, unit registry rules, and diagnostic severities need real instrument exports.
- **Phase 2:** exact irregular-sampling limits, baseline choices, edge masks, interpolation gap limits, and memory behavior need representative signals.
- **Phase 3:** experimental-unit/replicate semantics, candidate algorithms, sensitivity output, and numeric tolerances need domain fixtures and researcher review.
- **Phase 5:** file/resource ceilings, display decimation, cross-platform tolerances, and supported dataset-size guidance require benchmarks.

Phases with standard patterns that do not need broad new research:

- **Phase 1 package scaffolding:** `src/` layout, PEP 621/Hatchling, uv, strict Pydantic models, and safe YAML have established patterns.
- **Phase 4 artifact mechanics:** staging, hashing, contained paths, stable serialization, and thin CLI/API adapters are well understood; focus on implementation and fault tests.

## Confidence Assessment

| Area | Confidence | Notes |
|------|------------|-------|
| Stack | HIGH | Core versions, packaging, CI, and security choices were checked against primary sources; optional change-point and legacy Excel paths are MEDIUM. |
| Features | HIGH | Trust boundary and v1 table stakes follow directly from project value and mature adjacent tools; exact specialist methods are MEDIUM. |
| Architecture | HIGH | Fixed-stage modular monolith, typed operations, snapshots, and atomic output fit the single-dataset scope; public plugin API is MEDIUM. |
| Pitfalls | HIGH | Parsing, units, sampling, preprocessing, provenance, and numerical risks are well documented; exact thresholds and performance ceilings are MEDIUM. |

**Overall confidence:** HIGH for requirements and v1 phase ordering; MEDIUM for choices that require user data or ecosystem demand.

### Gaps to Address

- Representative user exports: obtain dirty CSV/TSV and `.xlsx` files from target instruments, including grouped sweeps, irregular time series, formulas, headers, and unit variants.
- Scientific policies: validate grouping/replicate meaning, sampling tolerance, gap/interpolation limits, baseline methods, change-point score, and quality severity defaults with domain users.
- Scale: benchmark row/column/stage counts, peak memory, plot density, and workbook decompression before setting public limits.
- Reproducibility tolerances: define exact structural fields and metric-specific physical-unit tolerances from golden datasets; never use one global `allclose`.
- Python compatibility: keep `>=3.12` unless measured adoption shows enough 3.10/3.11 users to fund a separate legacy lane.
- Extension demand: do not freeze a plugin SDK until at least two external method requests demonstrate stable boundaries and ownership.
- Naming/release: recheck the `LabRecipe` package/repository/trademark name immediately before public release.

## Sources

### Primary (HIGH confidence)

- [Stack research](./STACK.md) — runtime, packaging, dependency policy, CI, release, and security recommendations.
- [Feature research](./FEATURES.md) — table stakes, differentiators, anti-features, dependencies, and v1/v1.x scope.
- [Architecture research](./ARCHITECTURE.md) — fixed-stage engine, component contracts, data flow, artifact layout, and build order.
- [Pitfalls research](./PITFALLS.md) — scientific failure modes, mitigations, phase mapping, and validation gaps.
- [Project definition](../PROJECT.md) — core value, active requirements, constraints, and explicit non-goals.

### Secondary (MEDIUM confidence)

- Optional change-point/legacy Excel compatibility, exact resource limits, numeric tolerances, and plugin demand synthesized in the research files — validate against releases, benchmarks, and actual adopters during the flagged phases.

---
*Research completed: 2026-07-14*
*Ready for roadmap: yes*
