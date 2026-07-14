# Phase 2 Research: Scientific Transform Engine and Lineage

**Researched:** 2026-07-14
**Status:** Complete
**Confidence:** HIGH for stage isolation, grouping, SciPy guards, and evidence contracts; MEDIUM for eventual specialist baseline adapters, which are intentionally deferred

## Phase Objective

Phase 2 must make preprocessing part of the reproducible scientific protocol rather than a sequence of mutable pandas calls. The implementation needs one immutable named-stage engine, one central group/replicate partition policy, a small curated operation set, precondition diagnostics before numerical calls, and enough evidence for Phase 3 figures and Phase 4 provenance.

## Recommended Vertical Slice

```text
LoadedDataset + resolved ordered transform specs
  -> raw FrameSnapshot (owned copy + stable source row IDs)
  -> resolve typed operation descriptors
  -> for each step:
       validate input/output stage and columns
       partition by group + replicate
       validate per-partition scientific preconditions
       execute pure operation on independent copies
       reassemble under explicit ordering semantics
       create masks/evidence/diagnostics/TransformRecord
       derive new lineage_id
       publish new immutable snapshot to StageStore
  -> TransformRunResult(stages, records, diagnostics)
```

Do not turn this into a general DAG. Recipe order is the protocol; named input stages allow an operation to branch from a prior stage, but execution remains deterministic and sequential.

## Core Models

Use frozen typed records and copy boundaries:

- `FrameSnapshot`: stage name, lineage ID, owned dataframe, column metadata, stable row IDs, accumulated point masks, and accessors that return copies.
- `PointMask`: stable name (`missing`, `nonfinite`, `flagged`, `imputed`, `excluded`, `edge_affected`), affected column/group, and source-row ID tuple.
- `MethodEvidence`: JSON-safe named values/tables such as denominator summaries, baseline/residual summaries, sampling facts, window duration, filter coefficients, convergence, and sensitivity facts.
- `TransformRecord`: step ID, operation/provider/version, effective parameters, input/output stage/lineage, input/output columns and units, row/column counts and deltas, group counts, masks, evidence, and diagnostics.
- `TransformOutcome`: new group/frame data, metadata changes, masks, evidence, and diagnostics returned by an operation before the runner creates the snapshot/record.
- `StageStore`: insertion-ordered immutable stage mapping that rejects reserved/duplicate names and never removes prior snapshots.
- `TransformRunResult`: stage store, ordered records, aggregated diagnostics, and final stage.

Pandas `DataFrame` cannot be made deeply immutable by a frozen dataclass. Enforce ownership: deep-copy on snapshot creation, never expose the owned frame, pass operation copies, and return a copy from public/test accessors. Add contract tests that compare every input snapshot before and after success and failure.

## Deterministic Lineage

Derive lineage identifiers with domain-separated canonical JSON:

```json
{
  "domain": "labrecipe.stage-lineage.v1",
  "parent": "sha256:...",
  "step_id": "smooth_current",
  "operation": "smooth.savgol",
  "provider": "scipy",
  "provider_version": "...",
  "parameters": {},
  "input_stage": "converted",
  "output_stage": "smoothed",
  "input_columns": [],
  "output_columns": []
}
```

The raw lineage seed should use the source hash, resolved recipe hash/schema, parser facts, ordered column metadata, and a versioned domain label. It must exclude absolute paths, timestamps, object IDs, and pandas internal hashes. Stage lineage is a derivation identity, not a guarantee that dataframe serialization bytes are identical across dependency versions.

## Central Group/Replicate Execution

Group isolation is an engine responsibility, not an operation option. Build ordered keys from all declared `group` then `replicate` columns; represent missing keys with a private sentinel; preserve first-seen key order. Each operation receives one independent partition plus explicit group context.

