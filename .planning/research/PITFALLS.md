# Pitfalls Research

**Domain:** Recipe-driven, reproducible analysis of local experimental time-series and parameter-sweep tables
**Researched:** 2026-07-14
**Confidence:** HIGH for ingestion, preprocessing, recipe, provenance, and numerical pitfalls; MEDIUM for exact plugin and performance limits, which require representative user datasets

## Roadmap Phase Vocabulary

No roadmap exists yet, so the phase names below are proposed dependency boundaries rather than claims about an approved plan:

1. **Phase 1 — Input and Recipe Contract:** immutable local-file ingestion, parser inspection, strict versioned recipes, column roles, and units.
2. **Phase 2 — Scientific Transform Engine:** stage isolation, grouping, missing-data policy, sampling checks, preprocessing, and transform lineage.
3. **Phase 3 — Analysis and Visualization:** metrics, statistics, anomaly/change-point candidates, and evidence-bearing plots.
4. **Phase 4 — Evidence Bundle and Reproduction:** canonical artifacts, provenance, atomic finalization, deterministic execution, and semantic verification.
5. **Phase 5 — Release Hardening and Extensions:** cross-platform CI, security limits, performance budgets, documentation, and any public plugin contract.

The ordering matters. A plot or metric cannot be made trustworthy later if ingestion already discarded a label, a transform crossed replicate boundaries, or the resolved recipe was never preserved.

## Critical Pitfalls

### Pitfall 1: Parser Defaults Silently Redefine the Experiment

**What goes wrong:**
CSV/TSV values are converted before scientific validation. A sample label such as `NA` becomes missing; comma decimals remain strings or are split at the wrong delimiter; identifiers lose leading zeros; mixed numeric/text columns become `object`; day/month timestamps are swapped; invalid values are coerced to `NaN`; or milliseconds are treated as seconds. The resulting table looks plausible, so downstream code analyzes a different dataset without failing.

**Why it happens:**
General-purpose readers optimize for convenience and infer delimiter, dtype, dates, and missing-value tokens. pandas documents a non-empty default NA vocabulary and multiple parser engines with different capabilities. Units embedded in headers are metadata, not a safe conversion instruction. Developers often validate only the parsed dataframe, after the original token-to-value decisions are already invisible.

**How to avoid:**

- Hash input bytes before parsing and preserve file size, encoding, delimiter, quote/escape rules, header row, decimal/thousands separator, date format/time zone, parser engine/version, and exact NA tokens in the resolved recipe.
- Read conservatively for inspection, report original token examples and coercion failures, then apply an explicit typed column contract. Numeric conversion must report invalid token count and row locations; it must never be an unrecorded `errors="coerce"`.
- Keep units in a separate validated schema. Require explicit unitless declarations, compatible conversions, and recorded scale factors; never infer a conversion merely from a column name.
- Build dirty fixtures for `NA` as both label and missing token, comma decimals, quoted delimiters, leading-zero IDs, mixed time zones, duplicate headers, non-finite values, and Unicode/BOM variants.

**Warning signs:**
Unexpected `object` dtypes; integer IDs rendered as floats; a large jump in missingness immediately after parsing; factor-of-1,000 shifts; parser results changing when row order or engine changes; dates clustered in the first twelve days of each month; or different inferred schemas between a sample and the full file.

**Phase to address:**
Phase 1. Acceptance must compare parsed values, dtype/unit contracts, coercion diagnostics, and resolved parser facts against dirty golden fixtures.

---

### Pitfall 2: Excel Is Treated Like a Plain Table

**What goes wrong:**
The first worksheet is read although the data are elsewhere; merged cells become implicit labels; formula cells expose stale cached values; hidden rows, title blocks, footnotes, multiple header rows, and text-formatted numbers alter the table; date systems or display formats are mistaken for stored values. A workbook may change meaning when opened and recalculated in Excel even though its file name is unchanged.

**Why it happens:**
An `.xlsx` file is a workbook/container with sheets, formulas, styles, links, and cached results. pandas defaults `sheet_name=0`, infers column types, and documents forward filling related to merged cells when `index_col` is used. openpyxl's `data_only` returns the value stored the last time Excel read the sheet; it does not prove that the formula was freshly evaluated.

**How to avoid:**

- Scope v1 to a named `.xlsx` sheet with explicit header/use-column/range settings. Do not concatenate sheets implicitly or support legacy `.xls` by accident.
- Inspect workbook metadata before tabular parsing: sheet list and visibility, used range, merged regions, formula count, cached-value policy, external links, and engine/version. Block or prominently warn on formulas unless a documented policy is selected.
- Do not use `index_col` during raw inspection when it would forward-fill merged labels. Represent any later fill as an explicit transform with affected-cell counts.
- Hash the workbook bytes, not a dataframe exported from it. Preserve the chosen sheet and structural diagnostics in provenance.

**Warning signs:**
Columns named `Unnamed: ...`; leading all-NaN rows; duplicated or multi-level headers; repeated labels exactly matching merged spans; blank or unexpectedly old formula results; multiple plausible data sheets; or a row/column count that differs from the instrument export documentation.

