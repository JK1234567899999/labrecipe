---
phase: 04-deterministic-evidence-bundle-and-user-surfaces
verified: 2026-07-14T11:30:52Z
status: passed
score: 5/5 must-haves verified
---

# Phase 4: Deterministic Evidence Bundle and User Surfaces Verification Report

**Phase Goal:** Give Python and CLI users equivalent workflows that atomically publish a complete, deterministic, and traceable evidence bundle.  
**Verified:** 2026-07-14T11:30:52Z  
**Status:** passed

## Goal Achievement

| # | Observable truth | Status | Independent evidence |
|---|---|---|---|
| 1 | Python and CLI execute CSV/TSV or one explicitly bounded named-sheet XLSX source through the same engine and defaults. | ✓ VERIFIED | Shared-engine boundary tests and CSV plus bounded-XLSX API/CLI parity tests pass; XLSX tests independently cover same-byte hashing, provider availability, closed selectors, formulas, merged cells, hidden content, malformed archives, and declared limits. |
| 2 | A successful run publishes the complete evidence bundle and every scientific artifact remains traceable to raw input, resolved recipe, named stage, columns, units, exclusions, diagnostics, and producing step. | ✓ VERIFIED | Exact-inventory bundle tests, manifest graph validation, byte/hash checks, corruption probes, and the complete-engine run test pass for recipes, stages, schemas, metrics, tables, PNG/SVG/PDF figures, quality/diagnostics reports, and manifest. |
| 3 | Repeated execution uses operation-scoped RNG evidence, canonical JSON/CSV, exact structure/mask/unit checks, declared numerical tolerances, and deterministic same-environment figure bytes. | ✓ VERIFIED | Canonical serialization goldens, non-finite/path rejection, schema/mask/unit/order/shape probes, tolerance failure probes, PCG64 domain-separation tests, global-RNG isolation tests, and byte-identical same-environment render tests pass. |
| 4 | Outputs become visible only after private same-parent staging, exact inventory and closed-byte hash validation, manifest-last creation, and atomic no-replace publication; failures never leave a success target or overwrite an existing one. | ✓ VERIFIED | Artifact-store tests cover manifest-last order, post-write/hash mismatch, unsafe paths/symlink parents, pre-existing and racing targets, injected faults at every publication boundary, staging cleanup, and unchanged sentinels; normal macOS publication also passed in API, CLI, and installed-wheel runs. |
| 5 | Python and CLI expose validate, inspect, plan/explain, and run semantics with dry no-write modes, typed diagnostics, and stable CLI success/configuration/data/publication status classes. | ✓ VERIFIED | Public mode-boundary tests prove validate/plan do not read source, inspect does not execute science, analyze does not publish, and run publishes once; CLI help/dry-mode/output tests and injected failures prove exits 0/2/3/4 without expected-error tracebacks. |

**Score:** 5/5 observable truths verified

## Automated Evidence

| Check | Result |
|---|---|
| `MPLCONFIGDIR=/tmp/labrecipe-mpl-phase4 .venv/bin/python -m pytest -q -W error` | ✓ 326 passed in 13.12 s |
| `.venv/bin/python -m ruff check .` | ✓ all checks passed |
| `.venv/bin/python -m build --no-isolation` | ✓ sdist and wheel built |
| `git diff --check` | ✓ passed |
| Phase-4-focused Excel/serialization/RNG/provenance/bundle/store/engine/CLI/parity selection | ✓ 81 passed in 2.82 s |
| Independent installed-wheel entry-point probe | ✓ wheel installed with `--no-deps` outside the checkout; `labrecipe --help`, `validate`, `inspect`, and CSV `run` completed through the generated console script |

## Focused Probe Evidence

| Probe | Result |
|---|---|
| Bounded XLSX | The adapter fingerprints one immutable byte value before independent parser views, requires one sheet and closed A1 range, enforces compressed/member/uncompressed/sheet/row/column/cell bounds, safely parses OOXML metadata, never evaluates formulas, rejects or uses explicit caches, never propagates merged anchors, and reports hidden sheets/rows/columns and truncation. |
| XLSX optional provider | Validation/planning report the `excel` extra boundary before source access when the provider is unavailable; package metadata and installed-provider facts are retained when present. |
| Canonical serialization | JSON is sorted strict UTF-8 with terminal LF and rejects NaN/infinity, private/escaping paths, naive datetimes, and unsupported values; CSV preserves declared row/column order with fixed newline, missing-value, quote, and float policies. |
| Logical equivalence | Exact shape, column order, schema, source-row identity, group/replicate labels, units, and separate NaN/+Inf/-Inf masks are required before reference-oriented per-column tolerances; broadcasting and missing tolerance policies fail explicitly. |
| Controlled randomness | Each stochastic operation derives an independent PCG64 stream from canonical run seed, category, and stable operation ID; algorithm/provider/version, derived entropy, resample count, and batch count are planned and copied unchanged into step provenance. Global NumPy state cannot perturb results. |
| Manifest identity and privacy | The manifest inventories only non-manifest artifacts, binds raw/resolved hashes and ordered providers into run identity, records parser/environment/plan/steps/artifacts/diagnostics, validates every stage/column/unit lineage edge, re-hashes final payloads, and rejects home-path or username leakage. |
| Complete bundle | Exact ordered inventory includes submitted and resolved recipes, selected stage CSV plus schema/masks, metrics CSV/JSON, analysis tables, all configured figure formats with renderer/evidence, quality Markdown, diagnostics JSON, and final manifest. Planned versus actual stages, analyses, figures, formats, lineage, and tolerance policies are checked. |
| Atomic publication | The artifact store creates a mode-0700 sibling staging directory, creates files exclusively without following symlinks, flushes and fsyncs each file, re-reads hashes/sizes, validates inventory, writes and re-validates `manifest.json` last, then uses an OS no-replace directory primitive. Any pre-publish failure removes staging. |
| Unified modes | `EngineRequest.mode` is the sole orchestration switch: validate and plan are source-free, inspect loads/validates only, analyze returns in-memory science, and run preflights then publishes the assembled result. Public facade and Click commands route into this engine. |
| Deterministic rendering | Repeated in-memory analysis around unrelated global NumPy activity produced byte-identical PNG/SVG/PDF assets and identical renderer facts in the same environment. Rendered-byte identity is correctly treated as environment-specific, while scientific structure/equivalence is explicit. |
| Python/CLI parity | CSV and bounded-XLSX runs have identical run identity, resolved plan, source/parser facts, provenance steps, artifact inventory/metadata/hashes, diagnostics, and environment; only the observation timestamp may differ. |
| CLI status contract | Successful commands exit 0; Click/configuration and recipe/registry errors exit 2; source/data/transform/analysis errors exit 3; rendering/serialization/inventory/publication errors exit 4. Expected failures emit structured diagnostics without tracebacks. |