For row-preserving operations, write results back by stable source-row identity so interleaved group order does not change. For explicit sort/drop/crop/deduplicate, concatenate result partitions in first-seen group order, retain source-row IDs, and record `ordering_policy`, removed IDs, and row deltas. Tests must show that grouped execution equals executing each partition separately and never uses a neighboring group's endpoint/window/reference.

## Operation Parameter and Result Contract

Every built-in has a frozen Pydantic parameter model with `extra="forbid"` and a registry descriptor that records:

- stable operation name and API version;
- provider and provider version lookup;
- input/output column rules and unit behavior;
- group behavior and row semantics (`preserve`, `filter`, or `reorder`);
- regular-grid, monotonicity, uniqueness, finite-data, and minimum-length preconditions;
- callable returning a `TransformOutcome` without writes.

Unexpected provider exceptions become `TransformError` diagnostics tied to the step/group while preserving `__cause__`. Preconditions and expected data failures become stable diagnostic codes and do not create the output stage.

## Missing and Structural Operations

### `missing.handle`

Parameters should include columns, policy (`error|flag|drop|interpolate`), whether infinity counts as non-finite, axis for interpolation, interpolation method fixed to linear in v1, `max_gap_samples`, optional `max_gap_axis`, and `limit_area="inside"`. Interpolate independently per group over an increasing unique axis. Never extrapolate endpoints or bridge a gap above either limit. Record original missing/non-finite, imputed, rejected-gap, and removed source-row IDs plus before/after counts.

### Explicit structural operations

- `select.crop`: axis with optional inclusive minimum/maximum and optional retained columns; report removed source rows/columns.
- `sort.stable`: explicit key columns and ascending flags; use stable mergesort and record before/after order IDs.
- `duplicates.handle`: explicit subset and `error|flag|drop_first|drop_last`; never aggregate silently.
- `column.rename`: explicit collision-free mapping that updates column metadata and downstream symbolic references.
- `unit.convert`: input/output column, declared source unit, target unit, and no overwrite by default; validate Pint dimensionality and record conversion scale/offset plus original/target unit.

## Smoothing, Detrending, and Filtering

### Rolling

Support mean and median only. Resolve `window_samples`, `center`, `min_periods`, `edge_policy` (`partial|nan`), and `nan_policy`. Record window samples and physical duration from each group's median interval, plus edge-affected source rows. A rolling window must reset at every group/replicate boundary.

### Savitzky-Golay

Use `scipy.signal.savgol_filter` with explicit odd `window_length`, `polyorder`, `delta`/sampling interval, and mode. Enforce `polyorder < window_length`, group length, finite values, increasing unique regular axis when sampling is used, and no implicit dtype/NaN policy. Record SciPy version, effective window duration, and half-window edge mask.

### Detrend and filter

Use `scipy.signal.detrend` for constant or linear detrending. For filters, keep one transparent Butterworth SOS adapter using `scipy.signal.butter(output="sos", fs=...)` and `sosfilt` for causal or `sosfiltfilt` for zero-phase execution. Require filter kind, order, cutoff(s), sampling frequency, phase, pad type/length, and NaN policy. Validate actual group sampling against declared `fs`, monotonic unique axis, Nyquist, cutoff ordering, minimum group/padding length, and finite values. Store SOS coefficients and edge-affected rows as method evidence.

Do not silently infer sampling frequency from the axis. The user declares it; the engine compares it with inspected group facts under an explicit tolerance.

## Normalization and Baseline

- `normalize.reference`: divide by an explicit finite scalar or matching reference column; record denominator min/max/count and reject zero/non-finite values.
- `normalize.range`: group-local min-max scaling with explicit output bounds; record observed min/max and denominator; constant groups fail.
- `baseline.polynomial`: explicit axis, signal, degree, baseline output column, corrected output column, and optional explicit fit ranges; use NumPy least squares/polyfit and record coefficients, condition/residual facts, fit count, provider version, and failure diagnostics.
- `baseline.rolling_quantile`: explicit odd window, quantile, centering, and edge policy; emit both baseline and corrected columns and record edge masks/residual summaries.

