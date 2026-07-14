# Architecture Research

**Domain:** Recipe-driven scientific Python analysis package for local experimental tabular data
**Researched:** 2026-07-14
**Confidence:** HIGH for the v1 package boundaries and execution model; MEDIUM for the eventual third-party plugin API because it should remain provisional until two real extensions exist

## Executive Recommendation

Build LabRecipe as a **modular monolith with one fixed-stage, acyclic execution engine**. A recipe declares one source, column metadata and checks, an ordered transform list, independent analyses, and declarative figures. The engine compiles that declaration into a small execution plan:

```text
parse recipe -> resolve operations -> load -> inspect/check -> transform* -> analyze* -> render -> publish manifest
```

Do not build a general DAG scheduler in v1. Transform order is scientifically meaningful and should remain visible in the YAML. Analyses may fan out from the final transformed snapshot, and figures may consume that snapshot plus named analysis results, but analyses must not silently depend on or mutate one another. This gives most of the useful dependency checking without introducing caching, scheduling, or ambiguous data lineage.

The critical architectural rule is that **configuration, scientific computation, and side effects are separate**:

- Pydantic recipe models parse and type configuration.
- Semantic validation compiles references against a registry before data work begins.
- Source adapters are the only components that read raw data.
- Transforms and analyses are pure, directly testable callables over explicit typed inputs.
- Renderers create in-memory or staged artifacts but do not decide scientific values.
- One artifact store owns all filesystem writes and atomically publishes a completed run.
- A provenance recorder observes the same plan and outcomes; operations never hand-write provenance.

## Standard Architecture

### System Overview

```text
┌───────────────────────────────────────────────────────────────────────┐
│ Interfaces                                                            │
│  Python API                     CLI (thin argument/exit-code adapter)  │
└───────────────────────────────┬───────────────────────────────────────┘
                                │ Recipe path + run options
┌───────────────────────────────▼───────────────────────────────────────┐
│ Application facade / execution engine                                 │
│  load recipe -> validate -> compile fixed-stage plan -> execute        │
│                   │                         │                          │
│          Diagnostic collector             Run context                 │
└───────────────┬───────────────────────┬───────────────────────────────┘
                │                       │
┌───────────────▼───────────────────────▼───────────────────────────────┐
│ Scientific operation layer                                             │
│  Source adapters -> Inspector -> Transform registry -> Analysis registry│
│                                         │                 │             │
│                                  Frame snapshots   Analysis results      │
└─────────────────────────────────────────┬───────────────────────────────┘
                                          │
┌─────────────────────────────────────────▼───────────────────────────────┐
│ Output layer                                                             │
│  Table serializer   Figure renderer   Quality report   Provenance builder │
│                         └──────────────┬──────────────────────────────────┘
│                               Staging artifact store                      │
│                                      │ atomic publish                     │
│                               Completed run directory                     │
└──────────────────────────────────────────────────────────────────────────┘

Cross-cutting, inward-facing contracts:
  Recipe models | core data models | operation descriptors | diagnostics
```

Dependencies point inward: interfaces depend on the application facade; the facade depends on contracts and operation registries; scientific operations depend only on core models and NumPy/pandas/SciPy; output adapters depend on result models. The scientific layer must not import CLI, YAML, or filesystem publication code.

### Component Responsibilities

| Component | Responsibility | Contract / typical implementation |
|-----------|----------------|-----------------------------------|
| `recipe` | Safely parse YAML, validate typed fields, resolve recipe-relative paths, emit normalized JSON and JSON Schema | PyYAML `safe_load`; frozen Pydantic v2 models with `extra="forbid"`; no Python tags or environment interpolation |
| Semantic validator / plan compiler | Resolve operation names, validate plugin parameters and cross-references, simulate column lineage, create an immutable `ExecutionPlan` | Pure function from `Recipe + Registry` to `ValidatedRecipe + ExecutionPlan`; no source read or writes |
| Source adapters | Read exact source bytes and convert one selected table into a dataframe | `CsvSource`, `TsvSource`, `ExcelSource`; explicit read options; return `LoadedDataset` and source metadata |
| Inspector | Describe shape, inferred/final dtypes, units, missingness, duplicates, sorting, and sampling interval | Pure dataframe scan returning `InspectionReport` plus diagnostics; it reports but never repairs |
| Dataset validator | Enforce recipe-declared column, type, finite-value, monotonicity, uniqueness, range, and sampling checks | Returns diagnostics; errors stop before transforms; warnings follow recipe policy |
| Transform registry | Map stable operation names to typed parameter models, callable implementations, versions, and preconditions | Built-ins registered explicitly; optional entry-point extensions; duplicate names are fatal |
| Transform runner | Apply transforms in recipe order without mutating earlier snapshots | `Transform(frame, params, context) -> TransformOutcome`; each outcome includes a new `FrameSnapshot` and diagnostics |
| Analysis registry / runner | Compute metrics, summary tables, distributions, correlations, anomalies, or change-point candidates | `Analysis(frame, params, context) -> AnalysisResult`; cannot mutate the frame or write files |
| Figure renderer | Turn a validated `FigureSpec` and named data/results into figures | Matplotlib object-oriented API under `rc_context`, noninteractive backend, closes every figure |
| Result serializers | Convert cleaned data, metric tables, diagnostics, and reports into stable bytes | Explicit UTF-8/newline/float/NA conventions; validate JSON with `allow_nan=False` |
| Artifact store | Own path allocation, staging, hashing, collision checks, and final publication | Only writer to the output tree; safe IDs; relative paths; same-parent staging and atomic rename |
| Provenance builder | Record entities, activities, software, parameters, diagnostics, and artifact hashes | Native versioned JSON manifest with a documented mapping to W3C PROV Entity/Activity/Agent |
| Diagnostic collector | Carry structured warnings/errors through every stage and render them consistently | `Diagnostic(code, severity, stage, message, location, hint, details)`; stable code, human text may evolve |
| Public API | Expose the small supported surface and keep CLI/notebook behavior identical | Facade functions and immutable result models; no duplicate execution logic |
| CLI | Parse arguments, call public API, print diagnostics, map failures to exit codes | `argparse` or Typer; console entry point only; no scientific logic |

