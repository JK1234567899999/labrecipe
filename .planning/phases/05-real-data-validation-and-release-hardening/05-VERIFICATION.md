---
phase: 05-real-data-validation-and-release-hardening
verified: 2026-07-14T12:28:49Z
status: passed
score: 4/4 must-haves verified
---

# Phase 5: Real-Data Validation and Release Hardening Verification Report

**Phase Goal:** Validate the complete workflow on representative clean and dirty datasets and ship an installable, documented, responsibly maintained v1 release.  
**Verified:** 2026-07-14T12:28:49Z  
**Status:** passed

## Goal Achievement

| # | Observable truth | Status | Independent evidence |
|---|---|---|---|
| 1 | The built universal wheel is installable outside the checkout, and CI defines the complete Python 3.12–3.14 × Ubuntu/macOS/Windows × core/Excel compatibility contract. | ✓ VERIFIED | A fresh `py3-none-any` wheel and sdist built in a temporary directory and passed Twine; independent core and Excel clean-environment wheel smokes passed on macOS/Python 3.12. Static workflow parsing expands to exactly 18 unique combinations with no exclusions, builds the exact wheel in each job, clears source-path influence, and invokes the same smoke helper. |
| 2 | Clean/dirty time-series, grouped-sweep, and bounded-XLSX examples preserve their expected scientific outputs, diagnostics, masks, units, grouping, tolerances, provenance, source bytes, and complete bundle inventories. | ✓ VERIFIED | All four committed corpus contracts and public API/CLI execution tests passed; exact hashes/sizes, analytical clean metrics, dirty source-row evidence, grouped replicate boundaries, XLSX range/parser facts, artifact hashes, lineage, and no-staging/no-mutation invariants are machine checked. |
| 3 | A new user has executable quickstart, schema, CLI/API, methods/citations, troubleshooting, and three-level reproducibility documentation. | ✓ VERIFIED | The authoritative recipe schema is byte-for-byte drift-free; documented CLI and Python quickstarts publish trace-valid equivalent bundles; every public operation/stable command/exit class/diagnostic family is covered; a clean Sphinx `-E -W` build read and generated all seven pages without warnings. |
| 4 | The repository is legally reusable, contributor/security/citation ready, and has a least-privilege build-once trusted PyPI release path. | ✓ VERIFIED | Apache-2.0 text/metadata, contributor/development/conduct/security files, CFF/version, changelog, archive inventories, and project URLs pass focused tests. Release workflow proof shows semantic tag guards, exact hashed artifact handoff, protected `pypi` environment, publish-only OIDC, attestations, no reusable secret, no checkout/rebuild in publish, and immutable action pins. |

**Score:** 4/4 observable truths verified

## Automated Evidence

| Check | Result |
|---|---|
| `MPLCONFIGDIR=/private/tmp/labrecipe-phase5-mpl .venv/bin/python -m pytest -q -W error` | ✓ 353 passed in 27.77 s |
| `.venv/bin/python -m ruff format --check .` | ✓ 94 files already formatted |
| `.venv/bin/python -m ruff check .` | ✓ all checks passed |
| `.venv/bin/python -m mypy` | ✓ strict configured scope passed: 3 source files |
| `.venv/bin/python scripts/export_recipe_schema.py --check` | ✓ committed schema exactly matches the frozen `Recipe` model export |
| `.venv/bin/uv lock --check --offline --python .venv/bin/python` | ✓ uv 0.11.28 resolved the current 108-package universal lock in 1 ms |
| `.venv/bin/python -m sphinx -E -W --keep-going -b html docs /private/tmp/...` | ✓ clean warnings-as-errors build; 7 source pages read and generated |
| `.venv/bin/python -m build --no-isolation --outdir /private/tmp/...` | ✓ exactly `labrecipe-0.1.0.tar.gz` and `labrecipe-0.1.0-py3-none-any.whl` built |
| `.venv/bin/python -m twine check /private/tmp/.../*` | ✓ wheel and sdist passed |
| `pytest -W error tests/test_distribution.py tests/test_workflows.py` | ✓ 10 passed in 12.35 s |
| `pytest -W error tests/test_example_inventory.py tests/test_examples.py` | ✓ 9 passed in 10.10 s; all four example classes exercised |
| `pytest -W error tests/test_docs.py tests/test_community_files.py` | ✓ 6 passed in 11.29 s |
| `scripts/smoke_built_wheel.py --mode core` | ✓ exact wheel installed in a fresh outside-checkout environment; import, CLI, API, clean/dirty/grouped examples, manifests, and missing-Excel diagnostic passed |
| `scripts/smoke_built_wheel.py --mode excel` | ✓ exact wheel plus Excel extra installed in a fresh outside-checkout environment; bounded XLSX example and complete manifest passed |
| Official action-tag verification | ✓ all six 40-hex pins equal the advertised upstream release tags by independent `git ls-remote` checks |
| `git diff --check` | ✓ passed |

