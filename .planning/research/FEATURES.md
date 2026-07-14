# Feature Research

**Domain:** Recipe-driven, reproducible analysis of local experimental time-series and parameter-sweep tables
**Researched:** 2026-07-14
**Confidence:** HIGH for the v1 trust boundary and table stakes; MEDIUM for post-v1 plugin and interoperability demand because those depend on actual adopters

## Research Framing

LabRecipe should not compete with pandas, SciPy, pybaselines, ruptures, DataLad, Expipe, or Snakemake at their own scopes. Those projects already cover tabular I/O, numerical methods, specialist algorithms, experiment metadata, command-level provenance, and general workflow execution. The product gap is a small, inspectable layer that binds a local experimental table to a versioned analysis recipe and produces an auditable evidence bundle.

For this document, **deterministic** means: repeated execution with the same input bytes, resolved recipe, LabRecipe/dependency versions, platform class, and random seed yields numerically equivalent outputs within declared tolerances and stable logical artifact content. It does **not** mean that PNG/PDF bytes or floating-point results are guaranteed identical across arbitrary operating systems, BLAS builds, font stacks, or future dependency versions.

Complexity is relative to a small scientific Python package:

- **LOW:** isolated feature with standard-library or direct library support.
- **MEDIUM:** cross-cutting validation, reporting, or test work, but no new execution model.
- **HIGH:** affects the data model, scientific correctness, provenance, compatibility, and many tests.

## Feature Landscape

### Table Stakes (Users Expect These)

Features researchers will penalize immediately if absent. These are mostly trust requirements, not marketing features.

