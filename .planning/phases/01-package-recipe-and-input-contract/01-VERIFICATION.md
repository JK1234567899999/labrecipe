---
phase: 01-package-recipe-and-input-contract
verified: 2026-07-14T08:41:28Z
status: gaps_found
score: 2/4 must-haves verified
---

# Phase 1: Package, Recipe, and Input Contract Verification Report

**Phase Goal:** Make one local CSV/TSV source and its analysis recipe safe, explicit, inspectable, and stable enough to support all downstream scientific work.
**Verified:** 2026-07-14T08:41:28Z
**Status:** gaps_found

## Goal Achievement

| # | Observable truth | Status | Evidence |
|---|---|---|---|
| 1 | A versioned recipe exposes an immutable fully resolved form including effective defaults, parameters, and providers. | ✗ FAILED | Recipe models are frozen and canonical, but `resolve_recipe()` hashes the recipe before planning; provider/version facts live only in `ExecutionPlan`, and a default CSV delimiter remains `null` rather than the applied `","`. |
| 2 | Explicit CSV/TSV loading preserves raw bytes and reports the parser facts actually used. | ✓ VERIFIED | Same immutable bytes are read once, hashed, and passed through `BytesIO`; source hash/size/mtime tests and CSV/TSV/parser option tests pass. |
| 3 | Unsafe/ambiguous recipes and incompatible units fail before execution with structured location and hint evidence. | ✓ VERIFIED | Duplicate/unsafe/multiple/recursive YAML, strict schema, unknown operation/provider, stage/column references, and Pint incompatibility tests pass. |
| 4 | Whole/per-group quality evidence is scientifically interpretable, non-mutating, location-accurate, and warning-promotable. | ✗ FAILED | Non-mutation, group isolation, codes, and promotion pass, but physical source rows become incorrect when blank or multiline records occur, and datetime sampling intervals are emitted as unitless integer microseconds. |

**Score:** 2/4 observable truths verified

## Automated Evidence

| Check | Result |
|---|---|
| `.venv/bin/python -m pytest -q -W error` | ✓ 57 passed |
| `.venv/bin/python -m ruff check .` | ✓ passed |
| `.venv/bin/python -m build --no-isolation` | ✓ sdist and wheel built |
| Plan-before-I/O, optional-provider, raw-byte, defensive-copy, group-local and warning-promotion tests | ✓ passed in the full suite |
| Blank-line source-row probe | ✗ second data row is physical line 4 but recorded as line 3 |
| Datetime-axis sampling probe | ✗ one-second interval is reported as `1000000.0` with no unit |
| Resolved-facts probe | ✗ canonical recipe records delimiter `null` while applied `ParserFacts` records `","`; canonical recipe has no provider/version facts |

## Requirements Coverage

| Requirement | Status | Evidence or gap |
|---|---|---|
| ING-01 | ✓ SATISFIED | Explicit encoding, delimiter, header, decimal/thousands, NA, quoting, date columns, engine, and dtype behavior is tested for CSV/TSV. |
| ING-03 | ✓ SATISFIED | Exact bytes are read once, hashed before parsing, and never written. |
| ING-04 | ✗ BLOCKED | Applied delimiter and other runtime-effective parser facts are returned separately but are not folded into the immutable resolved recipe; the manifest portion is not present in Phase 1. |
| REC-01 | ✓ SATISFIED | Schema covers source, roles/units, validation, transforms, analyses, figures, outputs, and seed. |
| REC-02 | ✓ SATISFIED | Safe bounded YAML and strict Pydantic validation reject duplicate/unknown/unsafe/invalid content. |
| REC-03 | ✗ BLOCKED | Submitted/resolved hashes exist, but the resolved recipe/hash omits registry provider/version facts required by the requirement. |
| REC-04 | ✓ SATISFIED | Operations, providers, stages, columns, analyses, and figures are validated before source access with actionable diagnostics. |
| QUAL-01 | ✓ SATISFIED | Controlled roles, explicit unit/unitless declarations, and metadata retention are implemented. |
| QUAL-02 | ✓ SATISFIED | Pint parses derived units and blocks incompatible dimensionality without conversion. |
| QUAL-03 | ✗ BLOCKED | Numeric group sampling is covered, but datetime axes are coerced to raw integer storage units and `SamplingFacts` carries no interval unit, so the reported sampling interval is not scientifically interpretable. |
| QUAL-04 | ✗ BLOCKED | Diagnostic structure/rendering is present, but `source_rows = range(header+2, ...)` is not a true parser-row map and gives wrong representative locations after blank/multiline records; several axis findings also omit representative source-row IDs. |
| QUAL-05 | ✓ SATISFIED | Inspection is non-mutating and selected stable warning codes are promoted deterministically. |

**Coverage:** 8/12 Phase 1 requirements satisfied

## Required Artifacts and Wiring

All planned Phase 1 implementation and test artifacts exist and are substantive. The key connections are wired: safe loader → frozen models/canonical identity, planner → registry/provider checks, source adapter → same-byte hash/parse, validation → Pint metadata, inspection → structured diagnostics, and public API → plan-before-I/O ordering.

## Critical Gaps

1. **Resolved identity is not fully effective**
   - `src/labrecipe/recipe/models.py:72` retains `delimiter=None`, while `src/labrecipe/data/sources.py:183` resolves the applied delimiter only after recipe hashing.
   - `src/labrecipe/recipe/canonical.py:41` canonicalizes the recipe without the provider/version facts stored in `src/labrecipe/plan.py:20-27`.
   - Fix: create one immutable resolved-plan/recipe evidence object containing effective parser defaults and provider/version facts, define its hash contract, and expose it consistently.

2. **Source-row evidence is not parser-accurate**
   - `src/labrecipe/data/sources.py:219-220` synthesizes consecutive line numbers and therefore mislabels rows after blank lines, multiline quoted fields, or other parser-level line consumption.
   - Fix: construct physical-record/source locations during the same CSV parse or store a documented logical-row locator; add blank-line and multiline-quoted fixtures and assert diagnostic locations.

3. **Datetime sampling has no valid unit contract**
   - `src/labrecipe/data/inspect.py:125-159` converts datetime values to raw integers, then returns a unitless numeric interval.
   - Fix: preserve timedelta semantics or convert to the declared axis unit, add interval-unit fields to sampling evidence, and test second/millisecond datetime axes.

4. **Axis diagnostics lack representative point evidence**
   - `src/labrecipe/data/inspect.py:275-309` reports duplicate/reset/irregular findings without affected source-row IDs.
   - Fix: retain affected positions from sampling calculations and include representative stable source locations in each diagnostic.

## Recommended Gap-Closure Plan

Create a Phase 1 gap plan with three focused tasks:

1. Resolve and hash effective parser/provider facts with regression tests for default versus explicit equivalent recipes.
2. Replace arithmetic source-row mapping with parser-accurate logical/physical locations and add blank/multiline dirty fixtures.
3. Add unit-bearing numeric/datetime sampling evidence and representative axis diagnostic locations, then rerun the full suite, Ruff, build, and wheel smoke test.

## Human Verification Required

None. The blocking gaps are reproducible with automated probes and fixtures.

## Verification Metadata

**Approach:** Goal-backward verification against ROADMAP, REQUIREMENTS, plan must-haves, actual code, and actual tests.  
**Automated checks:** full pytest, Ruff, no-isolation build, and targeted invariant probes.  
**Verifier:** independent Phase 1 verification agent.

---
*Verified: 2026-07-14T08:41:28Z*