## Public API and Stable Contracts

Keep the supported surface deliberately small:

```python
from labrecipe import (
    inspect_source,
    load_recipe,
    plan_recipe,
    run_recipe,
    validate_recipe,
)

recipe = load_recipe("analysis.yaml")
validated = validate_recipe(recipe)
plan = plan_recipe(validated)       # useful for dry-run and tests
result = run_recipe(validated, output_dir="results/run-01")
```

Recommended signatures and behavior:

| API | Input | Output | Side effects |
|-----|-------|--------|--------------|
| `load_recipe(path)` | Local YAML path | `Recipe` | Reads recipe only; syntax/type failure raises `RecipeError` |
| `validate_recipe(recipe, registry=None)` | Typed recipe and optional in-process registry | `ValidatedRecipe` | Resolves operations/plugins and references; no source read |
| `plan_recipe(validated)` | Fully validated recipe | Immutable `ExecutionPlan` | None |
| `inspect_source(source_or_recipe)` | Source spec or recipe | `InspectionReport` | Reads source; no output writes |
| `run_recipe(recipe_or_path, output_dir, *, registry=None)` | Recipe and new output path | `RunResult` | Reads source and publishes one complete output directory |
| `Recipe.model_json_schema()` or packaged `recipe.schema.json` | None | JSON Schema | Build/release artifact for editors and external validation |

`labrecipe.__init__` should re-export only this facade plus stable models (`Recipe`, `RunResult`, `Diagnostic`, base error types). Dataframe wrappers, registries, operation contexts, and renderer objects remain under `labrecipe.*` and provisional until explicitly promoted.

CLI parity:

```text
labrecipe validate recipe.yaml
labrecipe inspect recipe.yaml
labrecipe plan recipe.yaml
labrecipe run recipe.yaml --output results/run-01
```

Every command calls the same facade used by Python. The CLI must not reinterpret defaults, reorder operations, or catch-and-recompute failures.

## Internal Data Model

### Core Values

| Model | Required fields | Invariant |
|-------|-----------------|-----------|
| `Recipe` | `schema_version`, `source`, `columns`, `validation`, `transforms`, `analyses`, `figures`, `outputs`, `random_seed`, `extensions` | Frozen typed configuration; unknown fields rejected |
| `ValidatedRecipe` | Recipe plus resolved source format, registry descriptors, normalized parameters, resolved recipe-relative paths | All IDs/references/operation parameters valid; safe to compile |
| `ExecutionPlan` | Ordered `PlanStep` tuple and content-derived `run_id` | Fixed phases; stable order; no unresolved operation |
| `ColumnMeta` | name, role, declared dtype, unit, description | Names unique; role from a controlled enum; unit is metadata in v1, not silently converted |
| `FrameSnapshot` | private dataframe, ordered column metadata, row count, `lineage_id` | Prior snapshots are never mutated; column order is explicit |
| `InspectionReport` | source facts, shape, per-column profile, sampling profile, diagnostics | Descriptive only; never implies correction |
| `TransformOutcome` | new snapshot, diagnostics, summary facts | Exactly one new logical snapshot even if multiple columns are produced |
| `AnalysisResult` | analysis ID, scalar metrics, named tables, diagnostics, metadata | JSON/table-serializable results only; no open handles or figures |
| `ArtifactRecord` | kind, relative path, media type, bytes, SHA-256, generating step | Path is inside run root and hash is computed after final bytes exist |
| `RunResult` | status, run ID, output path, artifacts, diagnostics, manifest model | Returned only after successful atomic publication |

Pandas objects are mutable, so `FrameSnapshot` is an **architectural immutability contract**, not a claim that pandas enforces immutability. The runner owns the dataframe, does not expose it through the stable public API, and checks that operations return a distinct dataframe. Built-in transforms use non-inplace pandas/NumPy operations. Contract tests should compare the input before and after each operation. Full deep copies at every step are safe but expensive; begin with correctness-first copies for v1, then optimize only with mutation tests and benchmarks.

### Typed Recipe Schema

Use Pydantic v2 as the executable schema because it provides nested typed models, strict modes, discriminated unions, structured error locations, serialization, and JSON Schema generation. Configure all recipe models with:

```python
class RecipeModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
```

Use concrete immutable containers (`tuple`, frozen nested models) where possible; Pydantic's own documentation notes that `frozen` does not make nested dictionaries immutable. Recipe primitives should be strict where YAML ambiguity can change meaning: IDs/column names are strings, counts are integers, thresholds are finite floats, and booleans are booleans. Controlled coercion may be allowed only where documented, such as accepting an integer threshold as a float.

Minimal recipe shape:

```yaml
schema_version: 1

source:
  path: data/sweep.tsv          # resolved relative to this recipe
  format: tsv                   # csv | tsv | excel; avoid heuristic sniffing
  read:
    encoding: utf-8
    delimiter: "\t"

columns:
  - {name: time_s, role: time, dtype: float64, unit: s}
  - {name: current_A, role: signal, dtype: float64, unit: A}

validation:
  required_columns: [time_s, current_A]
  monotonic: [time_s]
  duplicate_rows: warn
  sampling:
    column: time_s
    expected_interval: 0.01
    relative_tolerance: 0.02

transforms:
  - id: current_centered
    op: baseline.subtract_window
    inputs: [current_A]
    outputs: [current_centered_A]
    params: {start: 0, stop: 100, statistic: median}

analyses:
  - id: current_summary
    op: summary.describe
    inputs: [current_centered_A]
    params: {quantiles: [0.05, 0.5, 0.95]}

figures:
  - id: current_trace
    kind: line
    x: time_s
    y: [current_centered_A]
    x_label: "Time (s)"
    y_label: "Current (A)"

outputs:
  cleaned_data: csv
  table_format: csv
  figure_formats: [png, svg]

random_seed: 20260714
extensions: []
```

Schema rules:

1. `schema_version` is required and is a major integer. Unsupported versions fail with a migration hint; never guess.
2. `source` is a discriminated union by `format`: CSV/TSV options cannot contain Excel-only fields; Excel requires one explicit sheet and records the selected engine/version.
3. Column roles are a small enum: `time`, `sweep`, `signal`, `group`, `auxiliary`. Units remain declared strings in v1. Automatic unit conversion is out of scope.
4. Every operation has a safe ID matching a restrictive pattern such as `[A-Za-z][A-Za-z0-9_-]{0,63}`. IDs are unique across their namespace and are used to derive, never directly supply, paths.
5. `inputs`, `outputs`, and parameters are mandatory where meaningful. Producing over an existing column is rejected unless an explicit `overwrite: true` is present and recorded.
6. Built-in operation parameters are validated by operation-specific Pydantic models selected by `op`; extension parameter models are resolved from the registry, then validated in the semantic pass.
7. Missing-data behavior belongs to the recipe or operation parameter (`error`, `drop`, `interpolate`, and so on). No transform gets an undocumented default cleanup step.
8. YAML is a human authoring format only. The engine hashes and records normalized JSON from the validated model, not emitter-dependent YAML text. The exact original recipe bytes are retained separately.

The first validation pass checks syntax and static types. The semantic pass loads the registry and then walks transforms in order, maintaining a symbolic set of available columns. It rejects missing inputs, illegal overwrites, invalid analysis references, and figures referring to unavailable data. This catches most recipe mistakes without reading the experimental file.

### Registry and Operation Contracts

Use one explicit `Registry` instance per run. Built-ins are registered in code in a deterministic order; tests may inject an isolated registry. Avoid decorators whose behavior depends on import side effects.

```python
@dataclass(frozen=True)
class OperationDescriptor:
    name: str                    # e.g. "smooth.savgol"
    kind: Literal["transform", "analysis"]
    api_version: int             # host contract version
    implementation_version: str  # recorded in provenance
    params_model: type[BaseModel]
    callable: Callable[..., TransformOutcome | AnalysisResult]
    requirements: OperationRequirements

class Transform(Protocol):
    def __call__(
        self,
        frame: FrameSnapshot,
        params: BaseModel,
        context: OperationContext,
    ) -> TransformOutcome: ...
```

`OperationContext` contains only controlled services: operation ID, an operation-scoped NumPy `Generator`, diagnostic sink, and read-only run metadata. It does not expose output paths. Transform functions receive declared input columns and must return declared outputs. Analysis functions receive the final snapshot and return scalar values/tables. This makes built-ins testable with small in-memory frames and keeps all writes auditable.

For the first release, expose registry construction for tests and advanced Python users but label third-party compatibility provisional. A stable plugin contract should be declared only after at least two external or example operations exercise it.

## Execution Model

### Fixed-Stage Acyclic Plan

The plan has a graph shape but does not require a general DAG engine:

```text
Recipe + Registry
       │
       ▼
 Load source ──> Inspect/check ──> T1 ──> T2 ──> ... ──> Tn
                                                        │
                                      ┌─────────────────┼──────────────┐
                                      ▼                 ▼              ▼
                                  Analysis A        Analysis B     Analysis C
                                      └─────────────────┼──────────────┘
                                                        ▼
                                          Tables / figures / reports
                                                        ▼
                                          Manifest + atomic publish
```

Within each list, preserve recipe order for diagnostics, filenames, and provenance even when operations are mathematically independent. Do not parallelize internally in v1. Stable ordering is easier to reproduce and debug, and local scientific workloads will hit memory before scheduler overhead becomes the important problem.

Explicit phase behavior:

1. **Parse:** Safe-load exactly one YAML document and construct typed recipe models.
2. **Resolve:** Load only explicitly allowed extensions, validate operation parameters and references, normalize defaults, and compile the plan.
3. **Fingerprint source:** Hash raw bytes with SHA-256 before parsing; record size and source-relative path.
4. **Load and inspect:** Read one table, normalize column labels only if explicitly configured, and compute an `InspectionReport`.
5. **Validate data:** Convert declared dtypes under explicit rules, check schema/quality constraints, and stop on errors or promoted warnings.
6. **Transform:** Apply operations in recipe order. Each step records descriptor version, normalized parameters, input/output columns, row/column counts, lineage IDs, and diagnostics.
7. **Analyze:** Run named analyses against the final snapshot. An analysis failure fails the run; partial scientific output is not published.
8. **Render:** Serialize cleaned data and tables; construct figures from specs; render quality report and diagnostics.
9. **Finalize provenance:** Hash staged artifact bytes, assemble and validate `manifest.json`, then hash all artifacts except the manifest itself. The manifest contains their hashes; do not create a self-referential manifest hash inside itself.
10. **Publish:** Atomically rename the same-parent staging directory to the requested, previously nonexistent output directory.

### Failure Behavior

- **Fail before source access:** YAML, typed schema, extension, operation parameter, ID, or reference errors.
- **Fail before transforms:** unreadable input, selected Excel sheet missing, required column/type failure, or a data-quality diagnostic configured as fatal.
- **Fail at the named operation:** wrap unexpected exceptions in `TransformError` or `AnalysisError` with operation ID and preserve the Python exception as `__cause__`; never continue with a corrupt snapshot.
- **Fail before publication:** renderer, serializer, manifest validation, artifact collision, or hash failure.
- **No partial final directory:** all writes occur in a staging sibling. On any failure, remove staging best-effort and report diagnostics via the API/CLI. A future debug option may retain failed staging, but it must be visibly named and excluded from successful results.
- **Existing output is an error by default:** v1 should not overwrite prior results. A caller chooses a new directory. This is safer and makes atomic publication portable.

Warnings accumulate and appear in `RunResult`, `reports/quality.md`, `reports/diagnostics.json`, and the provenance manifest. Default warnings do not change exit status; recipe policy can promote selected stable warning codes to errors. Never allow message-text matching.

## Artifact Store and Layout

Recommended successful run layout:

```text
results/run-01/
├── recipe.source.yaml             # exact author-provided bytes
├── recipe.resolved.json           # defaults and resolved operation parameters
├── data/
│   └── cleaned.csv
├── tables/
│   ├── metrics.csv                # normalized scalar metric table
│   └── current_summary.csv        # named analysis table
├── figures/
│   ├── current_trace.png
│   └── current_trace.svg
├── reports/
│   ├── quality.md
│   └── diagnostics.json
└── manifest.json
```

Rules:

- The artifact store allocates all relative paths from validated IDs and a closed set of extensions. Operations cannot pass `../` or absolute paths.
- Every artifact record has a semantic kind, media type, generating plan-step ID, byte size, and SHA-256 digest.
- Write bytes to a staging tree in the same parent as the target. Flush/close every file before hashing. Publish only after all expected artifacts and the manifest validate.
- Filenames are stable and do not include wall-clock time. Users who need multiple executions choose distinct output directories.
- CSV serialization fixes encoding (`UTF-8`), line ending (`\n`), column order, row order, NA token, index inclusion, and float representation. JSON uses sorted keys, UTF-8, explicit separators, and rejects NaN/Infinity.
- Avoid Excel as a result format in v1: it is useful as input, but CSV plus JSON are easier to diff, hash, and reproduce. Add `.xlsx` output later as a convenience artifact, never as the only numeric result.

## Provenance Model

Use a versioned, native JSON manifest that is easy for researchers to read and map it conceptually to W3C PROV:

| LabRecipe record | PROV concept | Examples |
|------------------|--------------|----------|
| Raw source, exact recipe, frame lineage, tables, figures | Entity | SHA-256, size, media type, relative path |
| Overall run and each transform/analysis/render step | Activity | operation name/version, parameters, inputs, outputs, start/end for run |
| LabRecipe and extension distributions | SoftwareAgent | distribution name/version and operation API version |
| Input/output lineage | `used`, `wasGeneratedBy`, `wasDerivedFrom` | source -> cleaned table -> analysis table/figure |

Minimal manifest structure:

```json
{
  "manifest_version": 1,
  "identity": {
    "run_id": "sha256:<content-derived-id>",
    "recipe_sha256": "...",
    "input_sha256": "..."
  },
  "execution": {
    "started_at": "2026-07-14T00:00:00Z",
    "finished_at": "2026-07-14T00:00:03Z",
    "labrecipe_version": "0.1.0",
    "python_version": "...",
    "platform": "...",
    "dependencies": {"numpy": "...", "pandas": "...", "scipy": "..."},
    "random_seed": 20260714
  },
  "source": {},
  "recipe": {},
  "steps": [],
  "artifacts": [],
  "diagnostics": []
}
```

`run_id` is deterministic: hash a domain-separated canonical JSON object containing the raw input hash, resolved recipe hash, LabRecipe version, and every resolved operation provider/version. It is an identity, not a claim that floating-point results are bit-identical across all platforms.

Separate deterministic identity from execution observations. `started_at` and `finished_at` necessarily differ between reruns; scientific artifact content and the `identity` section should remain stable in a fixed environment. Record source paths as recipe-relative logical paths, not machine-specific absolute paths. Do not record usernames, home paths, or environment variables by default.

Step lineage should use deterministic `lineage_id` values derived from the preceding lineage ID plus canonical operation name/version/parameters and declared columns. Call these **lineage identifiers**, not data-content hashes. Final serialized artifacts receive actual byte hashes. A package-owned canonical dataframe content hash can be added later if a cross-version encoding is fully specified and golden-tested; do not use pandas' internal object hash as a long-term public guarantee.