**Phase to address:**
Phase 1, with adversarial workbook fixtures; Phase 5 verifies Windows/macOS/Linux reader parity for supported workbooks.

---

### Pitfall 3: Regular-Grid Algorithms Are Applied to Irregular or Grouped Data

**What goes wrong:**
A filter, derivative, integral, FFT-like analysis, sample-count window, or change-point method assumes equal spacing while timestamps contain jitter, gaps, duplicates, descending sweeps, or resets between replicates. Frequencies, rates, areas, and event locations are then scientifically wrong. A rolling window may bridge the end of one replicate to the start of another.

**Why it happens:**
Many APIs accept only the signal array or a single `delta`/`fs`, so the regular-spacing assumption is easy to omit. Developers sort the whole dataframe or operate row-wise without making group boundaries and axis semantics part of the method contract.

**How to avoid:**

- Preflight each group/replicate independently for axis type/unit, monotonic direction, duplicate axis values, median interval, robust interval spread, gap ratio, and resets.
- Every method declares whether it requires a regular grid, increasing order, unique coordinates, and a minimum group length. Block incompatible input or require an explicit resampling/interpolation transform.
- Express windows in both samples and physical duration in reports. Record resampling grid, interpolation method, extrapolation policy, and synthetic-point mask.
- Keep descending sweeps valid when scientifically meaningful; reversal or sorting is an explicit transform. Use irregular-sampling methods only with their own assumptions exposed—for example, SciPy documents Lomb–Scargle specifically for uneven temporal sampling.

**Warning signs:**
One global sampling interval despite multiple groups; cutoff frequency with no recorded `fs`; gap/median-interval ratios much larger than one; nonzero derivatives across acquisition gaps; discontinuities at replicate joins; or results changing substantially after harmless row reordering.

**Phase to address:**
Sampling diagnostics belong in Phase 1; algorithm preconditions, group isolation, and explicit resampling belong in Phase 2.

---

### Pitfall 4: Smoothing and Baseline Correction Manufacture Features

**What goes wrong:**
Preprocessing shifts peaks, suppresses narrow events, creates ringing, bends endpoints, subtracts real slow physics as “baseline,” produces negative values, or changes extrema and transition locations. Edge artifacts are then reported as anomalies or regime changes. Default baseline parameters work on a demo but not on a new signal class.

**Why it happens:**
Smooth output looks cleaner and methods expose deceptively simple calls. Yet SciPy documents multiple Savitzky–Golay edge modes and unavoidable `filtfilt` edge transients; pybaselines explicitly warns not to assume defaults fit a dataset. Parameter choices interact with sample spacing, feature width, group length, and transform order.

**How to avoid:**

- Require method, provider/version, complete resolved parameters, window in samples and axis units, edge mode/padding, and order within the pipeline.
- Validate window/polyorder/cutoff/group-length constraints and regular sampling before execution. Process groups separately.
- Emit raw-versus-processed overlays, residual or estimated-baseline traces, edge-influence masks, extrema/area changes, convergence facts, and at least a small sensitivity comparison for high-impact parameters.
- Test impulses, steps, peaks near both edges, short groups, concave baselines, positive/negative peaks, and gaps. Do not auto-select a “best” method silently.

**Warning signs:**
Peaks appear only after preprocessing; endpoints move disproportionately; results change with edge mode or a small window change; baseline crosses obvious signal peaks; warnings are logged but absent from plots; or the same parameters are used for groups with different sampling rates.

**Phase to address:**
Phase 2, with Phase 3 prohibited from consuming a transformed stage unless its caveats and lineage are attached.

---

### Pitfall 5: Missing and Non-Finite Values Change Denominators Invisibly

**What goes wrong:**
NaNs propagate into an entire filter or statistic, or are omitted pairwise so each correlation uses a different subset. Interpolation treats long acquisition gaps like short dropouts. `inf` survives a missing-value check. An all-NaN group returns NaN with only a warning. Metrics and plots omit samples without exposing the effective sample count, making groups incomparable.

**Why it happens:**
NumPy, pandas, SciPy, and individual algorithms have different skip/propagate/raise defaults. `nanmean`-style helpers can make omission feel harmless, while SciPy statistical methods expose `nan_policy` precisely because the choice changes results.

**How to avoid:**

- Distinguish parser missing tokens, IEEE NaN, positive/negative infinity, masked/flagged values, and values created by transforms.
- Require a per-step `nan_policy`; record counts before/after by column and group, row exclusions, imputed mask, maximum interpolated gap, and each metric's effective `n`.
- Block all-missing, constant, too-short, zero-denominator, and non-finite outputs where a method cannot interpret them. Treat warnings as structured diagnostics, not console text.
- For paired statistics, record the exact pairing/exclusion rule; for plots, optionally mark missing and imputed positions.

**Warning signs:**
Different metric tables have unexplained `n`; warnings such as all-NaN slices; missingness falls to zero without an interpolation artifact; correlations change when an unrelated column is added; or long gaps are connected by smooth lines.

**Phase to address:**
Phase 1 diagnoses missingness; Phase 2 owns explicit handling; Phase 3 reports the effective sample set for every result.

---

### Pitfall 6: Raw, Derived, and Grouped Data Leak Into One Another

