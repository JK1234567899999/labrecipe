---
phase: 01-package-recipe-and-input-contract
verified: 2026-07-14T08:55:44Z
status: passed
score: 4/4 must-haves verified
---

# Phase 1: Package, Recipe, and Input Contract Verification Report

**Phase Goal:** Make one local CSV/TSV source and its analysis recipe safe, explicit, inspectable, and stable enough to support all downstream scientific work.  
**Verified:** 2026-07-14T08:55:44Z  
**Status:** passed

## Goal Achievement

| # | Observable truth | Status | Independent evidence |
|---|---|---|---|
| 1 | A versioned recipe exposes an immutable fully resolved form including effective defaults, parameters, and providers. | ✓ VERIFIED | `SourceConfig` resolves the format delimiter before canonicalization; `ResolvedEvidence` combines the frozen recipe with ordered provider facts; changing provider version changed the complete resolved hash in an independent probe. |
| 2 | Explicit CSV/TSV loading preserves raw bytes and reports the parser facts actually used. | ✓ VERIFIED | The loader reads bytes once, hashes those bytes before parsing, parses from the same in-memory value, returns complete `ParserFacts`, and the byte/mtime/raw-stage invariants pass. |
| 3 | Unsafe or ambiguous recipes and incompatible units fail before execution with structured locations and actionable hints. | ✓ VERIFIED | Safe bounded YAML, duplicate/unknown/type checks, operation/stage/column/figure reference checks, optional-provider checks, and Pint incompatibility tests all pass warning-free. |
| 4 | Whole/per-group quality evidence is non-mutating, dimensionally meaningful, location-accurate, and warning-promotable. | ✓ VERIFIED | Group-local inspection, defensive copies, stable diagnostics, promotion, exact blank/multiline record ranges, second-based datetime intervals, declared numeric interval units, and located duplicate/reset/irregular/gap findings are proven. |

**Score:** 4/4 observable truths verified

## Automated Evidence

| Check | Result |
|---|---|
| `.venv/bin/python -m pytest -q -W error` | ✓ 67 passed in 0.97 s |
| `.venv/bin/python -m ruff check .` | ✓ all checks passed |
| `.venv/bin/python -m build --no-isolation` | ✓ sdist and wheel built |
| `git diff --check` | ✓ passed |
| Built-wheel install/public API smoke | ✓ exercised by the warning-free full suite |
| Independent gap probes | ✓ all four former failures now pass |

## Prior Gap Closure

| Former gap | Status | Code and independent probe evidence |
|---|---|---|
| Effective parser defaults were outside resolved identity. | ✓ CLOSED | `src/labrecipe/recipe/models.py:108` resolves CSV/TSV delimiters before canonicalization. The probe observed both effective recipe delimiter and applied parser delimiter as `","`. Omitted and explicitly equivalent settings canonicalize identically. |
| Provider/version facts were outside resolved identity. | ✓ CLOSED | `src/labrecipe/recipe/canonical.py:37-65` defines complete resolved evidence and `src/labrecipe/plan.py:281-297` supplies ordered provider facts. The probe found version `1.0` in canonical evidence and a different hash for version `1.1`. |
| Source rows were synthesized and inaccurate after blank/multiline records. | ✓ CLOSED | `src/labrecipe/data/sources.py:43-85` scans the same decoded bytes with CSV semantics and records logical plus physical start/end lines; row-count disagreement fails with `SOURCE_LOCATION_MISMATCH`. The probe returned blank-record lines `2,4` and multiline ranges `2-3,4-4`. |
| Datetime sampling lacked units and axis findings lacked representative rows. | ✓ CLOSED | `SamplingFacts` now carries `interval_unit` and four location sets (`src/labrecipe/data/inspect.py:37-72`). The probe returned `1.0 s` for a one-second datetime interval and non-empty exact locations for duplicate, reset, irregular, and gap diagnostics. |

## Requirements Coverage