## Error and Warning Model

### Structured Diagnostics

```python
@dataclass(frozen=True)
class Diagnostic:
    code: str                     # e.g. "data.time.not_monotonic"
    severity: Literal["info", "warning", "error"]
    stage: str                    # source, validation, transform ID, etc.
    message: str
    location: str | None          # recipe field path, column, row summary
    hint: str | None
    details: Mapping[str, JsonValue]
```

Codes are stable public identifiers; messages are explanatory and may improve. Do not emit one warning per bad row. Aggregate diagnostics with counts, first few row positions, min/max, and a truncation flag.

Exception hierarchy:

```text
LabRecipeError
├── RecipeError
│   ├── RecipeSyntaxError
│   ├── RecipeValidationError
│   └── UnsupportedRecipeVersionError
├── RegistryError
│   ├── UnknownOperationError
│   ├── OperationConflictError
│   └── ExtensionCompatibilityError
├── SourceError
│   ├── SourceNotFoundError
│   └── SourceFormatError
├── DataValidationError
├── ExecutionError
│   ├── TransformError
│   ├── AnalysisError
│   └── RenderError
└── ArtifactError
    ├── OutputExistsError
    └── PublishError
```

Suggested CLI exit codes: `0` success (including non-promoted warnings), `2` recipe/registry/usage error, `3` source/data/scientific execution error, and `4` render/artifact publication error. Python callers use exceptions and structured diagnostics, not exit codes.

## Deterministic Behavior

Determinism is a package-level policy rather than a single flag:

1. **Configuration:** safe-load, validate, insert documented defaults once, and canonicalize normalized JSON for hashing.
2. **Ordering:** preserve declared column/operation order; explicitly stable-sort data where required; sort group keys and set-derived values before serialization.
3. **Randomness:** stochastic operations require a recipe seed. Derive an operation-specific seed from the run seed and operation ID and pass `numpy.random.Generator`; never use global `numpy.random` state.
4. **Numeric policy:** reject or explicitly handle NaN/Infinity, record dtype conversions, avoid unnecessary down-casts, and document comparison tolerances. BLAS/SciPy/platform differences can produce small floating-point differences even when logic is the same.
5. **Time and locale:** use timezone-aware UTC only for execution metadata. Do not put timestamps in scientific artifact content or filenames. Parse numbers independent of the process locale.
6. **Tables:** fix encoding, newlines, row/column order, NA representation, float formatting, and JSON key order.
7. **Figures:** use a noninteractive backend, package-owned style under `matplotlib.rc_context`, object-oriented figure creation, explicit size/DPI, bundled/default-known font family, fixed SVG `hashsalt`, no current-time metadata, and always close figures. Record Matplotlib/backend/font versions. Raster bytes are guaranteed only within the documented pinned environment; visual regression tests should use tolerances.
8. **Environment:** record LabRecipe, Python, NumPy, pandas, SciPy, Matplotlib, Excel engine, and extension distribution versions. Reproduction instructions should recommend an environment lock file, but LabRecipe should not invent one from an arbitrary live environment.
9. **I/O:** hash original source bytes before parsing. For Excel, require a sheet and record engine/version because engine selection and workbook interpretation can vary.

Define two verification levels in documentation:

- **Byte reproducible:** normalized recipe, CSV/JSON artifacts, and hashes match in the supported pinned environment.
- **Scientifically reproducible:** numeric values match declared tolerances and figures represent the same data across supported platforms, even if font rasterization or floating-point last bits differ.

## Plugin Seam

### Minimal v1 Extension Mechanism

Support transforms and analyses only. Do not expose source, renderer, artifact-store, or provenance replacement plugins in v1; those seams can compromise safety and reproducibility before real use cases exist.

External packages advertise descriptors with Python package entry points:

```toml
[project.entry-points."labrecipe.transforms"]
"vendor.despike" = "labrecipe_vendor:despike_descriptor"

[project.entry-points."labrecipe.analyses"]
"vendor.fit" = "labrecipe_vendor:fit_descriptor"
```

Recipe use must be explicit:

```yaml
extensions:
  - distribution: labrecipe-vendor
    version: ">=1.2,<2"
```

Discovery rules:

1. Enumerate entry points with `importlib.metadata`, sort by group/name/provider, and load only providers explicitly allowed by the recipe or an explicitly constructed Python registry.
2. Require an exact host `api_version`; reject incompatibility before source access.
3. Reject any duplicate operation name, including collisions with built-ins. Never let installation order choose a winner.
4. Validate extension parameters through the descriptor's Pydantic model and record the distribution, distribution version, operation name, implementation version, and normalized parameters.
5. Extension operations obey the same pure contracts and return diagnostics/results. Only the core artifact store writes final artifacts.

Python cannot sandbox an installed plugin. Documentation must state that enabling an extension executes that package's code with the user's permissions. Explicit allow-listing improves auditability; it is not a security boundary.

## Recommended Project Structure

Use a `src` layout so tests exercise the installed package rather than accidentally importing a repository copy:

```text
labrecipe/
├── pyproject.toml
├── README.md
├── LICENSE
├── src/
│   └── labrecipe/
│       ├── __init__.py          # supported re-exports only
│       ├── api.py               # public facade
│       ├── cli.py               # thin CLI adapter
│       ├── recipe.py            # YAML loading and typed recipe models
│       ├── planning.py          # semantic validation and fixed-stage plan
│       ├── models.py            # frame/result/artifact value models
│       ├── diagnostics.py       # diagnostics and exception hierarchy
│       ├── hashing.py           # canonical JSON, SHA-256, seed derivation
│       ├── registry.py          # descriptors, built-ins, entry-point discovery
│       ├── sources.py           # CSV/TSV/Excel adapters
│       ├── inspection.py        # profiling and dataset validation
│       ├── engine.py            # orchestration only
│       ├── transforms/
│       │   ├── __init__.py
│       │   ├── missing.py
│       │   ├── smooth.py
│       │   ├── normalize.py
│       │   └── baseline.py
│       ├── analyses/
│       │   ├── __init__.py
│       │   ├── summary.py
│       │   ├── correlation.py
│       │   ├── anomaly.py
│       │   └── change_point.py
│       ├── rendering.py         # table, figure, and report rendering
│       ├── artifacts.py         # staging layout and atomic publication
│       ├── provenance.py        # manifest models and builder
│       └── resources/
│           ├── recipe.schema.json
│           └── labrecipe.mplstyle
├── tests/
│   ├── unit/                    # mirrors modules; tiny synthetic frames
│   ├── contract/                # every registered operation and plugin seam
│   ├── integration/             # source -> plan -> staged artifacts
│   ├── golden/                  # normalized recipes/manifests/tables
│   └── data/                    # small, documented CSV/TSV/XLSX fixtures
├── examples/
│   ├── time_series/
│   └── parameter_sweep/
└── docs/
```

### Structure Rationale

- **Coarse modules first:** `engine.py`, `artifacts.py`, and `provenance.py` should begin as modules, not nested frameworks. Split them only when independent concepts are proven.
- **Operations by scientific concern:** transforms and analyses are naturally extensible and benefit from focused unit tests. Each file contains both parameter model and implementation so behavior and configuration evolve together.
- **Contracts outside operations:** core models and registry protocols cannot import built-ins; this prevents cycles and makes fake operations easy in tests.
- **Resources packaged with code:** the exact JSON Schema and plotting style used by a release travel with the wheel.
- **Mirrored tests:** pure operation tests dominate; integration tests verify orchestration and publication without requiring a second implementation.

## Architectural Patterns

### Pattern 1: Functional Core, Imperative Shell

**What:** Recipe compilation, checks, transforms, analyses, and manifest construction are pure or controlled functions; source reads and artifact writes live at the boundary.

**When to use:** Always. Scientific computations should be runnable on a tiny in-memory dataframe without CLI, YAML, or disk setup.

**Trade-offs:** Passing explicit context and result objects creates more types than a notebook script, but it makes mutation, randomness, warnings, and provenance observable.

```python
outcome = transform(snapshot, params, operation_context)
assert_frame_equal(snapshot.data_for_test(), original)  # contract test
```

### Pattern 2: Registry of Typed Operations

**What:** A recipe names an operation; the registry supplies its parameter schema, callable, version, and requirements.

**When to use:** For every transform and analysis. The same path handles built-ins and extensions.

**Trade-offs:** Dynamic extension parameters require a second semantic validation pass after registry resolution. That is preferable to accepting untyped `dict[str, Any]` throughout the engine.

### Pattern 3: Append-Only Snapshot Lineage

**What:** Every transform returns a new logical frame snapshot and provenance step. Raw data and earlier states are never edited.

**When to use:** Throughout the transform sequence.

**Trade-offs:** Copying data costs memory. For v1's local single-dataset scope, transparency is more valuable. Later, internal structural sharing may be introduced without changing the contract.

### Pattern 4: Transactional Artifact Publication

**What:** Generate a complete run in a sibling staging directory, validate and hash it, then publish once.

**When to use:** Every `run_recipe` execution.

**Trade-offs:** Requires enough disk for the staged run and disallows convenient in-place updates. It prevents results that look complete but combine old and new artifacts.

## Data Flow

### Request Flow

```text
User recipe/command
    │
    ▼
API facade ──> safe YAML ──> typed Recipe ──> registry/semantic validation
    │                                                   │
    │                                                   ▼
    │                                            ExecutionPlan
    │                                                   │
    ▼                                                   ▼
Source bytes ──hash──> adapter ──> FrameSnapshot ──> inspect/check
                                                        │
                                                        ▼
                                           ordered FrameSnapshots
                                                        │
                                     ┌──────────────────┴──────────────┐
                                     ▼                                 ▼
                              AnalysisResults                    final frame
                                     └──────────────────┬──────────────┘
                                                        ▼
                                             staged artifact bytes
                                                        │
                                             hashes + manifest model
                                                        │
                                                        ▼
                                             atomic run publication
```

### State Management

There is no global mutable run state. `RunContext` owns one recipe, registry, diagnostic collector, operation-scoped RNG factory, provenance builder, and staging store. It is created by `run_recipe`, passed explicitly, and discarded after publication/failure. Matplotlib settings use a context manager; NumPy randomness uses per-operation generators; pandas snapshots are engine-owned.

### Key Data Flows

1. **Recipe to plan:** Author YAML becomes a frozen typed model, then a fully resolved plan. All defaults and provider versions become visible before data execution.
2. **Raw data to cleaned data:** Source bytes are hashed, parsed once, inspected, validated, and transformed in declared order. No output renderer can alter the dataframe.
3. **Frame to scientific results:** Analyses consume the same final snapshot and return typed values/tables, allowing independent unit tests and unambiguous lineage.
4. **Results to artifacts:** Serializers/renderers create stable bytes in staging. Artifact hashes feed the manifest; the complete tree is published once.
5. **Diagnostics:** Every phase appends structured diagnostics to one collector. Policy promotion is evaluated at phase boundaries, and the same records appear in API, CLI, reports, and provenance.