**What goes wrong:**
A “cleaned” column overwrites a measurement, a pandas view mutation changes an earlier stage, a metric accidentally reads the latest stage instead of the named one, or a transform crosses group/replicate boundaries. Rerunning steps in another order changes results, and the original values cannot be reconstructed in memory or artifacts.

**Why it happens:**
Mutable dataframes encourage in-place operations and ambiguous names such as `signal`. pandas has historically had subtle view/copy behavior, and even with Copy-on-Write, application-level stage confusion remains. Pipeline code often passes a single ever-mutating dataframe for convenience.

**How to avoid:**

- Model immutable named stages. Each transform is a pure operation from a declared stage/columns to a new stage/columns and returns row lineage plus diagnostics.
- Never expose a writable raw frame to operations; never overwrite raw inputs or reuse a column name without an explicit, auditable replacement policy.
- Require every metric and plot to name its source stage. Enforce group keys centrally and test that separate execution per group equals grouped execution.
- Record row-count deltas, column additions/removals, group cardinality, and input/output hashes or stable fingerprints per stage.

**Warning signs:**
`inplace=True`; chained assignment; shallow-copy-dependent tests; repeated generic column names; functions that accept and return the same dataframe object; metrics without a source-stage field; or values near group boundaries depending on adjacent groups.

**Phase to address:**
Phase 2. The stage/lineage model is architectural and expensive to retrofit after methods and artifacts are built.

---

### Pitfall 7: The Executed Recipe Is Mutable, Ambiguous, or Mostly Defaults

**What goes wrong:**
The submitted YAML says one thing while in-memory mutation, environment-specific defaults, aliases, duplicate keys, or a later schema version changes what executes. Only the short user recipe is archived, so the actual parameters cannot be reconstructed. A misspelled field is ignored and a library default silently supplies the scientific choice.

**Why it happens:**
Configuration is treated as a convenience layer rather than the experimental protocol. YAML has implicit scalar typing and aliases; its specification requires unique mapping keys, but loaders do not all reject duplicates. Library defaults evolve. Python dictionaries and nested lists remain mutable unless deliberately frozen.

**How to avoid:**

- Preserve three distinct artifacts: submitted recipe bytes, parsed canonical recipe, and immutable resolved recipe with every default and provider/version made explicit.
- Require `schema_version`; reject duplicate/unknown keys, wrong types, invalid cross-field combinations, and unavailable methods. Do not use mapping order to define pipeline order; use a sequence with unique step IDs.
- Deep-freeze the validated model, hash the resolved form, and pass read-only step configuration to operations. Never mutate recipe state to store runtime results.
- Make default changes schema-versioned and migration-driven. API and CLI must call the same resolver and produce byte-equivalent canonical logical content.

**Warning signs:**
Manifest parameters absent from YAML; `dict.update()` during execution; unknown fields accepted; duplicate step IDs; defaults differing between CLI and API; run identity based only on submitted text; or dependency upgrades changing results without recipe diffs.

**Phase to address:**
Phase 1 establishes the contract; Phase 4 verifies submitted/resolved hashes and API/CLI parity.

---

### Pitfall 8: A Seed Is Mistaken for Determinism

**What goes wrong:**
Bootstrap intervals, permutation tests, randomized anomaly methods, or parallel work produce different results across runs. A global RNG is consumed in a different order; changing batch size changes the stream; parallel result order changes serialization. Even fixed seeds can differ across NumPy builds, CPUs, linked numerical libraries, or algorithm versions.

**Why it happens:**
“Set the seed” is a partial rule. NumPy's compatibility policy conditions stream reproducibility on the BitGenerator, seed, call sequence/shape, build, environment, and machine. Floating-point reductions and linear algebra can vary at low order across BLAS/platforms.

**How to avoid:**

- Use explicit per-step `Generator` instances; record BitGenerator, seed/entropy, resample count, batch shape, method/provider version, and deterministic child-seed derivation. Never depend on module-global RNG state.
- Give output records stable semantic keys and sort before serialization; do not let task completion order define filenames or rows.
- Capture Python, LabRecipe, NumPy/SciPy, plugin, platform, CPU/architecture, and relevant BLAS/backend facts. Define reproducibility as numerical/logical equivalence under declared tolerances, not universal identical bytes.
- Run same-environment repeat tests and a supported-OS matrix; include a stochastic fixture whose result and RNG record are checked together.

**Warning signs:**
Unseeded `default_rng()` inside methods; global `np.random`; seeds in logs but not the manifest; different results when worker or batch count changes; unordered set/dict iteration in artifacts; or CI flakes only on one architecture.

**Phase to address:**
Phase 3 specifies stochastic method contracts; Phase 4 implements deterministic orchestration and environment capture; Phase 5 exercises the OS matrix.

---

### Pitfall 9: Provenance Records the Command but Not the Scientific Derivation

**What goes wrong:**
A manifest contains a timestamp and package version but cannot answer which input bytes, sheet, parser settings, unit conversion, exclusions, transform stage, warnings, or sample rows produced a metric or figure. A crash leaves a half-written directory that looks successful. Hashing only parsed data hides parser behavior; hashing only images makes regeneration unverifiable.

