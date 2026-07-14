# Phase 1 Research: Package, Recipe, and Input Contract

**Researched:** 2026-07-14
**Status:** Complete
**Confidence:** HIGH — decisions derive from the completed project research and official library contracts

## Phase Objective

Phase 1 must establish contracts that later phases can trust: a Python package that imports from a built wheel, a safe and immutable recipe model, raw-byte identity before parsing, explicit CSV/TSV parsing, column roles and units, descriptive inspection, and structured diagnostics. It must not perform scientific repair or transforms.

## Recommended Vertical Slice

Implement one executable in-memory path:

```text
recipe bytes
  -> safe YAML load
  -> frozen typed Recipe
  -> static reference validation
  -> canonical resolved JSON/hash
  -> raw source SHA-256
  -> explicit CSV/TSV parse
  -> LoadedDataset + parser facts
  -> InspectionReport + diagnostics
```

The facade should expose `load_recipe`, `validate_recipe`, `plan_recipe`, and `inspect_source`. `run_recipe`, transforms, analyses, rendering, final artifact publication, and the full CLI remain later-phase work.

## Package Structure

```text
pyproject.toml
src/labrecipe/
  __init__.py
  errors.py
  diagnostics.py
  hashing.py
  recipe/
    loader.py
    models.py
    canonical.py
  registry.py
  plan.py
  data/
    models.py
    sources.py
    inspect.py
    validate.py
tests/
  fixtures/
  test_recipe_*.py
  test_sources.py
  test_inspection.py
  test_public_api.py
```

Use a `src/` layout, Hatchling, PEP 621, Python `>=3.12`, and lower-bound runtime dependencies from project research. Lock maintainers with uv but keep published metadata compatible.

## Recipe Contract

- Parse exactly one YAML document with `yaml.SafeLoader` behavior.
- Add a loader hook that raises on duplicate mapping keys; safe loading alone does not guarantee duplicate rejection.
- Reject custom/Python tags, aliases that exceed configured limits, executable strings, environment interpolation, arbitrary imports, and multiple documents.
- Model recipe sections with frozen Pydantic v2 models using `extra="forbid"` and strict types.
- Require `schema_version: 1`, one source, explicit column declarations, ordered transforms/analyses/figures with unique IDs, output declarations, and optional random seed.
- Provide discriminated placeholder operation specs that can be resolved against an explicit internal registry. Phase 1 may register no scientific operations; unknown names fail with typed diagnostics.
- Preserve submitted recipe bytes. Serialize the validated model into canonical UTF-8 JSON with sorted keys, fixed separators, finite-number enforcement, and normalized paths/units. Hash this resolved form with SHA-256.
- Canonical identity excludes wall-clock time and machine-specific absolute paths.

## Input Contract

- Read and hash raw bytes before pandas parsing. Record SHA-256, byte size, logical source name, and source format.
- Resolve paths relative to the recipe, reject directories and input/output aliasing, and never open raw input for writing.
- CSV/TSV parsing must use explicit `encoding`, `sep`, `header`, `decimal`, `thousands`, `na_values`, `keep_default_na`, quoting, and date policy fields from the resolved recipe.
- Parsing produces `LoadedDataset(frame, source_facts, parser_facts, column_metadata)`; it does not sort, deduplicate, interpolate, coerce invalid numeric tokens silently, or infer scientific roles.
- Preserve source row numbers or equivalent row locations for diagnostics.

## Column Roles and Units

- Controlled roles: `axis`, `signal`, `group`, `replicate`, `metadata`, `ignored`.
- Require unique column names and at least one axis plus one signal for executable inspection.
- Each numeric scientific column declares a Pint-compatible unit or explicit `unitless: true`.
- Use one package-owned Pint registry. Keep dataframe values numeric and units in metadata.
- Check dimensional compatibility for declared relationships without converting values in Phase 1. Explicit conversion is a Phase 2 transform.

## Inspection and Diagnostics

Inspection is descriptive only. Per dataset and per group where available, compute:

- shape, column order, parsed dtype, finite/non-finite and coercion facts;
- missing counts/fractions and representative source rows;
- duplicate rows and duplicate axis coordinates;
- axis monotonicity, direction, resets, median interval, robust interval spread, and large-gap candidates;
- constant columns, minimum observations, and group cardinality.

Represent findings as frozen diagnostics with stable fields:

```python
Diagnostic(
    code: str,
    severity: Literal["info", "warning", "error"],
    stage: str,
    message: str,
    location: str | None,
    count: int | None,
    details: Mapping[str, JsonValue],
    hint: str | None,
)
```