## Requirements Coverage

| Requirement | Status | Evidence |
|---|---|---|
| ING-02 | ✓ SATISFIED | `data/excel.py` implements the optional bounded named-sheet/range XLSX adapter with byte-faithful hashing, hard resource limits, safe OOXML preflight, explicit formula/merged policies, and hidden/truncation diagnostics; Excel source and API/CLI parity tests pass. |
| EVD-01 | ✓ SATISFIED | `bundle.py:assemble_bundle` constructs the complete deterministic non-manifest inventory for derived data, schemas, metrics, tables, figures, quality, recipes, and diagnostics; `artifacts.py:publish_bundle` adds the validated final manifest. |
| EVD-02 | ✓ SATISFIED | `provenance.py:build_manifest` records raw/submitted/resolved hashes, LabRecipe/provider/platform/parser facts, resolved operations/effective parameters, lineage, warnings/diagnostics, artifact sizes and hashes, and completion status. |
| EVD-03 | ✓ SATISFIED | `StageReference`, `ArtifactSpec`, bundle assembly, and `validate_manifest` require metrics/tables/figures to trace through exact raw hash, resolved recipe hash, named stage lineage, source columns, units, and producing analysis/figure step. |
| EVD-04 | ✓ SATISFIED | `randomness.py:derive_operation_rng` and immutable operation/step records retain algorithm, BitGenerator, provider/version, run seed, derived operation entropy, resample count, and batch count; stochastic execution tests prove scoped repeatability. |
| EVD-05 | ✓ SATISFIED | `serialization.py` provides canonical strict JSON/CSV, ordered diagnostics, exact schema/row/group/replicate/unit/non-finite-mask evidence, and a no-broadcast equivalence validator using declared per-column tolerances. |
| EVD-06 | ✓ SATISFIED | `artifacts.py` validates a nonexistent normalized target, writes only to private same-parent staging, hashes closed bytes, creates manifest last, validates the final inventory, and publishes via atomic OS no-replace primitives with cleanup on failure. |
| API-01 | ✓ SATISFIED | `engine.py:execute` is the shared orchestration engine used by the Python facade and Click adapter; CSV and XLSX parity tests prove identical defaults, science inventory, and provenance. |
| API-02 | ✓ SATISFIED | Python exposes validate/inspect/plan/explain/run (plus explicit in-memory analyze), while Click exposes validate/inspect/plan/explain/run; mode-boundary and dry-mode tests prove validation/planning/explanation do not create scientific artifacts. |
| API-03 | ✓ SATISFIED | Domain exception classes carry structured diagnostics; `cli.py` maps configuration/recipe, data/science, and output/publication failures to stable exits 2, 3, and 4, with success 0 and no expected-error tracebacks. |

**Coverage:** 10/10 Phase 4 requirements satisfied

## Artifact and Wiring Verification

All four Phase 4 plans, summaries, validation map, implementation modules, focused tests, and built distributions exist and are substantive. Critical links were verified directly:

- immutable source bytes → raw SHA-256 and parser facts → named raw stage;
- resolved plan → domain-separated operation context → analysis/figure execution → step provenance;
- immutable stage/analysis/figure results → canonical bundle assembly → exact artifact specifications;
- artifact specifications and closed bytes → manifest trace/hash validation → manifest-last staging inventory;
- validated staging directory → OS atomic no-replace publication → complete `RunResult`;
- Python facade and generated wheel console entry point → one mode-aware engine → equivalent CSV/XLSX evidence.

## Remaining Gaps

None for the Phase 4 goal, ING-02, EVD-01..06, or API-01..03.

## Human Verification Required

None. Cross-platform image-byte identity is intentionally outside the scientific equivalence contract; same-environment rendered bytes, renderer facts, semantic structure, numeric tolerances, and provenance were verified automatically.

## Verification Metadata

**Approach:** Goal-backward verification against ROADMAP Phase 4, REQUIREMENTS, Plans/Summaries 04-01..04, validation map, actual implementation/tests, full warning-free suite, lint/build, 81 focused tests, and an installed-wheel entry-point probe outside the checkout.  
**Verifier changes:** This report only; no implementation or test files were modified and no commit was created.  
**Verifier:** independent Phase 4 implementation verification agent.

---
*Verified: 2026-07-14T11:30:52Z*