**Why it happens:**
Provenance is added as logging after the engine is built. Developers record run-level metadata but do not model entities, transform activities, and derivations. Outputs are written directly to their final names, and success is inferred from directory existence.

**How to avoid:**

- Use a minimal lineage graph: raw bytes and stages are entities; reader/transforms/analyses/renderers are activities; every artifact references its source stage and columns. W3C PROV's `used`, `wasGeneratedBy`, and `wasDerivedFrom` are a useful model without requiring RDF in v1.
- Record input SHA-256 before parsing, size, parser/workbook facts, submitted/resolved recipe hashes, unit registry/definitions, every step and row-count delta, diagnostics, RNG, environment, artifact hashes, and final status.
- Stage outputs in a temporary run directory, validate the full declared artifact set and hashes, then atomically finalize with an explicit completion marker. Failed runs remain clearly failed and cannot be reused as successful bundles.
- Exclude volatile timestamps from content identity while retaining them as descriptive metadata.

**Warning signs:**
A plot has no stage/column reference; manifest cannot explain row exclusions; input hash is computed from CSV re-export; warnings live only in console output; success is printed before manifest finalization; or a missing artifact still yields exit code 0.

**Phase to address:**
The identifiers must be designed in Phase 2; complete bundles, atomic finalization, and semantic verification belong in Phase 4.

---

### Pitfall 10: Reproducibility Tests Use the Wrong Equality

**What goes wrong:**
Tests either demand byte-identical PNG/PDF and fail across valid environments, or use lax generic tolerances that accept scientifically meaningful numerical drift. NaN masks or shapes differ but broadcasting or `equal_nan=True` hides it. Very small signals pass an inappropriate absolute tolerance.

**Why it happens:**
One equality helper is applied to all artifacts. NumPy documents that `allclose` is asymmetric, broadcasts shapes, and has a default absolute tolerance inappropriate for magnitudes much smaller than one. Matplotlib font selection and glyph rendering depend on installed fonts, backends, and FreeType versions.

**How to avoid:**

- Define equivalence per artifact: exact schema/keys/order/codes; exact shapes, units, group labels, and NaN masks; metric-specific `rtol`/`atol` justified in physical units and with an explicit reference operand; and separate figure specification/plot-data checks from tolerant visual smoke tests.
- Record tolerances in verification output. Fail shape mismatch before numerical comparison and never use broadcasting as a convenience.
- Pin backend/font assets where practical for CI, but capture renderer, Matplotlib/FreeType versions, DPI, format, dimensions, style, and fonts in provenance.
- Preserve figure hashes as evidence for that environment, not as the definition of scientific equivalence.

**Warning signs:**
One global `allclose`; default tolerances near zero; `equal_nan=True` without a separate mask assertion; golden PNGs failing only on another OS; or image hashes passing while plotted source data changed.

**Phase to address:**
Phase 4 defines semantic verification; Phase 5 calibrates cross-platform rendering tests.

---

### Pitfall 11: Polished Plots and P-Values Overstate the Evidence

**What goes wrong:**
Autocorrelated time points are treated as independent replicates; technical repeats are pooled as biological/experimental replicates; multiple correlations or change points are searched without multiplicity context; a default equal-variance t-test is used; smoothing makes uncertainty look smaller; connected lines bridge missing regions; truncated or log axes, dual axes, hidden outliers, and aggregate-only bars exaggerate effects. Algorithmic candidates are described as physical transitions.

**Why it happens:**
Plotting and statistics APIs can return a number or attractive figure without understanding experimental design. SciPy documents assumptions and options such as `equal_var`, `nan_policy`, pairing, alternatives, resampling counts, and RNG, but wrappers often expose only the headline statistic.

**How to avoid:**

- Make group and replicate roles explicit. Summarize at the experimental unit appropriate to the claim; never inflate `n` with time samples or sweep points.
- Report effect size, confidence interval, effective `n`, exclusions, test name/version, assumptions, alternative, pairing, variance policy, multiplicity context, and seed/resamples. Treat anomaly/change-point results as method-dependent candidates.
- Show raw points/traces and processed overlays where feasible; indicate gaps, imputed values, edge regions, uncertainty definition, axis transforms/limits, and units. Avoid dual axes by default and warn on clipped data.
- Provide assumption diagnostics and sensitivity evidence, not automated causal prose. Correlation is a relationship measure, not evidence of causation or a physical mechanism.

**Warning signs:**
`n` equals rows rather than replicates; error bars have no definition; p-values without effect sizes; all pairwise correlations reported selectively; plot axes omit units or zero/reference context; gaps are connected; or change-point labels say “transition” without method/penalty sensitivity.

**Phase to address:**
Phase 3, with fixture-based tests for replicate aggregation, missing markers, plot metadata, and cautious terminology.

---

### Pitfall 12: A “Local” Recipe or Plugin Is Assumed Safe

**What goes wrong:**
A shared YAML recipe constructs Python objects or triggers code; aliases consume excessive memory; arbitrary expressions/callbacks execute; a discovered plugin runs on import; output paths escape the run directory or alias the raw input through symlinks; an oversized workbook exhausts resources. Scientific reproducibility becomes a code-execution and data-loss boundary.