| Feature | Why Expected | Complexity | Dependencies and acceptance implications |
|---------|--------------|------------|------------------------------------------|
| Immutable local-file ingestion for CSV, TSV, and `.xlsx` | Instrument exports are source evidence. A tool that can overwrite or silently reinterpret them is unsafe. | MEDIUM | Use pandas readers; `openpyxl` can be an `excel` extra. Hash input bytes **before** parsing. Parser settings (`sep`, encoding, decimal/thousands separator, header row, NA tokens, date format, Excel sheet) must be resolved and recorded. The engine never writes to the input path and rejects output paths that alias it. v1 may explicitly exclude legacy `.xls`, formulas requiring recalculation, merged-cell inference, and implicit multi-sheet concatenation. |
| Versioned, strictly validated YAML recipe | A misspelled parameter or silently ignored key can change scientific meaning. Users need one portable declaration of the analysis. | MEDIUM | Safe YAML parsing plus one typed internal recipe model (Pydantic is a reasonable choice) and an exported JSON Schema. Require `schema_version`; reject unknown keys, wrong types, duplicate step IDs, unavailable methods, and invalid cross-field combinations. Preserve both the submitted recipe and a canonical **resolved recipe** with defaults made explicit. No arbitrary Python expressions. |
| Explicit column roles and data-shape contract | The engine cannot safely guess which column is time, sweep parameter, response, group, or replicate. | MEDIUM | Recipe roles should cover `axis` (time or sweep), `signal`, `group`, `replicate`, and ignored/metadata columns. Validate presence, unique column names, numeric compatibility, minimum observations, and group cardinality before transforms. Inference may produce suggestions only; execution requires an accepted mapping. |
| First-class unit declarations and dimensional validation | Axis labels and thresholds without units are scientifically ambiguous; mixing milliseconds and seconds can invalidate filters and rates. | HIGH | Use Pint for unit parsing, conversion, and dimensional compatibility. Keep canonical unit metadata alongside pandas columns rather than inventing a new dataframe type. Unitless data is allowed only when explicitly declared. Transform contracts declare required/derived dimensionality, and incompatible operations fail before execution. The resolved registry/definitions and unit conversions appear in provenance. |
| Comprehensive preflight inspection | Researchers need to see data defects before an algorithm conceals them. | MEDIUM | Report rows/columns, parsed dtypes, coercion failures, missingness by column/group, duplicate rows and duplicate axis values, monotonicity, sorting direction, finite-value counts, sampling-interval median/spread/gaps, constant columns, and sheet/parser facts. Produce human-readable Markdown/HTML and stable JSON. Diagnostics have codes, severity, count, affected columns/groups, and representative row locations. |
| Ordered, explicit, non-destructive transform pipeline | Missing-data handling, sorting, smoothing, normalization, and baseline correction are part of the scientific method; order matters. | HIGH | Every step has an ID, method/version, parameters, input columns/stage, output columns/stage, row-count delta, warnings, and elapsed time. Never mutate the raw frame exposed to the run. Sorting, dropping, interpolation, and clipping are transforms—not hidden cleanup. Derived columns must not silently replace measurements; replacement, if supported, requires an explicit flag and remains reconstructable from prior stages. |
| Curated preprocessing primitives with method-aware validation | Users expect common operations without rewriting ad hoc scripts, but too many methods make validation impossible. | HIGH | Launch with a small set: drop/flag/interpolate missing values; crop/select; explicit sort/deduplicate policy; rolling or Savitzky–Golay smoothing; detrend/filter; reference or range normalization; and a small number of baseline methods. Wrap established NumPy/SciPy/pybaselines implementations rather than casually reimplementing algorithms. Validate window length, polynomial order, sampling regularity, cutoff versus sampling frequency, edge policy, baseline convergence, zero denominators, and group boundaries. |
| Time-series and sweep-aware summaries | A generic `describe()` is insufficient for repeated traces and parameter sweeps. | MEDIUM | Per signal and group/replicate: count, range, mean/median, spread/MAD, quantiles, extrema with axis locations, area/gradient where dimensionally valid, and missing/flagged fractions. Support group-preserving metrics and replicate summaries with explicit aggregation. Statistical assumptions and NaN policy must be named in output tables. |
| Transparent EDA and quality plots | Researchers need to compare raw and processed signals and inspect distributions or relationships before trusting headline metrics. | MEDIUM | Matplotlib outputs with explicit axis labels and units, raw-versus-transformed overlays, missing/flagged markers, distribution plots, scatter/correlation views, and sweep/time summaries. Recipe controls format, DPI, dimensions, style, and selected layers. Close figures after saving; record backend, Matplotlib version, and relevant rendering settings. Include underlying plot data or enough identifiers to regenerate it. |
| Quality gate with actionable exit status | Batch users need to distinguish invalid input, a completed run with warnings, and a valid run. | MEDIUM | Stable diagnostic codes and documented severities; configurable escalation only for known checks. Suggested CLI contract: `0=success`, `1=execution/validation failure`, `2=completed with configured quality failure` (exact codes may change, behavior may not be ambiguous). A quality report must never hide failed checks merely because outputs were produced. |
| Deterministic artifact bundle and provenance manifest | The package's promise is regeneration of cleaned data, metrics, figures, diagnostics, and lineage—not only an in-memory dataframe. | HIGH | Write to a new run directory via temporary files and atomic finalization. Include normalized data, metric tables, figures, `quality.json` plus readable report, submitted and resolved recipes, and `manifest.json`. Manifest records input SHA-256, file size, parser facts, recipe/schema hash, LabRecipe/Python/dependency versions, platform, random algorithm/seed where used, transform records, warnings, status, and artifact hashes. Sort records/keys and use stable filenames/float/NA formatting. Keep volatile wall-clock timestamps out of the content-derived run identity. Never report success for a partial bundle. |
| CLI/API parity through one execution engine | Notebook users and automation users must obtain the same result rather than two subtly different implementations. | MEDIUM | A pure `run(recipe, *, output_dir, ...) -> RunResult` engine owns validation and execution. CLI only maps arguments, renders progress, and maps typed results/errors to exit codes. Parity tests run the same fixture through both surfaces and compare resolved recipe, diagnostics, metrics, manifest, and artifacts. Include `validate` and `inspect`; `--dry-run`/`explain` should do all work short of numerical execution and writes. |
| Offline-first installation, examples, tutorials, and contributor path | Researchers often work on restricted lab machines; examples and extension guidance are part of whether the tool is usable. | MEDIUM | Core analysis has no account, network, telemetry, or LLM requirement. Ship small synthetic and openly licensed example datasets covering clean time series, irregular sampling, grouped sweeps, and deliberately dirty exports. Each example has a recipe, expected diagnostics, and tested outputs. Provide install/quickstart, recipe reference, method caveats/citations, troubleshooting, API docs, CLI help, `CONTRIBUTING.md`, development/test commands, code of conduct, citation metadata, and Windows/macOS/Linux CI. |

### Differentiators (Competitive Advantage)

These features reinforce the core value. Several should be present in a thin form at launch; others become valuable only after real recipes exist.