## Focused Probe Evidence

| Probe | Result |
|---|---|
| Example corpus inventory | Exactly four source/recipe/expected directories exist. `data_manifest.json` binds every source byte hash/size to CC0-1.0 synthetic provenance and scientific intent; workbook metadata fixes `SweepData!A1:D13`. |
| Clean analytical control | The `signal_V = 2*time_s + 1` example verifies mean `5 V`, trapezoidal area `20 V*s`, gradient `2 V/s`, declared tolerances, schema, figure evidence, and trace-valid API/CLI bundles. |
| Dirty control | Missing, positive-infinity, duplicate/order, and acquisition-gap evidence is accepted by stable code/severity/count plus exact masks/source-row identities. The recipe's explicit sort/drop/interpolation policies remain visible and input bytes/mtime are unchanged. |
| Grouped sweep | Two devices × two replicates remain group-local with four analytical slopes and correct experimental-unit counts; deterministic result ordinals retain every repeated analysis table without collisions. |
| Bounded XLSX | The committed workbook runs through the Excel wheel extra with exact engine/sheet/range/dimensions and semantic parity to the grouped data; core-only planning fails before source access with the documented install hint. |
| Scientific bundle acceptance | Assertions validate final disk inventory/hash/size, manifest trace, exact structure/order/units/groups/replicates/masks, then declared reference-oriented numeric tolerance. Rendered image bytes are not used as a cross-platform scientific oracle. |
| Authoritative schema | `recipe.schema.json` is generated only from `Recipe.model_json_schema()`, has sorted finite JSON with one terminal LF, forbids extra top-level properties, and is included in the wheel. |
| Executable documentation | All five CLI commands and equivalent Python execution run against the committed clean example and produce complete manifests with equal run identity; methods enumerate the operation registry and retain assumptions, caveats, sampling/missing/group context, candidate caution, and references. |
| Distribution inventory | Wheel metadata declares LabRecipe 0.1.0, Python `>=3.12`, Apache-2.0, typed marker, schema, and plot style, while excluding tests/examples/docs. The sdist contains docs, examples, tests, workflows, lock, smoke helper, and community/release files. |
| Compatibility matrix | Workflow static expansion is exactly `3 OS × 3 Python × 2 modes = 18`, with no include/exclude override. Every job uses frozen dependencies, builds the exact universal wheel, and runs the outside-checkout helper in core or Excel mode. |
| Action supply-chain pins | Official upstream tags resolved exactly to checkout `de0fac…`, setup-python `a309ff…`, setup-uv `088076…`, upload-artifact `b7c566…`, download-artifact `37930b…`, and PyPI publish `106e0b…`; workflow tests reject mutable refs. |
| Trusted release handoff | Only `v*.*.*` tags trigger release; tag, project, and CFF versions must match. Build tests once, creates one wheel/one sdist plus `SHA256SUMS`, and uploads exact paths. Publish downloads/verifies those bytes, never checks out or rebuilds, and alone receives `id-token: write` inside protected `pypi`. |
| No secret/no accidental publish | CI has top-level `contents: read`; no CI or release password/token/repository secret is accepted; ordinary tests and pull requests cannot invoke the publisher. `RELEASING.md` covers owner setup, 18-job preflight, signed tag, hash/attestation review, fresh post-install smoke, yank, and security response. |