**Why it happens:**
Human-readable configuration feels inert, but PyYAML warns that unrestricted `yaml.load` can call Python functions. Python entry points are loaded by importing their target. Recipes frequently circulate by email or repositories, and local paths are often trusted without containment checks.

**How to avoid:**

- Use a safe YAML loader plus strict schema; reject Python-specific/custom tags, duplicate keys, multiple documents, arbitrary expressions, shell/Jinja, and unbounded aliases/depth/size. Validate before resolving any path or plugin.
- Resolve/canonicalize paths, enforce containment, reject input/output identity including symlinks, never overwrite raw inputs, and use collision-safe atomic outputs.
- Make third-party plugins explicit opt-in, identify distribution/version/entry point in the plan and manifest, and state that enabling a plugin executes installed Python code. Publish a plugin contract only after isolation/conformance tests; a schema is not a security sandbox.
- Bound file bytes, decompressed workbook size, sheet/row/column counts, artifacts, and plotting points with actionable failures.

**Warning signs:**
`yaml.load`/`UnsafeLoader`; `eval`, `exec`, shell, or Jinja in the recipe path; automatic loading of every entry point; recipes choosing arbitrary import strings; `../` output names; direct writes beside input files; or no size limits for YAML/Excel.

**Phase to address:**
Safe recipe/path handling is Phase 1; artifact containment is Phase 4; plugin loading and resource-abuse tests are Phase 5.

## Technical Debt Patterns

| Shortcut | Immediate Benefit | Long-term Cost | When Acceptable |
|----------|-------------------|----------------|-----------------|
| One mutable dataframe for the whole run | Simple method signatures | Raw/derived leakage, ambiguous stage selection, irrecoverable lineage | Never in the execution engine |
| Rely on pandas/SciPy defaults | Less recipe/schema code | Results drift with versions and hidden scientific choices | Only in an isolated prototype whose outputs are not presented as reproducible |
| Hash parsed/exported data only | Easy caching | Cannot detect parser, sheet, formula-cache, or token interpretation changes | Never as the input evidence hash |
| Free-form transform parameter dictionaries | Fast method additions | Unknown keys, inconsistent validation, unversioned semantics | Internal spike only; replace before a method is public |
| Console warnings instead of diagnostic records | Minimal reporting | Caveats disappear in notebooks and batch runs | Never for scientific or quality warnings |
| Golden image bytes as the only plot test | Easy regression setup | Cross-platform flakes and no check of plotted data | Only as a same-environment smoke test beside semantic checks |
| Broad public plugin API in v1 | Appears extensible | Freezes unstable internals and bypasses units/provenance/security | Defer until built-in contracts and conformance tests are stable |
| Keep every full dataframe stage in memory | Convenient debugging | Memory grows with rows × columns × stages | Small examples; production runner should allow artifact-backed or released stages |
| Export Excel as the authoritative result | Familiar to users | Type/formula/style round-trip ambiguity | Convenience copy only; JSON/CSV/manifest remain authoritative |
| Catch all exceptions and emit partial outputs | Friendly-looking runs | Failed bundles masquerade as success | Never; typed failure plus explicit incomplete status |

## Integration Gotchas

For LabRecipe, “integration” primarily means scientific libraries and file formats rather than external services.

| Integration | Common Mistake | Correct Approach |
|-------------|----------------|------------------|
| pandas CSV/TSV | Accept inferred NA/dtype/date behavior as fact | Resolve and record parser policy; inspect raw tokens and coercion failures |
| pandas/openpyxl Excel | Read sheet 0 and cached values without workbook diagnostics | Require named sheet/range; record formulas, merged cells, links, and engine/version |
| Pint | Strip magnitudes before validation or enable dimensional contexts globally | Validate dimensionality at operation boundaries; record conversions, registry, and any explicit context |
| SciPy signal | Pass row-order arrays with no sampling/group contract | Check per-group spacing/order; resolve `fs`, window, edge, and NaN policies |
| pybaselines | Trust default method parameters on all signal types | Curate methods; require parameter and residual/sensitivity evidence |
| SciPy stats | Wrap only statistic/p-value and inherit defaults | Expose assumptions, pairing, variance/NaN policy, RNG/resamples, `n`, effect size, and CI |
| Matplotlib | Treat saved bytes as platform-independent | Record backend/font/FreeType/spec; verify plot data and structure separately |
| Python entry points | Auto-discover and load all installed plugins | Explicit allow/enable list, version/provenance record, compatibility and failure isolation |

## Performance Traps

Thresholds are starting budgets for benchmarks, not promises; representative instrument exports should tune them.