| Feature | Value Proposition | Complexity | Dependencies and acceptance implications |
|---------|-------------------|------------|------------------------------------------|
| Transform-level lineage rather than only command-level history | A researcher can answer “which exact values fed this metric/figure, and what changed them?” | HIGH | Model input/derived artifacts as entities and transforms as activities, borrowing W3C PROV concepts without forcing RDF on users. Each metric and plot references its source stage/columns and transform chain. Validate that every published artifact has a path back to the input hash and resolved recipe. RO-Crate/PROV export can be added later from this internal graph. |
| Units-aware transforms, metrics, and plot labels | Prevents silent scale errors and makes rate, area, cutoff, and normalization semantics inspectable. | HIGH | Pint-backed contracts; explicit `convert_units` transform; canonical display units; derived units for gradients/integrals; no implicit dimension-changing “context” conversions. Golden tests cover compatible conversion, incompatible rejection, offset units, dimensionless normalization, and provenance of conversion factors. |
| Method-aware scientific guardrails and sensitivity evidence | LabRecipe can catch plausible-looking but invalid analysis that generic orchestration tools cannot. | HIGH | Each method owns preconditions and diagnostic hooks: irregular-sampling checks for filters, edge-effect warnings, window duration as well as sample count, effective retained fraction, baseline convergence/residual summaries, normalization denominator, and group leakage checks. Where useful, emit raw/processed overlays or parameter-sensitivity summaries; do not auto-tune silently. |
| Reproducibility verifier and semantic artifact diff | “It reran” becomes a testable claim instead of a hope. | HIGH | `labrecipe verify` re-hashes inputs and the resolved recipe, checks environment compatibility, reruns into a fresh directory, and compares JSON/tables numerically using artifact-specific tolerances while comparing logical metadata exactly. It explains whether differences arise from input, recipe, environment, warnings, numeric values, or rendering. Byte hashes are evidence, not the only equivalence criterion. |
| Explainable execution plan | Lowers the barrier to reviewing a recipe before spending time or publishing results. | MEDIUM | `validate/inspect/explain` resolves defaults, lists planned stages and derived columns, checks optional dependencies, displays unit flow and method assumptions, predicts output paths, and identifies blocking versus advisory diagnostics. It must not write scientific artifacts or mutate data. |
| Quality evidence embedded beside results | Makes caveats visible at the point of interpretation rather than buried in logs. | MEDIUM | Every metric/figure carries stage, sample count, exclusions, and relevant diagnostic codes. The readable report links raw/processed views, metric definitions, warnings, and artifacts. Machine-readable JSON remains authoritative so report styling cannot alter meaning. |
| Conservative anomaly and regime-change candidates | Useful for exploratory experiments while avoiding overclaiming. | HIGH | Start with robust outlier scores and one explicit offline change-point method, preferably via SciPy/ruptures. Require method, cost/model, penalty or number of breaks, minimum segment size, scaling, seed if applicable, and group boundary. Label outputs **candidates**, include scores/sensitivity, and never describe them as physical transitions without researcher interpretation. |
| Stable, bounded transform/analyzer plugin contract | Domain groups can extend methods without bloating the core or forking the runner. | HIGH | Defer public plugins until built-ins stabilize. Then use PyPA entry points with separate namespaces for transforms, analyzers, readers, and reporters. A plugin declares name/version, recipe schema fragment, unit/input contract, determinism/seed behavior, outputs, diagnostics, and citations. Core owns orchestration and manifest serialization. Compatibility tests and failure isolation are mandatory; plugins must be explicitly enabled and appear in provenance. |
| “Messy export” example corpus and golden recipes | More persuasive than toy sine waves; exposes parser and scientific edge cases early and makes contributions safer. | MEDIUM | Small redistributable fixtures with mixed NA tokens, comma decimals, duplicate axes, descending sweeps, irregular timestamps, units in headers, multiple Excel sheets, outliers, and short groups. Tests assert diagnostic **codes and invariants**, not fragile image bytes. Each documented recipe is executed in CI. |

### Anti-Features (Commonly Requested, Often Problematic)