The baseline is evidence, not an invisible intermediate. Neither method may choose degree/window/quantile/fit range automatically. Phase 3 can render raw/baseline/corrected comparisons from the recorded stage and masks.

## Validation Architecture

### Test Layers

1. **Contract:** snapshot copy isolation, stage-name uniqueness, deterministic lineage, descriptor parameter strictness, transform failure atomicity.
2. **Grouping:** interleaved groups, missing group keys, replicate resets, short groups, and separate-versus-grouped equivalence.
3. **Operation unit tests:** tiny arrays with analytic expectations and explicit mask/count/unit assertions.
4. **Scientific edge fixtures:** impulses, steps, edge peaks, irregular/gapped axes, descending sweeps, duplicate axes, all-missing/constant/short groups, zero denominators, and positive/negative baselines.
5. **Integration:** one full recipe executes into named in-memory stages with exact lineage/reference/evidence records while raw and prior stages remain unchanged.

### Commands

```bash
.venv/bin/python -m pytest tests/test_transform_contract.py tests/test_transform_runner.py -q
.venv/bin/python -m pytest tests/test_missing_transforms.py tests/test_structural_transforms.py tests/test_unit_transform.py -q
.venv/bin/python -m pytest tests/test_smoothing_transforms.py tests/test_signal_transforms.py -q
.venv/bin/python -m pytest tests/test_normalize_baseline.py tests/test_transform_api.py -q
.venv/bin/python -m pytest -q
```

### Requirement-to-Test Map

| Requirement | Primary automated proof |
|-------------|-------------------------|
| TRN-01 | snapshot/stage mutation, alias, duplicate-name, and failure-atomicity contract tests |
| TRN-02 | NaN/inf policy and bounded group-local interpolation fixtures with source-row masks/counts |
| TRN-03 | crop/select/stable-sort/deduplicate/rename value, ordering, and row/column delta tests |
| TRN-04 | compatible scale/offset conversion, unit metadata, source/target evidence, and incompatibility tests |
| TRN-05 | rolling/Savitzky-Golay analytic and impulse/edge/short-group tests |
| TRN-06 | detrend/filter regularity, Nyquist, phase, padding, NaN, and group isolation tests |
| TRN-07 | reference/range zero-denominator and polynomial/rolling-quantile baseline/residual tests |
| TRN-08 | per-step provider/parameters/columns/counts/masks/diagnostics/lineage and grouped-equivalence assertions |

### Feedback Sampling

- After each task: run the focused test files listed in its plan.
- After each wave: run `.venv/bin/python -m pytest -q`.
- Before Phase 2 verification: run the full suite, `python -m build`, an installed-wheel transform smoke test, and `git diff --check`.
- No manual verification is required; numerical methods use analytic/reference arrays and tolerance-aware assertions while stage/mask/metadata structure is exact.

## Planning Implications

Use four plans in three waves:

1. Stage snapshots, deterministic lineage, central grouping, transform contracts, runner, and registry extensions.
2. Missing/non-finite, crop/select/sort/deduplicate/rename, and unit conversion operations.
3. Rolling/Savitzky-Golay smoothing plus detrend/Butterworth SOS filtering. Plans 2 and 3 may run in parallel after Plan 1 because they modify disjoint files.
4. Reference/range normalization, polynomial/rolling-quantile baselines, built-in registration, public in-memory facade, and full-recipe integration proof.

## Sources

- `.planning/research/ARCHITECTURE.md`
- `.planning/research/FEATURES.md`
- `.planning/research/PITFALLS.md`
- `.planning/research/STACK.md`
- `.planning/REQUIREMENTS.md`
- Phase 1 context and plans in `.planning/phases/01-package-recipe-and-input-contract/`
- SciPy signal, NumPy polynomial/linear algebra, pandas rolling/grouping, and Pint contracts already cited in the project research.

---
*Phase 2 research complete: 2026-07-14*