| Trap | Symptoms | Prevention | When It Breaks |
|------|----------|------------|----------------|
| Eager full copies at every stage | Memory spikes and swapping | Immutable logical stages with Copy-on-Write-aware implementation; release/materialize selectively | Often near 10+ stages over ~1 million rows or wide tables |
| Loading every Excel sheet/style/formula eagerly | Slow inspect and very high memory | Inspect workbook metadata, then read only selected sheet/range; enforce workbook limits | Workbooks with many sheets, formatting-heavy used ranges, or hundreds of MB decompressed XML |
| Python row loops and per-cell unit objects | Minutes for simple transforms | Vectorize NumPy/pandas operations; validate units once per column and operate on canonical magnitudes | Commonly visible above 100k–1M rows |
| Plotting every point with markers | Huge files and unusable rendering | Preserve full numeric data; use deterministic display decimation/envelopes disclosed in plot metadata | Dense traces around 100k+ visible points per layer |
| All-pairs correlations/plots | Quadratic runtime/artifact explosion | Require selected variables or explicit cap; report requested comparisons | Tens to hundreds of signals (`O(p^2)`) |
| Unbounded bootstrap/permutation batching | RAM grows with `batch × n`; runtime surprises | Resolve `n_resamples`, batch, seed, and budget; stream where supported | Large `n` combined with thousands of resamples |
| Re-hashing/re-serializing all stages repeatedly | I/O dominates analysis | Hash raw once while reading; serialize each finalized artifact once; cache within a run only | Large tables with many downstream artifacts |
| Retaining open Matplotlib figures | Memory and descriptor growth | Close figures deterministically after save; test repeated plot generation | Batch runs with dozens/hundreds of figures |

## Security Mistakes

| Mistake | Risk | Prevention |
|---------|------|------------|
| Unsafe YAML constructors or arbitrary recipe code | Arbitrary local code execution | Safe loader, strict standard tags/schema, no expressions/callbacks/shell, size/depth/alias limits |
| Implicit plugin loading | Installed third-party code executes before user consent; results vary by environment | Explicit enablement/allowlist, identity/version in plan and manifest, conformance tests |
| Uncontained output paths or symlink aliases | Raw data overwrite or writes outside the bundle | Canonical path containment and same-file checks; new atomic run directory |
| Unbounded compressed Excel/YAML/artifacts | Memory, disk, or CPU exhaustion | Preflight byte/decompressed/row/column/artifact limits with typed failure |
| Formula-like cells in later spreadsheet exports | Spreadsheet formula injection when a human opens output | If Excel export is added, escape or explicitly type untrusted leading `=`, `+`, `-`, `@`; keep it non-authoritative |
| Manifest leaks absolute paths/usernames by default | Sensitive lab directory structure is shared with bundles | Store a portable logical input name by default; make full local path optional and clearly classified |

## UX Pitfalls

| Pitfall | User Impact | Better Approach |
|---------|-------------|-----------------|
| “Helpful” auto-fixes | User cannot tell what data were sorted, dropped, filled, or converted | Diagnose automatically; require explicit transform and show a recipe snippet |
| Warning flood without stable codes | Important acquisition defects are missed | Structured code/severity/count/columns/groups/examples; readable summary plus JSON |
| Method names without assumptions | Users select algorithms by familiarity | Put sampling, edge, units, minimum-data, and interpretation caveats beside parameters |
| Sample-count windows only | Same recipe means different physical duration across files | Display and validate both samples and axis-unit duration |
| Success despite quality failure | Partial or suspect results get published | Distinct validation failure, execution failure, quality-failed completion, and success states/exit codes |
| Raw and processed plots shown separately | Preprocessing artifacts are hard to spot | Default overlay or linked panels with shared axes, missing/imputed/edge markers |
| Provenance as machine-only JSON | Researchers cannot review what happened | Canonical JSON plus concise readable report that links every metric/figure to its stage and warnings |
| Reproducibility marketed as byte identity | Normal platform differences look like corruption | Explain exact logical vs tolerance-based numeric vs environment-specific rendered equivalence |

## "Looks Done But Isn't" Checklist

- [ ] **CSV/TSV ingestion:** A clean file loads — also verify NA vocabulary, decimal/encoding/date policy, mixed tokens, duplicates, and input-byte hash.
- [ ] **Excel ingestion:** One workbook loads — also verify named-sheet selection, merged cells, formulas/cached values, hidden/title rows, and bounded scope.
- [ ] **Recipe validation:** YAML parses — also reject duplicate/unknown keys and preserve submitted plus immutable fully resolved forms.
- [ ] **Units:** Axis labels show units — also verify dimensional compatibility, conversion factors, derived units, offset units, and registry provenance.
- [ ] **Sampling:** Median interval is reported — also check per-group jitter, gaps, duplicates, direction, resets, and method-specific regularity.
- [ ] **Smoothing/baseline:** Output looks cleaner — also inspect edge masks, residual/baseline, feature distortion, group isolation, and sensitivity.
- [ ] **Missing data:** No NaNs remain — also retain imputation/exclusion masks, gap limits, effective `n`, and original missingness.
- [ ] **Metrics/statistics:** A table has values and p-values — also record stage, experimental unit, assumptions, pairing, multiplicity context, effect size, CI, and seed.
- [ ] **Plots:** Publication-style PNG/PDF exists — also verify plotted source data, units, gaps, exclusions, uncertainty meaning, backend/font metadata, and closed figures.
- [ ] **Provenance:** `manifest.json` exists — also trace every artifact to raw hash, resolved recipe, stage/columns, diagnostics, RNG, and environment.
- [ ] **Determinism:** Same-machine rerun matches — also test CLI/API parity, supported OSes, stochastic methods, stable ordering, and semantic tolerances.
- [ ] **Bundle:** Output directory exists — also verify atomic completion marker, declared artifact set, hashes, failure cleanup, and no source-path alias.
- [ ] **Plugin support:** Entry points load — also require explicit enablement, provenance, schema/unit/determinism contract, and failure isolation.
- [ ] **Documentation:** Quickstart works once — also execute tutorials and dirty-data examples in CI with expected diagnostics.

