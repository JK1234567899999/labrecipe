# Phase 4 Research: Deterministic Evidence Bundle and User Surfaces

**Researched:** 2026-07-14
**Status:** Complete
**Confidence:** HIGH for one-engine, serialization, manifest, atomic-publication, CLI/API, and bounded `.xlsx` architecture

## Phase Objective

Phase 4 converts the trusted in-memory scientific result into a portable evidence object without creating a second execution path. The key separation is: the engine decides what happened, serializers produce stable bytes, the provenance builder proves derivation, and one artifact store owns all filesystem state and publication.

## Recommended Execution Shape

```text
EngineRequest(mode, recipe, output?)
  -> load + strict resolve + plan
  -> [validate: return plan facts]
  -> [inspect: fingerprint/load/inspect, return typed facts]
  -> [run: execute_science -> ScientificRunResult]
  -> deterministic serializers + expected ArtifactSpecs
  -> provenance/traceability validation
  -> same-parent staging store
  -> write/close/hash all non-manifest artifacts
  -> build and validate manifest from final records
  -> write manifest last
  -> atomic rename to nonexistent target
  -> RunResult

Python facade ----┐
                  ├── same EngineRequest and engine
Click CLI --------┘
```

Neither CLI nor artifact code may recalculate scientific values, apply defaults, or select stages independently.

## Bounded `.xlsx` Adapter

Use the existing raw-byte source boundary. Add an `XlsxSourceSpec` discriminated by `format: xlsx` with a required safe sheet name and closed A1 `range`. Include explicit `header_row` relative to the selected range, `formula_policy: error|cached_value`, `merged_cell_policy: error|blank`, and fixed engine `openpyxl`.

Before workbook construction:

- enforce a compressed-byte limit on the already fingerprinted source;
- inspect the ZIP central directory and reject encryption, excessive member count, excessive total uncompressed bytes, or invalid archive structure;
- check `openpyxl` and `defusedxml` availability/version before source access;
- reject `.xls`, `.xlsm`, numeric sheet selectors, multiple/open-ended ranges, and range dimensions above configured row/column/cell limits.

Load from independent `BytesIO` views of the same fingerprinted bytes with `read_only=True`, `keep_links=False`. Inspect formulas using `data_only=False`; when `cached_value` is selected, load a second data-only view and pair cells by coordinate. Reject missing cached values. Report formula coordinates/count, merged intersections, sheet visibility, hidden selected rows/columns, workbook/sheet dimensions, and selected bounds. Never evaluate formulas or fill merged cells. Return ordinary `LoadedDataset` and exact workbook parser facts so all downstream processing is source-format agnostic.

## Stable Serialization

Define serializers as pure functions from typed values to bytes:

- **Canonical JSON:** UTF-8, trailing LF, sorted keys, compact separators, no NaN/Infinity, normalized datetimes/paths, stable enum/model conversion.
- **Canonical CSV:** UTF-8, LF, fixed columns and rows, no index, `na_rep="NaN"`, `float_format="%.17g"`, deterministic quoting/escaping, no locale dependence.
- **Stage metadata:** canonical JSON beside each stage table containing ordered columns, dtypes, units, source-row IDs, group labels, and exact NaN/non-finite masks.
- **Readable Markdown:** generated from already-normalized structured diagnostics/results in deterministic section and record order.
- **Figures:** preserve Phase 3 bytes unchanged; record hash plus renderer/backend/Matplotlib/FreeType/format/DPI/spec/plot-data evidence. Do not treat raster/PDF byte identity as cross-platform scientific equality.

Each numeric table artifact has an `EquivalencePolicy`: exact schema/order/shape/units/NaN masks plus explicit per-column `rtol` and `atol`. Validate shapes before numeric comparison and prohibit broadcasting. These policies are manifest facts and prepare v2 verification without implementing it here.

## Operation-Scoped Randomness

Add a package-owned `RandomnessContext` even if current built-ins are deterministic. Given a required run seed for stochastic operations, derive child entropy from canonical domain-separated JSON containing `labrecipe.operation-seed.v1`, run seed, operation kind, and stable ID, hashed with SHA-256. Initialize `numpy.random.PCG64`/`Generator` from the derived integer and pass it through controlled operation context. Record derivation algorithm, BitGenerator, derived entropy, operation ID, method/provider version, and operation-declared resample/batch facts. Contract tests use a fake stochastic operation and assert repeatability, independence between IDs, and no effect from global NumPy RNG state.

## Artifact and Manifest Models

Use frozen `ArtifactSpec` before writing and `ArtifactRecord` after hashing. A record requires kind, safe relative POSIX path, media type, byte size, SHA-256, generator step/ID, source stage/lineage/columns where scientific, and equivalence policy/reference.

Recommended exact bundle:

```text
recipe.source.yaml
recipe.resolved.json
data/stages/<stage-id>.csv
data/stages/<stage-id>.schema.json
tables/metrics.csv
tables/metrics.json
tables/<analysis-id>--<table-id>.csv
figures/<figure-id>.<png|svg|pdf>
reports/quality.md
reports/diagnostics.json
manifest.json
```

The manifest includes:

- version/status and deterministic `run_id` from raw hash, resolved recipe hash, LabRecipe version, and resolved provider versions;
- source, parser/workbook, submitted/resolved recipe, environment/provider, and platform facts without private absolute paths;
- resolved plan plus every transform/analysis/figure step's effective parameters, stage/lineage, columns/units, row counts, masks/exclusions, diagnostics, and RNG record;
- every non-manifest artifact record and its exact trace from raw input and resolved recipe;
- per-artifact equivalence contract and renderer-specific evidence.

Validate path uniqueness, expected-versus-actual inventory, SHA-256/size, safe relative paths, all trace links, stable ordering, and `status="complete"` before publication. Avoid manifest self-hash recursion; hash `manifest.json` only into returned `RunResult` after its bytes exist.

## Atomic Artifact Store

The target must not exist. Reject source/target same-file aliases, target ancestors/descendants that overlap inputs, unsafe IDs, absolute paths, `..`, path separators in IDs, symlink components, and collisions under case normalization where supported.

Create a private staging sibling on the same filesystem. Write with exclusive creation, flush/close before hashing, and never allow scientific components to choose paths. After inventory and manifest validation, atomically rename staging to target; do not emulate atomicity by copying. Cleanup staging on every exception. Failure injection should cover serialization, artifact write, hash mismatch, manifest validation, manifest write, and rename, asserting no target and no orphan staging directory. An existing target always raises `OutputExistsError` and is byte-for-byte unchanged.

## Shared Engine, API, and Click CLI

Create an `EngineRequest`/`ExecutionMode` boundary. `validate` and `plan` stop before source access; `inspect` reads/inspects but never writes; `run` executes science and publishes. Existing facade functions should delegate to this engine, and `run_recipe` should be the only public call that accepts an output target.

Click commands are thin:

```text
labrecipe validate RECIPE [--format text|json]
labrecipe inspect RECIPE [--format text|json]
labrecipe plan RECIPE [--format text|json]
labrecipe explain RECIPE [--format text|json]   # exact alias of plan
labrecipe run RECIPE --output DIRECTORY [--format text|json]
```

Use `click>=8.4` and `[project.scripts] labrecipe = "labrecipe.cli:main"`. Commands do not prompt and JSON output is canonical enough for parity assertions. Map typed errors: `2` usage/recipe/registry, `3` source/data/transform/analysis, `4` render/serialization/artifact. Non-promoted warnings remain exit 0. Let Python retain typed exceptions and structured diagnostics.

Parity tests run the same fixture through API and `CliRunner` into distinct targets. Compare resolved recipe and plan, deterministic run ID, all scientific artifact paths/hashes, diagnostics, stage/analysis/figure references, and defaults. UTC execution observations may differ, but no surface-specific fact may alter scientific bytes or identity.

## Validation Architecture

1. **Excel component:** clean/formula/merged/hidden/missing-cache/oversize/encrypted/bad-range workbooks, exact hash/parser facts, missing extra.
2. **Serialization/RNG unit:** golden JSON/CSV/newlines/float/NaN masks, per-artifact tolerances, derived RNG isolation.
3. **Provenance contract:** complete inventory and raw→stage→metric/figure trace graph; deliberate broken links rejected.
4. **Artifact fault tests:** every boundary, existing target, symlink/traversal/collision, rename failure, cleanup.
5. **API/CLI parity:** all four operations, dry-run no-write, exit-code classes, same run identity and scientific artifact hashes.
6. **Distribution:** wheel entry point and `excel` extra smoke test.

## Planning Implications

Use four plans:

1. Bounded `.xlsx` source adapter and optional-extra contract.
2. Stable serializers, equivalence/RNG records, artifact/manifest/provenance models and builders.
3. Artifact inventory, single-writer staging store, validation, hashing, cleanup, and atomic publication.
4. One mode-aware engine, Python facade, Click CLI, exit codes, and end-to-end API/CLI parity.

Plans 1 and 2 may execute in parallel; Plan 3 depends on Plan 2 and Phase 3 results, while Plan 4 depends on all prior Phase 4 plans.

## Sources

- `.planning/research/ARCHITECTURE.md`
- `.planning/research/FEATURES.md`
- `.planning/research/PITFALLS.md`
- `.planning/research/STACK.md`
- `.planning/REQUIREMENTS.md`
- Phase 1-3 plans and contracts under `.planning/phases/`

---
*Phase 4 research complete: 2026-07-14*