| Feature | Why Requested | Why Problematic | Alternative |
|---------|---------------|-----------------|-------------|
| In-place cleanup, Excel write-back, or raw-file “fixing” | Feels convenient and reduces file count. | Destroys source evidence, makes rollback ambiguous, and can change workbook formulas/styles/metadata. It directly violates the package's trust boundary. | Treat inputs as immutable bytes; emit a derived table plus a change/diagnostic report to a new run directory. |
| Silent auto-sort, auto-deduplicate, auto-interpolate, or auto-drop | Makes a first run appear successful. | Conceals acquisition problems and changes sample count/order without scientific consent. Different “reasonable” policies produce different results. | Diagnose automatically; require explicit transform and policy. Offer recipe snippets as suggestions. |
| One-click “best preprocessing” or automatic parameter tuning | Users want to avoid method selection. | There is no domain-independent objective for the “correct” baseline, smoother, penalty, or interpolation. Hidden optimization encourages confirmation bias and irreproducible defaults. | Curated presets may fill explicit parameters, but the resolved values, objective, candidate range, and sensitivity evidence must be recorded and reviewable. |
| AI/LLM-required analysis or natural-language recipes as authority | Attractive demo and lower apparent learning curve. | Network/model drift, unverifiable prompt behavior, data-governance concerns, and fabricated interpretations damage reproducibility. | AI may optionally draft a schema-valid recipe or explain diagnostics; only validated recipes and deterministic local code execute scientific work. |
| Arbitrary Python, Jinja, shell, `eval`, or callbacks inside YAML | Maximizes flexibility. | Makes static validation, safe sharing, hashing, provenance, and cross-platform behavior unreliable; it also creates a code-execution boundary disguised as data. | Named, versioned operations with typed parameters; advanced work belongs in reviewed Python plugins or explicit pre/post scripts outside the core recipe. |
| Exhaustive algorithm catalog in core | More checkboxes can look more capable. | Expands dependency, documentation, citation, parameter-validation, and numerical-regression burden faster than a small maintainer team can validate it. | Ship a representative, transparent method per need; wrap mature specialist libraries; add algorithms only with fixtures, caveat docs, provenance schema, and maintainers. |
| New dataframe, unit system, plotting grammar, or statistics framework | Full control and a unified brand. | Reimplements mature ecosystems, raises contributor cost, and reduces interoperability. | Use pandas/NumPy arrays, Pint units, SciPy algorithms, and Matplotlib figures behind small LabRecipe contracts. |
| Desktop GUI, cloud workspace, accounts, telemetry, or notebook-only state | Easier discovery and collaborative appeal. | Adds state, privacy, deployment, support, and platform surface unrelated to validating the recipe model; notebook execution order is hidden state. | Excellent CLI/API, static readable reports, recipe templates, and optional Jupyter examples. Reconsider a thin UI only after the engine is stable and demand is observed. |
| Full workflow engine, HPC scheduler, experiment catalog, or data version-control system | Researchers eventually need multi-file pipelines and lab metadata. | Duplicates Snakemake/DataLad/Expipe, obscures the local single-dataset value proposition, and overwhelms v1. | Make LabRecipe composable as one deterministic command/API call inside those tools; later export provenance rather than owning storage or scheduling. |
| Public unrestricted plugin API at first release | Signals extensibility and attracts domain methods. | Freezes immature internals, permits plugins to bypass provenance/units, creates compatibility and supply-chain support obligations, and makes core results less predictable. | Stabilize an internal operation registry first; publish narrow entry-point contracts and conformance tests in v1.x. |
| Universal byte-identical output guarantee | Sounds stronger than “reproducible.” | Fonts, image metadata, compression, CPU/BLAS, parser engines, and dependency versions can legitimately change bytes or low-order floating-point results. An impossible promise erodes trust. | Define equivalence per artifact: exact logical JSON fields, stable table formatting where controlled, numeric tolerances, image/data regeneration, environment capture, and output hashes. |
| Treating anomaly/change-point output or p-values as physical conclusions | Produces exciting automated narratives. | Statistical candidates depend on model, penalty, preprocessing, sample size, and multiple testing; overclaiming invites false discoveries. | Use cautious labels, report assumptions/scores/sensitivity, preserve raw overlays, and require domain interpretation. |
| Cached result reuse based only on path, mtime, or recipe filename | Makes reruns fast. | Can silently return stale results after content, defaults, plugin, or environment changes. | No cache in v1; later use a content key covering input hash, canonical resolved recipe, engine/plugin versions, and declared environment, with manifest verification on retrieval. |
| Excel as the canonical output/provenance format | Familiar to lab users. | Cell formatting, formula recalculation, date coercion, sheet state, and manual edits make deterministic comparison and machine validation weak. | Accept explicitly configured `.xlsx` inputs; emit canonical CSV/JSON plus figures/reports. Optional `.xlsx` summary export may be a convenience artifact, never the authority. |

## Feature Dependencies

```text
[Immutable input hash + parser contract]
    └──requires──> [File ingestion]
                        └──enables──> [Preflight diagnostics]
                                           └──requires──> [Column roles + unit declarations]

[Versioned strict recipe]
    ├──configures──> [File ingestion]
    ├──configures──> [Column roles + units]
    └──configures──> [Ordered transform/analyzer plan]
                         └──produces──> [Named stages + lineage records]
                                                ├──feeds──> [Metrics + plots]
                                                └──feeds──> [Quality report]

[Input/recipe identity] + [Named stages + lineage] + [Environment capture]
    └──requires──> [Atomic deterministic artifact bundle]
                         └──enables──> [Reproducibility verifier / semantic diff]

[One pure execution engine]
    ├──exposed-by──> [Python API]
    └──exposed-by──> [CLI]

[Stable internal operation contracts] + [Golden example corpus]
    └──required-before──> [Public plugin API + conformance kit]

[Silent mutation / arbitrary recipe code]
    └──conflicts-with──> [Static validation + trusted provenance + deterministic execution]
```