## Recovery Strategies

| Pitfall | Recovery Cost | Recovery Steps |
|---------|---------------|----------------|
| Parser/Excel reinterpretation | MEDIUM | Quarantine affected bundles; restore original byte hash; re-inspect tokens/workbook; make parser/sheet/formula policy explicit; rerun and semantic-diff all downstream artifacts |
| Wrong units or sampling assumption | HIGH | Identify all affected transforms/metrics/figures through lineage; correct roles/units/grid policy; rerun from raw bytes; invalidate prior scientific conclusions |
| Smoothing/baseline artifact | MEDIUM–HIGH | Reprocess from the last trustworthy stage; compare raw/processed/residual and parameter sensitivity; mark affected edges/features; regenerate dependent analyses |
| Hidden NaN omission/interpolation | MEDIUM | Reconstruct missing/exclusion masks from raw data; define per-step policy and gap limits; recalculate effective `n`, metrics, statistics, and plots |
| Raw/derived mutation or group leakage | HIGH | Do not patch the derived table; rebuild from raw under immutable stages, add boundary fixtures, and invalidate all untraceable artifacts |
| Mutable/default-drift recipe | HIGH | Recover submitted recipe if possible; pin old environment; derive and archive a complete resolved recipe; add a schema migration before rerunning |
| Nondeterministic stochastic result | MEDIUM | Capture environment and RNG contract; rerun with explicit generator/seed/resamples/batch; compare distributions or intervals, not only one point result |
| Incomplete provenance/partial bundle | HIGH | Mark bundle invalid; use remaining hashes/logs only as clues; rerun from known raw bytes and resolved recipe into an atomic bundle |
| Cross-platform numerical/render drift | LOW–MEDIUM | Classify logical, numeric, or render difference; compare with artifact-specific tolerance; capture changed dependency/backend/font facts; update baselines only after semantic checks |
| Unsafe recipe/plugin execution | HIGH | Stop execution, preserve evidence without reopening untrusted files, remove/disable plugin or recipe, rotate exposed credentials if relevant, and rerun in a clean environment |

## Pitfall-to-Phase Mapping

| Pitfall | Prevention Phase | Verification |
|---------|------------------|--------------|
| Parser defaults redefine data | Phase 1 | Dirty CSV/TSV golden fixtures assert tokens, dtype/unit contract, diagnostics, parser facts, and pre-parse SHA-256 |
| Excel treated as a table | Phase 1; Phase 5 OS matrix | Workbook fixtures cover named sheets, merged cells, formula caches, headers, links, and engine parity |
| Irregular/grouped sampling misuse | Phases 1–2 | Per-group interval/gap/order diagnostics; incompatible methods block; explicit resampling leaves a synthetic-point mask |
| Smoothing/baseline manufactures features | Phase 2 | Edge/impulse/peak/gap fixtures plus raw overlay, residual, convergence, distortion, and sensitivity evidence |
| NaN/non-finite denominator drift | Phases 1–3 | Every step/metric reports counts and policy; all-missing/inf/long-gap/paired-subset fixtures produce expected codes |
| Raw/derived/group leakage | Phase 2 | Raw fingerprint never changes; every output names a stage; grouped result equals concatenated per-group result |
| Mutable/default recipe | Phase 1; parity in Phase 4 | Duplicate/unknown keys fail; submitted and resolved hashes persist; attempted mutation fails; CLI/API resolved recipes match |
| Seed mistaken for determinism | Phases 3–5 | Repeat stochastic fixtures with recorded RNG; vary batch/worker intentionally; supported-platform differences stay within declared contract |
| Incomplete provenance/partial bundle | Phase 4 | Traverse every artifact to raw and resolved recipe; fault-injection at each write never produces a successful partial bundle |
| Wrong equality/render assumptions | Phases 4–5 | Exact structural and NaN-mask tests, unit-aware tolerances, semantic plot checks, and controlled cross-platform image smoke tests |
| Misleading plots/statistics | Phase 3 | Replicate/pseudoreplication fixtures; required `n`, stage, assumptions, effect/CI, gap/axis/uncertainty metadata, candidate terminology |
| Unsafe recipes/plugins/paths | Phases 1, 4, 5 | Malicious tags/aliases/duplicate keys/path traversal/symlink/resource-limit fixtures fail before execution; plugins require opt-in |

## Sources

### Parsing, Missing Data, and Excel