| Requirement | Status | Evidence |
|---|---|---|
| ING-01 | ✓ SATISFIED | CSV/TSV format, delimiter, encoding, header, decimal/thousands, NA tokens, quoting, date policy/columns, engine, and explicit dtypes are modeled, applied, and tested. |
| ING-03 | ✓ SATISFIED | Exact source bytes are read once, SHA-256 and size are computed before dataframe parsing, and neither source bytes nor raw-stage data are mutated. |
| ING-04 | ✓ SATISFIED | Every Phase 1 parser interpretation fact is fully defaulted in resolved canonical evidence and separately reported as applied `ParserFacts`. These immutable records are ready for the Phase 4 manifest publisher; final bundle serialization is owned by EVD-02. |
| REC-01 | ✓ SATISFIED | Strict schema-versioned YAML covers source, column roles/units, validation, transforms, analyses, figures, outputs, and random seed. |
| REC-02 | ✓ SATISFIED | Bounded `SafeLoader` rejects duplicate keys, unsafe tags, recursive/excessive aliases, excessive nesting, unknown keys, invalid types, duplicate IDs, and non-JSON executable parameters. |
| REC-03 | ✓ SATISFIED | `RecipeDocument` preserves submitted bytes/hash and frozen defaulted recipe evidence; `ResolvedEvidence` adds ordered provider/version/API/extra facts and a stable complete SHA-256. Provider-version changes alter the complete identity. |
| REC-04 | ✓ SATISFIED | Planning validates registered operations/providers, stage order/uniqueness, columns, analysis links, and optional dependencies before source I/O, returning typed exceptions with location and hint. |
| QUAL-01 | ✓ SATISFIED | Axis, signal, group, replicate, metadata, and ignored roles are explicit; scientific units or explicit unitless declarations are retained in immutable column metadata. |
| QUAL-02 | ✓ SATISFIED | Pint parses derived units and blocks invalid or dimensionally incompatible declarations without changing values. |
| QUAL-03 | ✓ SATISFIED | Whole/group shape, parsed dtype and parser coercion policy, missing/non-finite values, duplicate rows/axes, direction/resets, interval/MAD/irregularity/gaps, constants, minimum observations, interval units, and group isolation are reported. Datetime seconds and milliseconds regressions pass. |
| QUAL-04 | ✓ SATISFIED | Diagnostics have immutable stable code, severity, stage, count, affected column/group location, JSON-safe evidence, representative structured source locations where row evidence applies, hint, and deterministic human rendering. |
| QUAL-05 | ✓ SATISFIED | Inspection and warning promotion do not mutate data or original diagnostics, and selected stable warning codes alone are promoted deterministically. |

**Coverage:** 12/12 Phase 1 requirements satisfied

## Artifact and Wiring Verification

All Plan 01-04 artifacts exist and are substantive. The critical runtime links are proven in implementation and tests:

- strict loader → frozen fully defaulted recipe → canonical submitted/resolved identity;
- planner → static reference checks → ordered provider evidence → complete resolved hash;
- exact source bytes → parser-accurate record scanner and dataframe parse → strict alignment guard;
- declared roles/units → Pint validation → immutable metadata;
- loaded metadata and structured locations → group-local sampling → unit-bearing, located diagnostics;
- public API → planning before source I/O → defensive inspection result.

No code-path evidence depends solely on the 01-04 summary; the former failures were reproduced directly against the current implementation.

## Remaining Gaps

None for the Phase 1 goal or its 12 owned requirements.

## Human Verification Required

None. All acceptance conditions are deterministic and were verified automatically.

## Verification Metadata

**Approach:** Goal-backward independent re-verification against ROADMAP, REQUIREMENTS, the previous failure report, Plan/Summary 01-04, actual implementation, full tests, distribution build, and targeted invariant probes.  
**Verifier changes:** This report only; no implementation or test files were modified and no commit was created.  
**Verifier:** independent Phase 1 verification agent.

---
*Verified: 2026-07-14T08:55:44Z*