### Dependency Notes

- **Immutable input identity precedes parsing:** the hash must describe the supplied evidence, not a dataframe already altered by dtype inference, NA mapping, or Excel engine behavior.
- **Recipe validation precedes data execution:** syntax/type checks come first, then semantic checks against the actual columns, units, sampling properties, and installed operations. The resolved recipe is the execution contract.
- **Units depend on roles and propagate through stages:** the engine needs to know which columns are axes/signals before validating filter frequencies, integrations, gradients, thresholds, and plot labels.
- **Diagnostics precede transforms:** automatic detection is safe; automatic repair is not. Blocking defects stop execution, while warnings remain attached to downstream artifacts.
- **Metrics and plots require named stages:** consumers must name `raw`, a step ID, or an explicit derived column so provenance is unambiguous.
- **Artifact determinism depends on canonical serialization:** stable key/row ordering, float/NA conventions, filenames, seeds, rendering configuration, and separation of volatile runtime metadata are cross-cutting requirements.
- **CLI/API parity requires a library-first engine:** CLI implementations must not independently parse recipes, apply defaults, or run methods.
- **Plugins require mature internal contracts and golden tests:** publishing entry points before step inputs, unit semantics, diagnostics, and manifest fields stabilize would lock in mistakes.
- **Optional algorithms require dependency availability checks:** a recipe using an absent extra must fail during validation with an exact install hint, never halfway through a run.

## MVP Definition

### Launch With (v1)

Minimum viable here means sufficient to test the reproducibility promise on real lab exports, not the smallest demo.

- [ ] Immutable CSV/TSV/`.xlsx` ingestion with input SHA-256, explicit parser/sheet settings, collision-safe output paths, and no source writes.
- [ ] Versioned strict recipe model with exported JSON Schema, unknown-key rejection, resolved defaults, and cross-field validation.
- [ ] Column roles, group/replicate handling, unit declarations, Pint dimensional checks, and explicit unit conversion.
- [ ] Preflight diagnostics for structure, dtypes/coercion, missingness, duplicates, monotonicity/order, sampling intervals/gaps, and finite values; stable JSON plus readable report.
- [ ] Ordered non-destructive transforms covering explicit missing-data policy, select/crop/sort/deduplicate, one rolling and one polynomial smoother, detrending/filtering, reference/range normalization, and a small validated baseline set.
- [ ] Time/sweep/group summaries, distributions, scatter/correlation views, raw/processed overlays, metric tables, and publication-configurable Matplotlib figures.
- [ ] One robust outlier candidate method and one conservative offline change-point candidate method with explicit parameters, assumptions, and sensitivity/score evidence.
- [ ] Atomic artifact bundle with submitted/resolved recipes, cleaned/derived data, metrics, figures, quality report, transform lineage, environment/version facts, seeds, warnings, and artifact hashes.
- [ ] Shared Python engine exposed through API and CLI, with `inspect`, `validate`, `run`, and `explain`/dry-run behavior plus parity tests and documented exit statuses.
- [ ] Tested clean/dirty time-series and sweep examples, tutorials/reference/caveats, reproducible contributor setup, CI across supported OS/Python versions, citation metadata, license, code of conduct, and contribution guide.

### Add After Validation (v1.x)

- [ ] Reproducibility `verify` and semantic artifact diff — add once real bundles reveal which fields require exact versus tolerance-based comparison.
- [ ] Public transform/analyzer plugin SDK using entry points — add only after at least two out-of-tree method requests fit a stable contract and conformance suite.
- [ ] RO-Crate or PROV-compatible export — add when users need exchange with repositories/workflow systems; build it from the internal lineage model rather than making JSON-LD core state.
- [ ] Self-contained HTML report and optional Excel summary export — add after the stable JSON/CSV/Markdown artifacts are established; convenience formats remain non-authoritative.
- [ ] Additional Excel modes (`.xls`, selected multiple sheets) and parser adapters — add from concrete instrument fixtures, each as an explicit reader contract.
- [ ] Multi-file batch index and replicate/cohort comparison — add when single-dataset recipes are stable; each file still receives an independently verifiable bundle.
- [ ] Carefully selected specialist methods — require maintainer, citation, acceptance fixtures, parameter validation, unit behavior, and diagnostic hooks.

### Future Consideration (v2+)