## Dependency-Aware Build Order

| Order | Build | Depends on | Incremental verification gate |
|------:|-------|------------|-------------------------------|
| 1 | Package skeleton, `diagnostics`, immutable value models, canonical JSON/SHA-256 helpers | Standard library, Pydantic | Wheel imports only from `src`; model/hash golden tests pass on all OSes |
| 2 | Typed recipe models and safe loader | 1 | Valid/invalid recipe fixtures; unknown keys rejected; normalized JSON and generated schema golden tests |
| 3 | Operation descriptors, in-process registry, semantic validator, plan compiler | 1-2 | Fake transform/analysis resolve; missing inputs, duplicate IDs, overwrite, and bad params fail before I/O |
| 4 | CSV/TSV adapters, inspector, and dataset validator | 1-3, pandas | Fixtures cover encodings, delimiters, missing/dtypes, duplicates, sorting, regular/irregular sampling; raw byte hashes match |
| 5 | Staging artifact store and manifest skeleton | 1-3 | Simulated failure leaves no final directory; collision/traversal tests; artifact hash and manifest schema tests |
| 6 | One vertical transform slice (missing handling, then baseline/normalization/smoothing) | 3-5, NumPy/SciPy | Each operation has mutation, parameter boundary, units/column-lineage, warning, and numeric-reference tests |
| 7 | Summary/correlation then anomaly/change-point candidate analyses | 3-6 | Known synthetic signals and published/simple reference cases; false-condition and missing-data tests |
| 8 | Stable table serialization, quality report, then Matplotlib renderer | 5-7 | CSV/JSON byte golden tests; figure semantic and tolerant image tests; no leaked figures/global rc changes |
| 9 | End-to-end engine and public API | 2-8 | Two complete examples reproduce artifact inventory, values, lineage, diagnostics, and hashes |
| 10 | Thin CLI and console entry point | 9 | API/CLI parity tests and exit-code snapshots on macOS/Linux/Windows |
| 11 | Excel input adapter with explicit sheet/engine | 4, 9 | Small `.xlsx` fixtures, missing-sheet/type/date cases, engine version in manifest |
| 12 | Explicit entry-point extension discovery | 3, 9 | Temporary test distribution; allow-list/version/API/collision/import-failure contract tests |

This order proves the risky contracts early. The first end-to-end path can ship with CSV/TSV, one transform, one summary, one line figure, and full provenance; breadth is then added without revising the engine.

## Scaling Considerations

Scale by dataset and batch count, not web users:

| Scale | Architecture adjustment |
|-------|-------------------------|
| One file, up to roughly memory-safe millions of rows | Current single-process pandas model; correctness-first snapshot copies; report peak memory guidance |
| Files approach RAM limits | Add preflight file-size estimates, select columns/dtypes early, allow transform implementations to reuse arrays only behind mutation tests; consider optional Parquet artifacts |
| Many independent recipes | Run separate `labrecipe run` processes under an external task runner; each run remains isolated and deterministic |
| Data larger than one machine or cross-run workflow graphs | Separate future backend/project; do not distort v1 contracts with distributed schedulers |

### Scaling Priorities

1. **First bottleneck — memory:** multiple dataframe snapshots and analyses. Measure peak memory; reduce copies only while preserving immutable semantics.
2. **Second bottleneck — repeated parsing/rendering:** consider content-addressed cache only after provenance and invalidation rules are stable. A cache hit must be recorded and must never ignore provider/dependency versions.
3. **Not a v1 bottleneck — orchestration:** internal parallelism can reorder warnings and stress BLAS/RNG determinism. Prefer process-level parallelism across independent recipes.

## Anti-Patterns

### General DAG Engine Too Early

**What people do:** Model every column, metric, and figure as arbitrary nodes with implicit dependencies.

**Why it's wrong:** It hides the scientifically important preprocessing order and creates scheduling, caching, invalidation, and provenance complexity before use cases require it.

**Do this instead:** Ordered transform chain plus controlled analysis/render fan-out; compile and display the fixed plan.

### In-Place Dataframe Cleaning

**What people do:** Pass one mutable dataframe through functions that overwrite columns, drop rows, and suppress warnings.

**Why it's wrong:** Earlier state cannot be inspected, operation contracts are unclear, and failed runs can leave partially modified objects.

**Do this instead:** Engine-owned snapshots, explicit inputs/outputs, no inplace operations, and mutation contract tests.

### Untyped Parameter Bags

**What people do:** Carry YAML dictionaries into SciPy/pandas with `**params`.

**Why it's wrong:** Misspellings may be ignored or fail late, coercions become invisible, and a recipe cannot be validated or documented independently.

**Do this instead:** One parameter model per operation, forbid unknown keys, normalize defaults before execution, and record normalized parameters.

### Hidden “Helpful” Corrections

**What people do:** Automatically sort time, interpolate gaps, drop duplicates/NaNs, or choose a smoothing window.

**Why it's wrong:** These operations alter experimental interpretation and cannot be reconstructed from the author recipe.

**Do this instead:** Inspection reports anomalies; recipes explicitly request corrective transforms and policies.

### Global Scientific State