- [pandas `read_csv`](https://pandas.pydata.org/pandas-docs/stable/reference/api/pandas.read_csv.html) and [IO tools: NA values](https://pandas.pydata.org/pandas-docs/stable/user_guide/io.html#na-values) — dtype/converter behavior, parser controls, date formats, decimal/thousands separators, and the default NA vocabulary.
- [pandas `read_excel`](https://pandas.pydata.org/docs/reference/api/pandas.read_excel.html) — first-sheet default, sheet/range controls, dtype inference, merged-cell forward filling, engine selection, and NA parsing.
- [openpyxl `load_workbook`](https://openpyxl.readthedocs.io/en/stable/api/openpyxl.reader.excel.html#openpyxl.reader.excel.load_workbook) — `data_only` exposes either formulas or values stored the last time Excel read the sheet.
- [NumPy `nanmean`](https://numpy.org/doc/stable/reference/generated/numpy.nanmean.html) — all-NaN slices return NaN and raise a runtime warning.
- [pandas Copy-on-Write guide](https://pandas.pydata.org/docs/user_guide/copy_on_write.html) — historical view/copy side effects, chained assignment, and predictable isolation semantics.

### Units, Sampling, and Preprocessing

- [Pint NumPy support](https://pint.readthedocs.io/en/stable/user/numpy.html) — dimensional conversion/error behavior and array interoperability; unsupported functions should not silently strip units.
- [Pint contexts](https://pint.readthedocs.io/en/stable/user/contexts.html) — cross-dimensional conversions depend on explicit physical relationships and may be parameterized or redefine units.
- [SciPy `savgol_filter`](https://docs.scipy.org/doc/scipy/reference/generated/scipy.signal.savgol_filter.html) — window/polyorder constraints, sample spacing for derivatives, and explicit edge modes.
- [SciPy `filtfilt`](https://docs.scipy.org/doc/scipy/reference/generated/scipy.signal.filtfilt.html) — padding/edge controls, preference for second-order sections, and unavoidable edge transients.
- [SciPy `lombscargle`](https://docs.scipy.org/doc/scipy/reference/generated/scipy.signal.lombscargle.html) — a method designed for uneven temporal sampling, with explicit frequency, normalization, weighting, and offset semantics.
- [pybaselines parameter selection](https://pybaselines.readthedocs.io/en/latest/parameter_selection.html) and [algorithm families](https://pybaselines.readthedocs.io/en/latest/algorithms/index.html) — defaults should not be assumed to fit a dataset and algorithm/parameter suitability depends on signal shape.

### Statistics, Randomness, and Numerical Verification

- [SciPy `ttest_ind`](https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.ttest_ind.html) — equal-variance default, NaN policy, alternative, trimming, resampling, and degrees of freedom.
- [SciPy `pearsonr`](https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.pearsonr.html) and [`spearmanr`](https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.spearmanr.html) — relationship definition, distribution/sample-size caveats, and resampling options.
- [SciPy `bootstrap`](https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.bootstrap.html) and [`permutation_test`](https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.permutation_test.html) — resample count, pairing, batch/memory behavior, confidence method, and explicit RNG.
- [NumPy random compatibility policy](https://numpy.org/doc/2.0/reference/random/compatibility.html) — stream reproducibility depends on BitGenerator, seed, call sequence, build, environment, and machine.
- [NumPy `allclose`](https://numpy.org/doc/stable/reference/generated/numpy.allclose) — asymmetric formula, broadcasting, NaN behavior, and warning that default `atol` is inappropriate for very small magnitudes.

### Recipes, Security, Provenance, and Rendering

- [YAML 1.2.2 specification](https://yaml.org/spec/1.2.2/) — mappings are unordered and keys must be unique; implicit typing and aliases are part of the data model.
- [PyYAML documentation](https://pyyaml.org/wiki/PyYAMLDocumentation) — unrestricted `yaml.load` can construct arbitrary Python objects, while `safe_load` limits construction to standard tags.
- [PyPA plugin discovery guide](https://packaging.python.org/en/latest/guides/creating-and-discovering-plugins/) and [Python `importlib.metadata`](https://docs.python.org/3/library/importlib.metadata.html) — entry-point discovery and `.load()` import the registered plugin target.
- [W3C PROV-O Recommendation](https://www.w3.org/TR/prov-o/) — entities, activities, agents, and `used`/`wasGeneratedBy`/`wasDerivedFrom` relations for traceable derivation chains.
- [Matplotlib fonts guide](https://matplotlib.org/stable/users/explain/text/fonts.html) and [testing API](https://matplotlib.org/stable/api/testing_api.html) — font selection depends on environment/backend, FreeType affects glyph rendering, and image comparisons require tolerances.

### Synthesis Confidence

- **HIGH:** explicit ingestion, unit/sampling contracts, immutable stages, method-aware preprocessing, resolved recipes, effective sample counts, RNG records, atomic provenance, and artifact-specific equivalence follow directly from documented behavior and the project's reproducibility promise.
- **MEDIUM:** exact thresholds for irregularity warnings, file/resource limits, numeric tolerances, and display decimation must be calibrated on representative instrument exports and scientifically meaningful expected ranges.
- **MEDIUM/LOW until validated:** public plugin demand and which specialist baseline/change-point methods merit built-in support. Their trust contracts should be designed now, but the surface should not be frozen early.

---
*Pitfalls research for: LabRecipe*
*Researched: 2026-07-14*
