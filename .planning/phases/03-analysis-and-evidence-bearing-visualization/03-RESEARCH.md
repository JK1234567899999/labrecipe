# Phase 3 Research: Analysis and Evidence-Bearing Visualization

**Researched:** 2026-07-14
**Status:** Complete
**Confidence:** HIGH for the result contracts and core methods; MEDIUM for thresholds that real instrument datasets may later calibrate

## Phase Objective

Phase 3 must turn named Phase 2 snapshots into results that remain scientifically interpretable without consulting hidden runtime state. The narrow implementation is a typed analysis layer plus an in-memory Matplotlib renderer. Analyses perform scientific calculations and return serializable records/tables; renderers only visualize declared data and evidence. Neither layer writes final output files.

## Dependency Contract

Consume `FrameSnapshot`, `PointMask`, `TransformRecord`, `StageStore`, and `TransformRunResult` from `src/labrecipe/transforms/models.py`. A runner resolves `analysis.source_stage` against the store, obtains an isolated dataframe copy, and records the selected snapshot lineage. Masks retain source-row IDs so exclusions and imputation remain traceable even after structural transforms. Grouping must reuse Phase 2's central grouping policy and first-seen deterministic group order.

## Recommended Package Shape

```text
src/labrecipe/
  analyses/
    models.py      # MetricRecord, AnalysisResult, AnalysisRunResult
    common.py      # finite/exclusion/group/unit helpers
    summary.py     # summaries, area, gradient
    eda.py         # distributions, scatter, Pearson/Spearman
    candidates.py  # robust outlier and single-split change candidate
    runner.py      # named-stage execution only
    builtins.py    # deterministic registry descriptors
  visualization/
    models.py      # FigureSpec, PlotEvidence, RenderedFigure
    renderer.py    # object-oriented Matplotlib, in-memory bytes
    builtins.py
  resources/labrecipe.mplstyle
```

## Scientific Result Contract

Use frozen, JSON-safe records. At minimum every scalar/table result carries `analysis_id`, `method`, `source_stage`, `source_lineage_id`, `columns`, `units`, group/replicate keys, `missing_policy`, `exclusion_policy`, `effective_n`, `experimental_unit`, `aggregation`, `assumptions`, and `diagnostic_codes`. Stable row ordering is recipe order, then first-seen group/replicate order, then requested metric order.

Summary behavior:

- count; min/max/range; mean/median; sample standard deviation; median absolute deviation; explicit quantiles; extrema with axis locations;
- trapezoidal area only for numeric, finite, monotonic, unique axes, with signal×axis units;
- gradient values and gradient summaries using the explicit axis, with signal/axis units;
- explicit missing policy (`error` or `exclude`) and exact excluded source-row IDs/counts;
- replicate-aware mode first summarizes within each replicate, then aggregates those replicate values. It records both row count and experimental-unit count.

## EDA and Candidate Methods

Distribution tables record resolved bin edges, bin counts, unit, exclusions, and effective `n`. Scatter tables preserve paired source-row IDs. Pearson and Spearman use explicit variable pairs and report coefficient, p-value, alternative, pairwise exclusion rule, constant/too-small diagnostics, sample count, number of requested comparisons, and correction context (`none` is explicit).

Use two transparent candidate algorithms:

1. **Robust outlier:** `score = 0.67448975 * (x - median) / MAD`; candidate when `abs(score) >= threshold`. Threshold, center, MAD, score, source-row ID, and group are retained. Zero MAD blocks scoring with a diagnostic.
2. **Single robust change candidate:** for every valid split `k`, compute `sqrt(n_left*n_right/n) * abs(median(left)-median(right)) / (1.4826*MAD(full))`; retain the score curve and at most the highest-scoring split per group when above the explicit threshold. Record axis position, minimum segment size, threshold, and flags at threshold multipliers 0.8, 1.0, and 1.2. The result type and readable text use `candidate_not_conclusion`; they never assert a transition, cause, or regime.

Both methods run within group/replicate boundaries, require a declared missing policy, and fail or diagnose too-short, all-missing, constant, non-monotonic-axis, or non-finite inputs as applicable.