- [ ] Curated domain plugin collections — only after community demand identifies coherent ownership boundaries.
- [ ] Environment lock/container export — useful for archival reproduction, but LabRecipe should integrate with packaging/Conda/container tools rather than become an environment solver.
- [ ] Optional thin recipe/report UI — only if usability research shows schema, templates, and CLI help are insufficient; it must call the same engine and expose the resolved recipe.
- [ ] Streaming/out-of-core/distributed execution — only when representative datasets exceed local pandas workflows; not justified by the initial time-series/sweep scope.
- [ ] Experiment-management integration — connectors to Expipe/DataLad/ELNs may exchange metadata and bundle references, but LabRecipe should not own acquisition or lab inventory.

## Feature Prioritization Matrix

| Feature | User Value | Implementation Cost | Priority |
|---------|------------|---------------------|----------|
| Immutable file ingestion and raw hash | HIGH | MEDIUM | P1 |
| Strict versioned recipe and resolved defaults | HIGH | MEDIUM | P1 |
| Column roles and grouped/replicate contract | HIGH | MEDIUM | P1 |
| Unit declarations and dimensional checks | HIGH | HIGH | P1 |
| Structural/sampling quality diagnostics | HIGH | MEDIUM | P1 |
| Ordered explicit transform engine | HIGH | HIGH | P1 |
| Curated preprocessing methods and guards | HIGH | HIGH | P1 |
| Time/sweep summaries and plots | HIGH | MEDIUM | P1 |
| Quality gate and machine-readable report | HIGH | MEDIUM | P1 |
| Atomic artifact bundle and manifest | HIGH | HIGH | P1 |
| Shared CLI/API engine and parity tests | HIGH | MEDIUM | P1 |
| Examples, docs, CI, contributor workflow | HIGH | MEDIUM | P1 |
| Transform-level lineage | HIGH | HIGH | P1 (minimal graph) |
| Anomaly/change-point candidates | MEDIUM | HIGH | P1 (one method each) |
| Reproducibility verifier and semantic diff | HIGH | HIGH | P2 |
| Self-contained HTML / Excel summary exports | MEDIUM | MEDIUM | P2 |
| Public plugin SDK | MEDIUM | HIGH | P2 |
| PROV/RO-Crate export | MEDIUM | MEDIUM | P2 |
| Multi-file batch/cohort analysis | MEDIUM | HIGH | P2 |
| GUI/cloud/streaming/distributed execution | LOW for initial users | HIGH | P3 / exclude from v1 |

**Priority key:**

- **P1:** Must have for a scientifically credible launch.
- **P2:** Should follow evidence from v1 use; design v1 so it remains possible.
- **P3:** Future consideration or explicit non-goal until demand changes.

## Competitor and Adjacent-Tool Feature Analysis

| Feature | Scientific Python / specialist libraries | Workflow and experiment tools | LabRecipe approach |
|---------|------------------------------------------|-------------------------------|--------------------|
| Tabular ingestion | pandas exposes powerful CSV/Excel parser controls but leaves policy and provenance to the caller. | DataLad/Snakemake track files/commands; Expipe tracks experiment data and metadata rather than interpreting tabular exports. | Narrow, recorded reader contract; hash raw bytes; make parser and sheet decisions part of the resolved recipe. |
| Dataset validation | Pandera provides dataframe schemas, checks, strict columns, and aggregated errors; it may also coerce or drop when configured. | General workflow tools validate declared workflow inputs, not sampling intervals, duplicate axes, or physical units. | Scientific preflight with stable diagnostic codes; no implicit coercion/drop; blocking versus advisory findings become artifacts. |
| Numerical methods | SciPy, pybaselines, and ruptures provide maintained signal, baseline, statistics, and change-point algorithms with many parameters. | Workflow tools can call them but do not explain their experimental preconditions. | Curated wrappers, explicit parameters/citations, unit and sampling guards, stage lineage, and result caveats; do not duplicate whole method catalogs. |
| Units | Pint handles quantities, conversions, dimensionality, registries, and NumPy interoperation. | Units are usually opaque metadata unless a workflow step enforces them. | Pint-backed recipe and operation contracts while retaining interoperable pandas/NumPy data and explicit conversion provenance. |
| Provenance | Ordinary scripts usually rely on notebooks, source control, or user logging. | DataLad records command/input/output provenance; Snakemake records workflow metadata and reports; Expipe formalizes experiment metadata. | Transform-level chain from raw hash through stages to each metric/plot, plus environment and artifact hashes; later export to standards/tools. |
| Re-execution and caching | Libraries are deterministic only to the extent their inputs, seeds, versions, and environments are controlled. | Snakemake supports dry runs, content-aware output caching, software deployment, and workflow reports; DataLad supports rerun. | Single local run with no v1 cache; stable bundle identity, seeds and environment facts; later semantic verifier. Compose inside Snakemake/DataLad for larger workflows. |
| Reports and artifacts | Matplotlib saves many formats; pandas writes tables; assembly is manual. | Snakemake can build self-contained reports with runtime/provenance metadata. | Opinionated scientific bundle: canonical data/JSON first, readable quality report, figures, and direct links between caveats and results. |
| Extensibility | Python functions and specialist library APIs are inherently extensible. | Snakemake has multiple mature plugin types; Expipe also documents plugins. | Internal registry first; later narrow entry-point namespaces with schema/unit/determinism contracts and conformance tests. |
| Scope | Maximum flexibility but researchers glue components together repeatedly. | Broad workflow, storage, provenance, or experiment-management scope. | One recipe, one local experimental dataset, one deterministic evidence bundle. Breadth is intentionally delegated. |