## Requirements Coverage

| Requirement | Status | Evidence |
|---|---|---|
| OSS-01 | ✓ SATISFIED | `pyproject.toml` declares Python 3.12/3.13/3.14 and produces a `py3-none-any` wheel; `tests/test_distribution.py` proves archive/install/import/CLI/API behavior outside the checkout; `ci.yml` statically proves the exact no-exclusion 18-job core/Excel matrix; both exact-wheel smoke modes passed locally. |
| OSS-02 | ✓ SATISFIED | Four committed clean/dirty/grouped/XLSX sources, recipes, expected contracts, provenance/license inventory, reusable semantic assertions, and parameterized public-engine tests execute every tutorial workflow while checking scientific and diagnostic invariants. |
| OSS-03 | ✓ SATISFIED | Seven-page Sphinx/MyST documentation plus README cover quickstart, authoritative recipe schema, CLI/API, assumptions/caveats/citations, stable-code troubleshooting, and exact/tolerance/environment-specific reproducibility; docs and quickstarts execute under tests and warnings-as-errors Sphinx. |
| OSS-04 | ✓ SATISFIED | Complete Apache-2.0, contribution/development/conduct/security/citation/changelog metadata passes parsing and built-archive tests; immutable workflows implement least privilege, version gating, hashed build-once handoff, protected OIDC publication, attestations, and no reusable PyPI credential. |

**Coverage:** 4/4 Phase 5 requirements satisfied

## Artifact and Wiring Verification

All three Phase 5 plans/summaries, validation map, implementation artifacts, focused tests, examples, documentation, distributions, and release files exist and are substantive. Critical links were verified directly:

- immutable synthetic source + complete recipe + expected contract → public API/CLI execution → complete trace-valid bundle;
- exact structure/mask/unit/group evidence → `EquivalencePolicy` → declared numeric acceptance;
- frozen `Recipe` model → deterministic schema exporter → committed and wheel-packaged authoring schema;
- documented CLI/API commands → committed examples → manifest/hash validation;
- frozen lock + quality job → lint/type/test/docs/schema/build/Twine/distribution gates;
- exact CI matrix cell → universal wheel build → isolated core/Excel smoke outside the checkout;
- semantic tag/version guard → one tested wheel/sdist → SHA-256 artifact upload/download → protected OIDC publication without rebuild.

## Remaining Gaps

None in repository implementation, automated local validation, distribution contents, documentation, community contract, or release workflow structure.

The workspace has no configured Git remote, so this verifier did not claim observation of an actual GitHub-hosted 18-job run or a public PyPI upload. Those external operations are intentionally gated and do not alter the repository verification result.

## Human Verification Required

Before the first public release, maintainers must:

1. Push to the intended repository and observe all 18 compatibility jobs pass on GitHub-hosted Ubuntu, macOS, and Windows runners for Python 3.12–3.14 in core and Excel modes.
2. Recheck package/repository/trademark availability, configure PyPI Trusted Publisher and the protected GitHub `pypi` environment, then follow `RELEASING.md` for signed-tag approval, artifact/hash/attestation review, and fresh public core/Excel installs.

These are owner-controlled external release operations; ordinary verification correctly does not publish.

## Verification Metadata

**Approach:** Goal-backward audit against ROADMAP Phase 5, OSS-01..04, Plans/Summaries 05-01..03, context/research/validation, actual examples/docs/community/distribution/workflow code, full warning-free tests, format/lint/type/schema/lock/docs/build/Twine gates, two real isolated exact-wheel smokes, archive inspection tests, and official upstream action-tag lookups.  
**Execution environment:** macOS, Python 3.12.13, uv 0.11.28. Cross-platform/Python 3.13–3.14 behavior is encoded in and enforced by the exact static CI matrix; hosted-run observation remains the release gate stated above.  
**Verifier changes:** This report only; no implementation or test files were modified and no commit was created.  
**Verifier:** independent Phase 5 implementation verification agent.

---
*Verified: 2026-07-14T12:28:49Z*