Messages may improve; codes are public compatibility identifiers. Aggregate row failures instead of emitting one warning per row. Warning promotion accepts stable codes only.

## Failure Model

- `RecipeSyntaxError`: invalid/unsafe YAML or duplicate keys.
- `RecipeValidationError`: schema/type/cross-field failure.
- `UnknownOperationError`: unresolved registry reference.
- `SourceNotFoundError` and `SourceFormatError`: filesystem or parse failure.
- `DataValidationError`: declared column, unit, or quality policy failure.
- All errors preserve structured diagnostics and the original exception as `__cause__` where useful.

## Test Fixture Matrix

Required fixtures:

- clean comma CSV and tab TSV;
- UTF-8 BOM and non-ASCII headers;
- `NA` used as a sample label versus an explicit missing token;
- comma decimal with non-comma delimiter;
- leading-zero identifier, mixed numeric token, `NaN`, `inf`, empty field;
- duplicate headers/rows/axis values;
- ascending, descending, irregular, gapped, and reset axes;
- multiple groups with different sampling intervals;
- missing required column, incompatible units, explicit unitless column;
- YAML duplicate keys, unknown fields, wrong types, duplicate IDs, unsafe tags, and multiple documents.

Tests must assert raw byte hashes, parsed values and dtypes, parser facts, exact diagnostic codes, group-local sampling facts, immutable recipe behavior, canonical JSON/hash stability, and no source-file modification.

## Validation Architecture

### Test Layers

1. **Unit:** canonical JSON/hash, Pydantic model constraints, duplicate-key loader, unit compatibility, diagnostic promotion.
2. **Component:** CSV/TSV adapters and inspection against dirty fixtures.
3. **Contract:** operation registry and fixed plan compiler reject unresolved or duplicated references before source access.
4. **Integration:** public facade loads a recipe, fingerprints source, parses, and returns inspection/diagnostics without modifying input.
5. **Distribution:** build wheel, install into a clean environment, import public API, and execute the clean fixture.

### Commands

```bash
uv run pytest tests/test_recipe_loader.py tests/test_recipe_models.py tests/test_hashing.py -q
uv run pytest tests/test_sources.py tests/test_inspection.py tests/test_public_api.py -q
uv run pytest -q
uv build
```

### Requirement-to-Test Map

| Requirement | Primary automated proof |
|-------------|-------------------------|
| ING-01 | parser-option parameterized tests over clean/dirty CSV/TSV |
| ING-03 | pre-parse SHA-256 and source immutability tests |
| ING-04 | resolved parser-facts assertions |
| REC-01 | valid full recipe and exported JSON Schema test |
| REC-02 | unsafe/duplicate/unknown/type fixture rejection tests |
| REC-03 | submitted bytes + frozen resolved JSON/hash golden tests |
| REC-04 | registry/reference failure-before-I/O tests |
| QUAL-01 | role/unit/unitless schema and column-reference tests |
| QUAL-02 | compatible/incompatible dimensionality tests |
| QUAL-03 | clean/dirty/grouped inspection fixtures |
| QUAL-04 | diagnostic serialization and required-field tests |
| QUAL-05 | no-repair invariants and code-based warning promotion tests |

### Feedback Sampling

- After each task: run the focused test file named in the plan.
- After each wave: run `uv run pytest -q`.
- Before phase verification: run full tests, build wheel, install/test wheel in a clean temporary environment, and run `git diff --check`.
- No manual verification is required for Phase 1; all success criteria are automatable.

## Planning Implications

Use three plans:

1. Package foundation, canonical values, diagnostics, safe recipe/schema, registry and plan compiler.
2. Immutable source fingerprinting, explicit CSV/TSV parsing, roles/units, inspection and quality policy.
3. Public facade integration, dirty fixture corpus, wheel/build verification, and requirement-complete documentation of the contract.

Plan 2 depends on Plan 1. Plan 3 depends on both. Keep the first two plans independently testable and ensure each requirement ID appears in plan frontmatter exactly once or in the integration plan where cross-cutting.

## Sources

- `.planning/research/STACK.md`
- `.planning/research/ARCHITECTURE.md`
- `.planning/research/FEATURES.md`
- `.planning/research/PITFALLS.md`
- Official Pydantic, PyYAML, pandas, Pint, Python hashlib/json, PyPA, and Scientific Python references linked from those documents.

---
*Phase 1 research complete: 2026-07-14*