**What people do:** Use global NumPy seed, `pyplot` state, user's Matplotlib config, process locale, or current directory.

**Why it's wrong:** Results depend on call order and machine configuration, and parallel tests interfere.

**Do this instead:** Per-run context, per-operation generators, `rc_context`, explicit paths/locale-independent parsing.

### Direct Output Writes

**What people do:** Let every operation choose filenames and write as soon as it finishes.

**Why it's wrong:** Paths can collide or escape, provenance becomes incomplete, and failures publish mixed partial results.

**Do this instead:** Operations return values; a single artifact store stages, hashes, validates, and publishes.

### Ambient Plugin Discovery

**What people do:** Import every installed plugin and let the last registration win.

**Why it's wrong:** Installing an unrelated package can change a recipe's behavior, import order becomes significant, and collisions are silent.

**Do this instead:** Explicit extension allow-list, sorted entry-point discovery, compatibility checks, fatal collisions, provider versions in provenance.

## Integration Points

### External Libraries and Services

No external service is required; core analysis must work offline.

| Dependency | Integration pattern | Boundary notes |
|------------|---------------------|----------------|
| NumPy | Arrays, numeric primitives, operation-scoped `Generator` | Pass generator explicitly; record version/seed |
| pandas | Source parsing and in-memory tabular representation | Pin/document supported range; avoid internal hashes as public format |
| SciPy | Explicit statistical/signal algorithms behind typed operations | Record exact function-relevant parameters and version |
| Matplotlib | Renderer adapter only, object-oriented API under local style context | No scientific calculation hidden in plotting code |
| PyYAML | Authoring-format parser only | Use `safe_load`, one document, no custom constructors |
| Pydantic v2 | Recipe/manifest/result validation and JSON Schema | `extra="forbid"`; distinguish syntactic and semantic validation |
| Excel engine (for example `openpyxl`) | Optional source adapter selected explicitly | Record engine/version and sheet; keep core CSV/TSV path independent |
| Python package metadata | Discover explicitly requested extensions | `importlib.metadata.entry_points`; collision and API checks |

### Internal Boundaries

| Boundary | Communication | Rule |
|----------|---------------|------|
| CLI ↔ API | Function calls and typed exceptions/results | CLI contains no defaults or analysis logic |
| Recipe ↔ planner | Frozen models | Planner may resolve but not mutate author model |
| Planner ↔ registry | Descriptor lookup and parameter validation | All operations resolved before source read |
| Source ↔ engine | `LoadedDataset` / initial snapshot | Source adapter performs no cleaning beyond explicit parse options |
| Engine ↔ transform | Snapshot, typed params, controlled context | New snapshot + diagnostics; no writes |
| Engine ↔ analysis | Final snapshot, typed params, controlled context | Typed result + diagnostics; no mutation/writes |
| Results ↔ rendering | Named tables/metrics and figure specs | Renderer cannot change scientific values |
| Engine ↔ provenance | Structured step/outcome observations | Operations do not serialize provenance directly |
| Rendering/provenance ↔ artifact store | Stable bytes plus metadata | Store exclusively owns paths and publication |

## Sources

Primary and official documentation consulted:

- [Pydantic models](https://docs.pydantic.dev/latest/concepts/models/) — typed validation, nested models, `extra="forbid"`, serialization, JSON Schema, and the limits of frozen models.
- [Pydantic strict mode](https://docs.pydantic.dev/latest/concepts/strict_mode/) and [discriminated unions](https://docs.pydantic.dev/latest/concepts/unions/#discriminated-unions) — avoiding accidental coercion and modeling operation/source variants.
- [Pydantic JSON Schema](https://docs.pydantic.dev/latest/concepts/json_schema/) — generating an editor/tool-consumable schema from recipe models.
- [PyYAML documentation](https://pyyaml.org/wiki/PyYAMLDocumentation) — `safe_load` restricts construction to standard/simple objects; ordinary `load` is inappropriate for untrusted recipes.
- [pandas I/O API](https://pandas.pydata.org/pandas-docs/stable/reference/io.html) and [`pandas.read_excel`](https://pandas.pydata.org/docs/reference/api/pandas.read_excel.html) — supported table readers and explicit Excel sheet/engine concerns.
- [NumPy random sampling](https://numpy.org/doc/stable/reference/random/index.html) and [`SeedSequence`](https://numpy.org/doc/stable/reference/random/bit_generators/generated/numpy.random.SeedSequence.html) — seeded generators and reproducible random streams.
- [Matplotlib style sheets and `rcParams`](https://matplotlib.org/stable/users/explain/customizing.html) — isolating package plotting style with runtime contexts rather than ambient user configuration.
- [Python `hashlib`](https://docs.python.org/3/library/hashlib.html) — portable SHA-256 hashing of source and artifact bytes.
- [Python Packaging User Guide: creating and discovering plugins](https://packaging.python.org/en/latest/guides/creating-and-discovering-plugins/) and [entry-point specification](https://packaging.python.org/en/latest/specifications/entry-points/) — metadata-based extension discovery.
- [Python Packaging User Guide: src layout](https://packaging.python.org/en/latest/discussions/src-layout-vs-flat-layout/) — preventing accidental imports from the repository tree during packaging/tests.
- [W3C PROV Data Model](https://www.w3.org/TR/prov-dm/) — provenance entities, activities, agents, generation, usage, and derivation.

---
*Architecture research for: LabRecipe*
*Researched: 2026-07-14*