## Renderer Contract

Use Matplotlib's object-oriented API under `matplotlib.rc_context`, the Agg backend for tests, explicit `Figure(figsize=..., dpi=...)`, and `BytesIO`. Always include PNG; allow requested SVG and PDF. Close each figure in `finally` and restore global `rcParams`.

The resolved `FigureSpec` names kind (`trace_overlay`, `distribution`, or `scatter`), source stages, columns, grouping, dimensions, DPI, formats, labels, limits, and package style. `PlotEvidence` records source lineage/columns/units, input and plotted sample counts, exclusion and mask counts, relevant diagnostic codes, canonical resolved spec, and plot-data references. Raw/processed overlays share x limits and expose missing/imputed/excluded/edge-affected markers plus acquisition-gap spans; the renderer must not connect across excluded gaps as though observations existed.

Rendered bytes are evidence for one environment, not the scientific equality definition. Tests should assert magic bytes, parseable SVG/PDF, Matplotlib artist/layer counts, exact plot-data arrays/source-row IDs, canonical spec, unit labels, metadata, closed figures, and unchanged global rc state.

## Failure and Diagnostic Policy

- Unknown stage/column, dimensionally invalid metric, invalid pair, bad limits/format, or unsupported figure kind fails before numerical work with a location-specific diagnostic.
- Missing/constant/short data produce stable aggregate codes; no per-row warning flood.
- Analysis never mutates snapshots, masks, or transform records.
- No renderer computes an undisclosed scientific metric or filters points beyond the resolved figure/mask policy.
- No API in this phase writes final scientific files; publication stays behind Phase 4's artifact store.

## Validation Architecture

### Test Layers

1. **Unit:** frozen result models, dimensional unit derivation, exclusion accounting, grouping, robust-score formulas, and change-score sensitivity.
2. **Component:** summary/EDA/candidate operations over known synthetic arrays and grouped/replicate fixtures.
3. **Semantic figure:** plot specification, plot-data references, units, masks, gap layers, artist structure, and format bytes.
4. **Integration:** a recipe executes through `transform_source` into named-stage analysis/render results with no input/stage mutation and no output writes.
5. **Regression:** full suite protects Phase 1/2 ingestion, masks, group isolation, and lineage.

### Requirement-to-Test Map

| Requirement | Primary automated proof |
|-------------|-------------------------|
| ANL-01 | exact known summary/area/gradient results by signal/group/replicate and unit |
| ANL-02 | required provenance, policies, effective `n`, exclusions, and experimental-unit fields |
| ANL-03 | selected distribution/scatter/Pearson/Spearman fixtures with pairwise `n` and multiplicity context |
| ANL-04 | injected outlier/step fixtures plus constant/short controls and candidate-only terminology |
| VIZ-01 | resolved figure controls and PNG/SVG/PDF byte/structure tests |
| VIZ-02 | raw/processed shared-axis layer and exact missing/imputed/excluded/edge/gap evidence tests |
| VIZ-03 | axis-unit, sample/exclusion, diagnostic, canonical spec, and plot-data-reference assertions |

### Commands

```bash
.venv/bin/python -m pytest tests/test_analysis_models.py tests/test_summary_analysis.py -q
.venv/bin/python -m pytest tests/test_eda_analysis.py tests/test_candidate_analysis.py -q
.venv/bin/python -m pytest tests/test_visualization.py tests/test_scientific_api.py -q
.venv/bin/python -m pytest -q
```

## Planning Implications

Use three dependent plans:

1. Typed result/runner contracts and dimensionally valid group/replicate summaries.
2. Selected distributions, scatter/correlation, robust outlier, and conservative change candidates.
3. Evidence-bearing in-memory Matplotlib rendering plus the integrated public scientific facade.

## Sources

- `.planning/research/ARCHITECTURE.md`
- `.planning/research/FEATURES.md`
- `.planning/research/PITFALLS.md`
- `.planning/research/STACK.md`
- Official SciPy, NumPy, Matplotlib, and Pint references linked from those research files.

---
*Phase 3 research complete: 2026-07-14*