## Acceptance Themes Across Features

These rules should become reusable test categories rather than prose-only aspirations:

1. **No invisible scientific action:** every reorder, exclusion, fill, conversion, smoothing, baseline, normalization, aggregation, and stochastic choice is represented in the resolved recipe and lineage.
2. **No success without evidence:** a successful run always has a finalized manifest, quality report, and hashes for every declared artifact; failures cannot masquerade as completed bundles.
3. **No ambiguous units:** unknown, missing, incompatible, offset, or context-dependent units are either explicitly allowed and reported or block the affected operation.
4. **No surface drift:** API and CLI fixtures produce the same resolved plan and scientific artifacts; UI formatting is not allowed to change defaults.
5. **No fragile image-byte tests as scientific proof:** compare source data, plot specification, metadata, and selected rendered invariants; retain hashes as environment-specific evidence.
6. **No optional dependency surprises:** method/reader availability is checked at validation time with the exact missing extra and installed provider version recorded when used.
7. **No plugin escape hatch around trust:** plugins cannot write raw inputs through the core interface, omit schemas/diagnostics, or emit untracked artifacts.
8. **No untested documentation:** tutorial recipes run in CI against packaged example data; method caveats and citations live beside parameter reference.

## Sources

### Tabular I/O and Validation

- [pandas `read_csv` documentation](https://pandas.pydata.org/pandas-docs/stable/reference/api/pandas.read_csv.html) — explicit delimiter, dtype, NA, date, encoding, decimal, bad-line, and backend controls motivate recording parser configuration.
- [pandas `read_excel` documentation](https://pandas.pydata.org/docs/reference/api/pandas.read_excel.html) — sheet selection, engine behavior, converters, NA/date handling, and supported formats show why Excel ingestion must be explicit and bounded.
- [Pandera dataframe schemas](https://pandera.readthedocs.io/en/latest/dataframe_schemas.html) and [error reports](https://pandera.readthedocs.io/en/stable/) — evidence for strict columns, ordered checks, runtime validation, and aggregated actionable errors. LabRecipe should avoid Pandera's optional coercion/drop behavior unless represented as explicit transforms.
- [Pydantic strict mode](https://pydantic.dev/docs/validation/latest/concepts/strict_mode/) and [JSON Schema generation](https://pydantic.dev/docs/validation/latest/concepts/json_schema/) — basis for a strict typed recipe model and editor/tool-compatible Draft 2020-12 schema.
- [JSON Schema introduction](https://json-schema.org/learn/getting-started-step-by-step) — standard vocabulary for human-readable structure, constraints, annotations, and validation.

### Units and Scientific Methods

- [Pint tutorial](https://pint.readthedocs.io/en/0.25.2/getting/tutorial.html), [base API](https://pint.readthedocs.io/en/latest/api/base.html), and [NumPy support](https://pint.readthedocs.io/en/stable/user/numpy.html) — quantities, registries, conversions, dimensionality errors, unit-stripping warnings, and array interoperation.
- [Pint contexts](https://pint.readthedocs.io/en/stable/user/contexts.html) — shows that cross-dimensional conversions can depend on explicit physical contexts; LabRecipe should not enable them implicitly.
- [SciPy signal processing reference](https://docs.scipy.org/doc/scipy/reference/signal.html) and [`filtfilt` caveats](https://docs.scipy.org/doc/scipy/reference/generated/scipy.signal.filtfilt.html) — available filters, explicit sampling-frequency parameters, numerical-form recommendations, padding, and unavoidable edge transients.
- [SciPy bootstrap](https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.bootstrap.html) and [permutation test](https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.permutation_test.html) — explicit resampling counts, alternatives, pairing, confidence, and RNG requirements illustrate what statistical provenance must record.
- [pybaselines algorithm families](https://pybaselines.readthedocs.io/en/stable/algorithms/index.html) and [parameter selection guidance](https://pybaselines.readthedocs.io/en/latest/parameter_selection.html) — specialist breadth and the warning that defaults should not be assumed to fit every dataset support curated wrappers, explicit parameters, and sensitivity evidence.
- [ruptures documentation](https://centre-borelli.github.io/ruptures-docs/) and [fit/predict contract](https://centre-borelli.github.io/ruptures-docs/fit-and-predict/) — offline change-point methods, model/cost choices, penalty/minimum-size parameters, and modular extension; supports labeling results as method-dependent candidates.
- [NumPy random compatibility policy](https://numpy.org/doc/2.0/reference/random/compatibility.html) — reproducibility guarantees are conditional on bit generator, seed, call sequence, build, environment, and machine; supports explicit RNG/environment capture and tolerance-aware verification.
- [Matplotlib `savefig`](https://matplotlib.org/stable/api/_as_gen/matplotlib.pyplot.savefig.html) — format-, DPI-, metadata-, and backend-dependent rendering controls support recording figure configuration rather than promising universal byte identity.

### Provenance and Existing Experiment Workflows

- [W3C PROV-O Recommendation](https://www.w3.org/TR/prov-o/) — entity/activity/agent model and `used`, `wasGeneratedBy`, and `wasDerivedFrom` relations inform the internal lineage graph.
- [RO-Crate specification](https://www.researchobject.org/ro-crate/specification.html) — current research-object packaging standard and a suitable later export target, not a reason to expose JSON-LD complexity in the core recipe.
- [DataLad provenance capture](https://docs.datalad.org/en/latest/design/provenance_capture.html) and [`datalad run`](https://docs.datalad.org/en/latest/generated/man/datalad-run.html) — command, dataset, input/output, working-directory, exit, and rerun records show the value of exhaustive declared I/O and clarify LabRecipe's finer transform-level niche.
- [Expipe documentation](https://expipe.readthedocs.io/en/latest/) — lightweight, tool-agnostic experiment data/metadata management; supports integration rather than recreating experiment management.
- [Snakemake CLI](https://snakemake.readthedocs.io/en/stable/executing/cli.html), [reports](https://snakemake.readthedocs.io/en/latest/snakefiles/reporting.html), and [plugin architecture](https://snakemake.readthedocs.io/en/latest/project_info/codebase.html) — dry runs, content-aware caching, provenance-rich reports, stable plugin interfaces, catalogs, and conformance tests illustrate both composability opportunities and scope to avoid.

### Packaging, Plugins, Documentation, and Contributor Experience

- [PyPA plugin discovery guide](https://packaging.python.org/en/latest/guides/creating-and-discovering-plugins/) and [entry-points specification](https://packaging.python.org/en/latest/specifications/entry-points/) — standard distribution metadata mechanism for future out-of-tree operations.
- [Python `importlib.metadata`](https://docs.python.org/3/library/importlib.metadata.html) — installed distribution versions and entry-point discovery for environment capture and plugin loading.
- [PyPA `pyproject.toml` guide](https://packaging.python.org/en/latest/guides/writing-pyproject-toml/) — optional dependencies/extras support keeping Excel or specialist methods out of the minimal install when appropriate.
- [Scientific Python SPEC 0](https://scientific-python.org/specs/spec-0000/) — coordinated, time-based minimum dependency policy for a maintainable cross-platform scientific package.
- [pyOpenSci documentation guide](https://www.pyopensci.org/python-package-guide/documentation/index.html), [CONTRIBUTING guidance](https://www.pyopensci.org/python-package-guide/documentation/repository-files/contributing-file.html), and [development-guide guidance](https://www.pyopensci.org/python-package-guide/documentation/repository-files/development-guide.html) — documentation for users and contributors, tested examples, environment setup, test/docs commands, and contribution expectations are adoption infrastructure, not polish.

### Synthesis Confidence

- **HIGH:** immutable raw inputs, explicit transforms, strict recipe validation, units, quality diagnostics, deterministic logical artifacts, one engine for CLI/API, and documentation/examples are directly supported by mature adjacent-tool contracts and the project's stated core value.
- **MEDIUM:** which baseline/change-point methods deserve built-in status, exact quality severity defaults, optional dependency grouping, and demand for multi-file analysis require representative user datasets.
- **MEDIUM/LOW until validated:** public plugin ecosystem, RO-Crate export priority, GUI, cloud, and experiment-manager integrations. The architecture should permit them without pulling them into v1.

---
*Feature research for: LabRecipe*
*Researched: 2026-07-14*
