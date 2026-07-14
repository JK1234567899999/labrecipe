# Stack Research

**Domain:** Recipe-driven, reproducible analysis of local experimental time-series and parameter-sweep data
**Researched:** 2026-07-14
**Overall confidence:** HIGH for the core, packaging, test, documentation, CI, release, and security stack; MEDIUM for optional change-point and legacy-Excel integrations

## Executive Recommendation

Build LabRecipe as a pure-Python, `src/`-layout package with one pandas/NumPy execution engine, validated YAML recipes, explicit units, and deterministic file outputs. Use `pyproject.toml`/PEP 621 with Hatchling as the build backend and uv as the maintainer environment and lockfile tool. Publish a small runtime core and place Excel, Parquet, advanced statistics, baseline algorithms, and HTML reports behind named extras.

The current project constraint of Python 3.10+ should be changed to **Python 3.12+**. Python 3.10 reaches end of support in October 2026; Scientific Python SPEC 0 already recommended dropping Python 3.11; and the current NumPy 2.5.1, SciPy 1.18.0, and Sphinx 9.1.0 releases require Python 3.12. Supporting 3.10/3.11 would force a second, older dependency lane before the first release and would substantially expand the test matrix.

Use lower bounds, not exact pins or speculative upper caps, in published package metadata. Commit `uv.lock` and pin developer tools in the lock for maintainers and CI. A library consumer's solver must remain free to select compatible transitive dependencies, while every LabRecipe run records the versions it actually used.

## Recommended Stack

### Core Technologies

| Technology | Published requirement | 2026-07-14 reference lock | Purpose | Why recommended | Confidence |
|---|---:|---:|---|---|---|
| CPython | `>=3.12` | 3.14.6 current; develop with 3.13; test 3.12–3.14 | Runtime | 3.12 is the oldest sensible greenfield baseline under SPEC 0 and runs every current core dependency. Setting Ruff's target and package syntax to 3.12 prevents accidental use of newer syntax. | HIGH |
| NumPy | `>=2.2` | 2.5.1 | Numeric arrays and deterministic vectorized kernels | It is the common array contract shared by pandas, SciPy, Matplotlib, Pint, and domain extensions. The lower bound follows the July 2026 SPEC 0 window; the latest release requires Python 3.12. | HIGH |
| pandas | `>=3.0.3,!=3.0.4` | 3.0.3 | Tabular ingestion, dtype inspection, time indexing, joins, grouped sweeps, CSV/TSV output | Local experimental data are naturally tabular. pandas gives transparent column/index semantics and the widest scientific interoperability. `3.0.4` is explicitly excluded because PyPI yanked it after reported datetime-related segmentation faults. | HIGH |
| SciPy | `>=1.15` | 1.18.0 | Filtering, smoothing, interpolation, signal metrics, descriptive/inferential statistics, optimization | `scipy.signal` and `scipy.stats` cover the required common algorithms with documented parameters, avoiding bespoke numerical code. The lower bound follows SPEC 0; current 1.18 requires Python 3.12. | HIGH |
| Matplotlib | `>=3.10` | 3.11.0 | Publication-ready static plots in PNG, SVG, and PDF | It is the stable, scriptable plotting layer used across Scientific Python and exposes every style choice needed for reproducible figures. Keep one project style sheet and write figures headlessly with the Agg backend in CI. | HIGH |
| Pydantic | `>=2.13` | 2.13.4 | Recipe schema, strict validation, actionable errors, generated JSON Schema | Recipe validation is part of the scientific contract. Use frozen models, `extra="forbid"`, explicit discriminated step types, finite-number validation, and a required `schema_version`; this catches misspelled parameters instead of silently changing an analysis. | HIGH |
| PyYAML | `>=6.0.3` | 6.0.3 | YAML syntax layer for recipes | It is small and ubiquitous. Parse only with `yaml.safe_load`; retain the original recipe bytes and hash a separately normalized Pydantic/JSON representation. YAML must not be the internal execution model. | HIGH |
| Pint | `>=0.25.3` | 0.25.3 | Unit parsing, dimensional checks, and explicit conversions | Units are central experimental metadata. Use one package-wide `UnitRegistry`, keep dataframe numeric columns numeric, store units in LabRecipe metadata, and convert only at declared recipe steps. This avoids `object` columns and `pint-pandas` coupling. | HIGH |
| Click | `>=8.4` | 8.4.2 | Thin CLI over the shared Python engine | Click is mature, typed, cross-platform, and lighter than a Rich/Typer stack. Commands should parse paths/options and call the same engine as the public API; no analysis logic belongs in command callbacks. | HIGH |
| Python standard library | Python 3.12+ | same as runtime | Provenance, hashing, JSON, paths, timestamps, logging, atomic file operations | `hashlib`, `json`, `pathlib`, `datetime`, `platform`, `importlib.metadata`, `logging`, and `tempfile` are sufficient for a transparent manifest. A generic provenance framework would add vocabulary and serialization weight without improving v1 replayability. | HIGH |
| Hatchling | `>=1.31` in `[build-system]` | 1.31.0 | PEP 517 build backend for wheel/sdist | It is standards-compliant, small, and sufficient for a pure-Python `src/` package. PEP 621 metadata stays tool-neutral. Use an explicit package version at first; add VCS-derived versioning only if manual version drift becomes a real problem. | HIGH |
| uv | maintainer tool, not runtime | 0.11.28 | Python installation, dependency resolution, universal lock, exact sync, command runner | `uv.lock` plus `uv sync --locked` gives fast, consistent contributor and CI environments. It does not leak into the runtime API and does not replace the per-run provenance manifest. | HIGH |

### Required Runtime Dependency Policy

The published core should contain only:

```toml
[build-system]
requires = ["hatchling>=1.31"]
build-backend = "hatchling.build"

[project]
requires-python = ">=3.12"
dependencies = [
  "numpy>=2.2",
  "pandas>=3.0.3,!=3.0.4",
  "scipy>=1.15",
  "matplotlib>=3.10",
  "pydantic>=2.13",
  "PyYAML>=6.0.3",
  "Pint>=0.25.3",
  "click>=8.4",
]
```

Do not make Jupyter, Excel readers, PyArrow, Statsmodels, templating, or domain-specific algorithms mandatory. The core install is already wheel-heavy because NumPy/SciPy/pandas/Matplotlib are compiled; every additional compiled runtime dependency raises the chance of failures on unusual lab machines.

### Supporting Libraries and Optional Extras

| Extra / library | Requirement | Verified current | Purpose | When to use and caveats | Confidence |
|---|---:|---:|---|---|---|
| `excel`: openpyxl | `>=3.1.5` | 3.1.5 | Read `.xlsx`/`.xlsm` through pandas | Make this the default Excel engine because it is mature and pure Python. Set `engine="openpyxl"` explicitly in the recipe/manifest; never rely on pandas engine auto-selection. | HIGH |
| `excel`: defusedxml | `>=0.7.1` | 0.7.1 | XML entity-expansion protection for openpyxl | Install with openpyxl and impose file-size, sheet-count, row-count, and column-count limits. openpyxl warns that it does not guard against XML bombs by default. | HIGH |
| `parquet`: PyArrow | `>=25` | 25.0.0 | Typed, compact Parquet output | Use only when users request Parquet or large intermediate tables. It is a large compiled dependency; CSV plus a JSON schema/manifest remains the universal v1 output. Record Arrow version and writer options because logical-type behavior can change. | HIGH |
| `html-report`: Jinja2 | `>=3.1.6` | 3.1.6 | Self-contained HTML quality report | Keep Markdown and JSON reports in core. Add Jinja2 for styled HTML, use autoescape, ship package-owned templates, and never execute recipe-provided templates. Avoid PDF conversion in v1. | HIGH |
| `baseline`: pybaselines | `>=1.2.1` | 1.2.1 | Published baseline-correction algorithms | Use for spectroscopy-like baselines. Recipes must name the algorithm and every effective parameter and preserve the estimated baseline as an output column. Do not select an algorithm automatically. | HIGH |
| `stats`: statsmodels | `>=0.14.6` | 0.14.6 | Regression, robust models, confidence intervals, diagnostics | Add only when SciPy's tests and descriptive statistics are insufficient. It adds compiled code and formula/Patsy concepts; expose a small explicit adapter rather than the entire API. | HIGH |
| `uncertainty`: uncertainties | `>=3.2.3` | 3.2.3 | Analytic uncertainty propagation | Use when recipes declare independent/correlated measurement uncertainty. Keep nominal value and standard uncertainty as separate serializable columns; do not store opaque Python objects in cleaned data. | HIGH |
| `changepoint`: ruptures | `>=1.1.10; python_version<'3.14'` | 1.1.10 | Offline change-point algorithms such as PELT and binary segmentation | Optional only. The current release declares Python `<3.14`, so it cannot be a core dependency in a 3.12–3.14 package. Provide a simple SciPy/NumPy change-score candidate in core and enable ruptures adapters only on supported interpreters until upstream adds 3.14. | MEDIUM |
| python-calamine | alternative, not a default extra yet | 0.8.2 | Fast Rust-backed `.xls/.xlsx/.xlsb/.ods` reader | Consider when legacy formats become a validated requirement. It is beta, wheel/platform dependent, and skips leading empty areas by default, which can alter the apparent sheet layout unless explicitly disabled. | MEDIUM |
| xarray | do not add in v1 | 2026.7.0 | Labeled N-D arrays | Add later only for genuinely multidimensional experiments (image stacks, spatial grids, NetCDF/HDF workflows). A time/sweep table does not justify a second data model. | HIGH |

Suggested extras:

```toml
[project.optional-dependencies]
excel = ["openpyxl>=3.1.5", "defusedxml>=0.7.1"]
parquet = ["pyarrow>=25"]
html-report = ["Jinja2>=3.1.6"]
baseline = ["pybaselines>=1.2.1"]
stats = ["statsmodels>=0.14.6"]
uncertainty = ["uncertainties>=3.2.3"]
changepoint = ["ruptures>=1.1.10; python_version<'3.14'"]
```

Do not publish an indiscriminate `all` extra initially. It would fail on Python 3.14 because of ruptures and would encourage installation of large, unused binary packages.

### Development Tools

| Tool | Verified version | Purpose | Prescriptive use | Confidence |
|---|---:|---|---|---|
| uv | 0.11.28 | Environment and lock management | Commit `uv.lock`; CI runs `uv sync --locked --all-groups` and `uv run --frozen ...`. Update dependencies in reviewed PRs, never implicitly during a scientific run. | HIGH |
| Ruff | 0.15.21 | Formatter, imports, lint, selected security rules | Pin in the lock, set `target-version="py312"`, use `ruff format --check` and `ruff check`, and enable at least E/F/I/UP/B/SIM/RUF plus targeted S rules. It replaces Black, isort, and Flake8 for this project. | HIGH |
| mypy | 2.3.0 | Static typing | Run strict checking on `src/labrecipe`; use `numpy.typing` and narrow public protocols. Treat pandas typing pragmatically at boundaries rather than spreading `Any`. | HIGH |
| pandas-stubs | 3.0.3.260530 | pandas type information | Keep the stub release aligned with the pandas 3.0 minor series. It is a development dependency only. | HIGH |
| pytest | 9.1.1 | Test runner | Unit-test pure transforms; integration-test API/CLI equivalence and complete output directories; test the built wheel, not only an editable checkout. | HIGH |
| Hypothesis | 6.156.6 | Property-based tests | Generate arrays/dataframes with NaN, infinities, duplicate/unsorted axes, constant series, extreme scales, and tiny sample counts. Check invariants such as length, monotonicity, unit dimensionality, and no mutation of inputs. | HIGH |
| pytest-cov | 7.1.0 | Coverage | Measure branches and fail on regressions, but prioritize scientifically meaningful edge cases over a cosmetic percentage. | HIGH |
| pytest-mpl | 0.19.0 | Figure regression tests | Use a small set of same-platform golden images with tolerances. Also test figure structure/data directly; pixel equality across OS/font stacks is not a valid scientific invariant. | HIGH |
| pre-commit | 4.6.0 | Local quality hooks | Run Ruff, basic whitespace/TOML/YAML checks, and lightweight secret checks. CI remains authoritative. | HIGH |
| build | 1.5.1 | Standards-based wheel/sdist build | Build both artifacts in an isolated job and install/test the wheel in a clean environment. | HIGH |
| Twine | 6.2.0 | Distribution metadata check/fallback upload | Use `twine check dist/*`; do not store a PyPI token or use Twine for normal CI publishing because Trusted Publishing is safer. | HIGH |
| towncrier | 25.8.0 | Contributor-friendly changelog fragments | Require user-visible/API/scientific-behavior changes to include a fragment; render the changelog at release. | MEDIUM |
| Sphinx | 9.1.0 | Versioned API and narrative documentation | Build docs on Python 3.12+, enable `nitpicky`, treat warnings as errors, and run link checking on a schedule. | HIGH |
| MyST-Parser | 5.1.0 | Markdown authoring in Sphinx | Lets tutorials use Markdown while retaining Sphinx cross-references, API docs, math, and multiple output formats. | HIGH |
| PyData Sphinx Theme | 0.20.0 | Scientific-project documentation theme | Familiar to scientific users and accessible; pin with the docs environment because themes can change layout. | HIGH |
| pip-audit | 2.10.1 | Known-vulnerability audit | Audit the locked base and every optional-extra environment; generate CycloneDX JSON as a release artifact when useful. Never use `--fix` in CI. | HIGH |
| zizmor | 1.26.1 | GitHub Actions security analysis | Scan workflows for expression injection, excessive permissions, credential persistence, and unpinned actions. | HIGH |

Recommended development groups are `test`, `lint`, `docs`, `security`, and `release`. Pin behavior-changing developer tools in `uv.lock`; published runtime lower bounds stay in `[project.dependencies]`.

## Architecture and Reproducibility Patterns

### One engine, thin adapters

Use an internal pipeline shaped approximately as:

```text
path + recipe bytes
  -> bounded/safe file reader
  -> raw DataFrame + inspection report
  -> validated immutable Recipe model
  -> ordered pure transformations
  -> metrics/statistics/figures
  -> atomic output directory + provenance manifest
```

The public Python API and Click CLI must call the same engine and receive the same result object. Each transformation should accept data plus an immutable parameter model and return new data plus structured warnings/diagnostics. Avoid hidden global configuration, implicit inplace mutation, or notebook-only state.

### Canonical data model

- Use pandas `DataFrame` for table/labels and NumPy arrays inside numerical kernels.
- Require recipes to declare column roles (independent/time, signal/response, grouping, uncertainty) and unit strings. Do not infer scientific roles from column names.
- Keep unit metadata separate from numeric dtypes. Validate dimensions with one Pint registry; record original unit, target unit, scale/offset conversion, and output column.
- Treat the raw file as immutable. Preserve source row numbers where practical and write derived columns with explicit names.
- Never silently interpolate, sort, deduplicate, coerce non-numeric values, drop rows, or repair sampling. Inspection reports candidates; recipes authorize transformations.

### Output and provenance contract

Core output should be ordinary, inspectable files: cleaned CSV, metrics CSV/JSON, report Markdown, figures PNG plus SVG/PDF when requested, the original recipe, normalized recipe JSON, warnings JSON, and `manifest.json`. Optional Parquet/HTML are additive.

The manifest should contain at least:

- manifest and recipe schema versions;
- SHA-256 and byte size of every input plus the original recipe;
- normalized recipe and its SHA-256;
- LabRecipe, Python, NumPy, pandas, SciPy, Matplotlib, Pint, reader, and optional-adapter versions from `importlib.metadata`;
- UTC start/end timestamps, OS/architecture, locale/time zone, and relevant BLAS/build information;
- input parsing options (encoding, delimiter, decimal/thousands convention, sheet, engine, header rows, NA tokens, dtype/date policy);
- every transformation in order with effective parameters, input/output columns, row counts, warnings, and random seed if applicable;
- output file hashes and a run status.

Write to a temporary sibling directory and atomically rename only after success. Serialize JSON with stable key ordering and explicit handling for non-finite numbers; do not claim byte-identical floating-point or raster output across BLAS libraries, CPUs, Matplotlib/font stacks, or OSes. Numeric tests should use documented tolerances, while hashes establish file identity.

### Deterministic scientific defaults

- Use `numpy.random.default_rng(seed)` and require/record a seed for stochastic methods; never depend on global RNG state.
- Specify filter type/order/cutoff, sampling frequency, padding, phase behavior, window, boundary mode, and NaN policy in the recipe and report.
- Prefer second-order-section filters and zero-phase application only when scientifically appropriate; never choose them silently.
- Record degrees of freedom, alternative hypothesis, confidence level, correction method, and sample counts for statistics.
- Save Matplotlib figures with a package style sheet, explicit size/DPI/layout, fixed metadata, and controlled fonts. SVG paths improve cross-machine appearance; editable SVG text trades that for installed-font dependence.

## Installation and Maintainer Workflow

```bash
# Install uv separately using the official installer/package manager, then:
uv python install 3.13
uv sync --locked --all-groups

# Fast local checks
uv run --frozen ruff format --check .
uv run --frozen ruff check .
uv run --frozen mypy src/labrecipe
uv run --frozen pytest

# Build and test distributions
uv run --frozen python -m build
uv run --frozen twine check dist/*

# User installs
python -m pip install labrecipe
python -m pip install "labrecipe[excel,baseline]"
```

Commit `.python-version` (3.13 is a mature contributor default), `pyproject.toml`, and `uv.lock`. CI must use `--locked`/`--frozen`, while a scheduled dependency-update job may run `uv lock --upgrade` and open a normal reviewed PR.

## CI, Release, and Security

### GitHub Actions matrix

- Pull requests: Ubuntu/Python 3.13 runs Ruff, mypy, unit/integration tests, docs warnings-as-errors, build, wheel install, `twine check`, and manifest reproducibility tests.
- Compatibility matrix: Python 3.12, 3.13, and 3.14 on Ubuntu; Python 3.13 on macOS and Windows. Add minimum-dependency and all-extras jobs. Keep ruptures out of the Python 3.14 extra job until compatible.
- Nightly/scheduled: latest compatible dependencies, link check, pip-audit for base and extras, and optional pre-release Python/dependency smoke tests that are allowed to fail but open actionable issues.
- Pin third-party actions to full commit SHAs with version comments. Current major lines verified during research are `actions/checkout` v6, `actions/setup-python` v6, `astral-sh/setup-uv` v8, and `pypa/gh-action-pypi-publish` v1.14.0. Dependabot may propose SHA updates.
- Give normal CI only `contents: read`; do not expose release permissions to pull-request jobs, especially forked PRs.

### Release path

1. Merge changelog/version PR and create a signed, protected `vX.Y.Z` tag.
2. A build job checks out the exact tag, builds one sdist and one pure-Python wheel, checks both, installs/tests the wheel, and uploads immutable workflow artifacts.
3. A separate GitHub-hosted publish job downloads only those artifacts, has `id-token: write`, uses a protected `pypi` environment, and invokes PyPI Trusted Publishing once.
4. Enable PyPI attestations (the official publish action enables them by default), create a GitHub release with hashes/changelog, and archive a release on Zenodo if a DOI/citation workflow is desired.

Use no long-lived PyPI API token. Enable mandatory 2FA, protected tags/environments, branch protection, Dependabot, secret scanning where available, and a `SECURITY.md` with a private disclosure channel. Run `pip-audit` and GitHub dependency review, and scan workflow YAML with zizmor. Pinning actions and minimizing job permissions are more valuable here than adding Bandit as a second noisy Python linter.

## Alternatives Considered

| Recommended | Alternative | Use the alternative when | Why it is not the default | Confidence |
|---|---|---|---|---|
| pandas | Polars | Files are demonstrably too large for pandas memory and a separate engine can be validated | Different lazy/eager, dtype, missing-value, and expression semantics undermine a single transparent recipe contract. | HIGH |
| pandas | xarray | Data are truly N-D with named dimensions/coordinates | Adds a second data model for no benefit to ordinary time-series/sweep tables. | HIGH |
| NumPy/SciPy | JAX/CuPy | GPU acceleration or differentiable programming is an explicit later requirement | Device/backend behavior and compilation add large reproducibility and packaging surfaces for small local datasets. | HIGH |
| Click | Typer 0.26.8 | The CLI becomes large and type-derived commands materially reduce maintenance | Typer is still classified beta and adds abstraction/dependencies; LabRecipe needs a small stable CLI. | MEDIUM |
| PyYAML + Pydantic | ruamel.yaml | LabRecipe must round-trip and edit users' YAML while preserving comments/style | Recipe execution needs safe parsing and validation, not an in-place YAML editor. | HIGH |
| Hatchling | setuptools | Native extensions, unusual build hooks, or an existing setuptools ecosystem is introduced | Hatchling has less configuration surface for a pure-Python package; setuptools itself is not deprecated. | HIGH |
| uv | Poetry/PDM | An organization has already standardized and trained contributors on one | Adding a second resolver/lock format fragments contributor instructions. PEP 621 keeps a later switch possible. | HIGH |
| openpyxl | python-calamine | Fast or legacy `.xls/.xlsb/.ods` reading is required and wheels exist for all targets | Calamine is beta and has layout-affecting defaults; openpyxl is the mature `.xlsx` path tested by pandas. | MEDIUM |
| Markdown/HTML | WeasyPrint/Pandoc PDF | A validated PDF report is a funded requirement with controlled build images | Native/system dependencies and font engines make cross-platform support and exact layout much harder. | HIGH |
| simple manifest JSON | W3C PROV/RO-Crate library | Interchange with an institutional provenance repository is required | A local single-dataset v1 needs exact replay fields more than a generic graph vocabulary. | HIGH |

## What NOT to Use

| Avoid | Why | Use instead |
|---|---|---|
| Python 3.10/3.11 in the main support matrix | They force older scientific/docs stacks and multiply CI combinations; Python 3.10 reaches EOL in 2026. | Python `>=3.12`, with a separately funded legacy lane only if real users require it. |
| `setup.py` as project configuration | Programmatic metadata obscures the build and duplicates modern standards. | PEP 621 `pyproject.toml` with Hatchling. |
| Exact runtime pins in `[project.dependencies]` | They make LabRecipe hostile to shared scientific environments and do not reproduce a user's actual run. | Compatible lower bounds, a committed maintainer lock, and per-run installed-version provenance. |
| Broad speculative upper caps such as `numpy<3` | They create resolver deadlocks when the ecosystem moves; compatibility should be demonstrated, not guessed. | CI against minimum/latest dependencies and add exclusions only for confirmed breakage (for example pandas 3.0.4). |
| `yaml.load`, Python YAML tags, or recipe-provided templates/code | Untrusted YAML can construct arbitrary Python objects; executable recipes destroy auditability. | `yaml.safe_load`, Pydantic models, enumerated registered operations, package-owned Jinja templates. |
| Jupyter notebooks as the execution engine | Hidden state, cell order, and manual edits defeat one-command replay. | Importable engine + YAML recipe + CLI; notebooks may be tutorials/consumers only. |
| Silent inference/repair | Automatic sorting, interpolation, unit guessing, baseline choice, or outlier deletion can alter conclusions. | Inspect and warn first; require explicit recipe steps with parameters and provenance. |
| Dask, Spark, or a database in v1 | The project is scoped to one local dataset; distributed execution adds scheduling and serialization nondeterminism. | pandas/NumPy with chunked CSV reading only after profiling demonstrates need. |
| Plotly/Seaborn as core plotting layers | More defaults, dependencies, and output-version drift; interactive HTML is not the publication artifact requirement. | Matplotlib primitives and a versioned LabRecipe style sheet. |
| `pint-pandas`/object-valued measurement columns as the canonical frame | Extension/object dtypes complicate pandas operations and serialization. | Numeric columns plus explicit Pint-validated unit metadata and declared conversion steps. |
| openpyxl on unbounded untrusted workbooks | XML bombs and oversized sheets can exhaust CPU/memory. | `openpyxl + defusedxml` plus file/sheet/dimension limits; document that local files are still untrusted input. |
| Byte-for-byte cross-platform numeric/plot claims | BLAS reductions, CPU instructions, fonts, and rendering can differ without changing scientific validity. | Hash exact artifacts and compare scientific values with documented tolerances and structural plot tests. |

## Stack Patterns by Variant

**Default CSV/TSV analysis:** install core only; emit CSV/JSON/Markdown plus static figures. This is the supported, lowest-risk path.

**`.xlsx` input:** install `labrecipe[excel]`; select `openpyxl` explicitly; record workbook/sheet, formulas-vs-values policy, bounds, and engine version. Reject password-protected and macro execution paths.

**Large typed intermediates:** install `labrecipe[parquet]`; continue to ingest/process with pandas and use PyArrow only at the serialization boundary. Do not introduce an Arrow-native second execution engine.

**Spectroscopy baseline workflows:** install `labrecipe[baseline]`; require an algorithm and parameters in the recipe and output the fitted baseline for inspection.

**Advanced regression/inference:** install `labrecipe[stats]`; expose a curated adapter that records model formula/design, missing-data handling, covariance type, degrees of freedom, confidence level, and diagnostics.

**Offline change points:** use the core transparent change-score method on Python 3.12–3.14. Enable the ruptures adapter on 3.12/3.13 only until its declared Python bound changes; never make an unsupported optional extra break `pip install labrecipe`.

**Institution locked to Python 3.10/3.11:** do not weaken the main package silently. Quantify actual users, define an older dependency constraints file, run a dedicated legacy matrix, and publish an explicit support sunset. Confidence in this lane is LOW because it was not the recommended 2026 stack.

## Version Compatibility and Known Risks

| Package / tool | Compatible with | Notes | Confidence |
|---|---|---|---|
| NumPy 2.5.1 | Python 3.12–3.14 | PyPI requires `>=3.12`; wheels exist for the principal macOS/Linux/Windows targets. | HIGH |
| SciPy 1.18.0 | Python 3.12–3.14 | PyPI requires `>=3.12`; compiled wheels make unsupported architectures a risk. | HIGH |
| pandas 3.0.3 | Python 3.11–3.14; LabRecipe uses 3.12+ | `3.0.4` was yanked for datetime-related segfault reports. Test dtype/string/date changes introduced by pandas 3.0 explicitly. | HIGH |
| Matplotlib 3.11.0 | Python 3.11–3.14; LabRecipe uses 3.12+ | Image baselines vary with FreeType/font/OS; use tolerances and fixed CI images. | HIGH |
| Pint 0.25.3 | Python `>=3.11` | One shared registry is required; custom unit-definition files become provenance inputs and must be hashed. | HIGH |
| Pydantic 2.13.4 | Python `>=3.9` | `pydantic-core` is compiled; common wheels are available, but unusual targets may require a Rust toolchain. | HIGH |
| openpyxl 3.1.5 | pandas 3.0's tested minimum | Pure Python, but install defusedxml and enforce workbook bounds. | HIGH |
| PyArrow 25.0.0 | Python 3.10–3.14 | Large binary wheels; Windows may require the current Visual C++ redistributable. Keep optional. | HIGH |
| ruptures 1.1.10 | Python `>=3.9,<3.14` | Incompatible with the Python 3.14 job by declared metadata; this is the main optional-stack gap. | HIGH on bound; MEDIUM on future resolution |
| Sphinx 9.1.0 | Python `>=3.12` | Aligns exactly with the recommended project floor. | HIGH |
| Hatchling 1.31.0 | Python `>=3.10` | Use 1.31 rather than yanked 1.30.0; 1.30.0 raised metadata version incompatibly. | HIGH |
| uv 0.11.28 | Python project range 3.12–3.14 | Pin `required-version` and lockfile in the repository; uv itself is an external maintainer binary, not a runtime dependency. | HIGH |

## Sources

### Platform and support policy

- [Python downloads and active release table](https://www.python.org/downloads/) — Python 3.14.6 current release; 3.10 support ends October 2026.
- [Scientific Python SPEC 0](https://scientific-python.org/specs/spec-0000/) — three-year Python and two-year core dependency support policy and July 2026 drop schedule.
- [PyPA guide to `pyproject.toml`](https://packaging.python.org/en/latest/guides/writing-pyproject-toml/) — PEP 621 metadata, build backends, `requires-python`, dependencies, and extras.

### Core and optional package registries/docs

- PyPI release metadata: [NumPy 2.5.1](https://pypi.org/project/numpy/), [pandas 3.0.3 and yanked 3.0.4](https://pypi.org/project/pandas/), [SciPy 1.18.0](https://pypi.org/project/scipy/), [Matplotlib 3.11.0](https://pypi.org/project/matplotlib/), [Pydantic 2.13.4](https://pypi.org/project/pydantic/), [PyYAML 6.0.3](https://pypi.org/project/PyYAML/), [Pint 0.25.3](https://pypi.org/project/Pint/), and [Click 8.4.2](https://pypi.org/project/click/) — current non-prerelease versions and Python requirements.
- [pandas 3.0 release notes](https://pandas.pydata.org/pandas-docs/version/3.0/whatsnew/v3.0.0.html) — Python/NumPy floor and tested optional dependency versions including openpyxl.
- [SciPy signal API](https://docs.scipy.org/doc/scipy/reference/signal.html) and [SciPy statistics API](https://docs.scipy.org/doc/scipy/reference/stats.html) — available transparent signal/statistical algorithms.
- [Pydantic model configuration](https://docs.pydantic.dev/latest/api/config/) — `extra="forbid"`, strictness, immutability, and validation controls.
- [PyYAML documentation](https://pyyaml.org/wiki/PyYAMLDocumentation) — explicit warning against `yaml.load` on untrusted data and recommendation of `safe_load`.
- [Using Pint in projects](https://pint.readthedocs.io/en/develop/getting/pint-in-your-projects.html) — one shared registry; [Pint NumPy support](https://pint.readthedocs.io/en/stable/user/numpy.html) — array interoperability.
- Optional package metadata: [openpyxl 3.1.5](https://pypi.org/project/openpyxl/), [python-calamine 0.8.2](https://pypi.org/project/python-calamine/), [PyArrow 25.0.0](https://pypi.org/project/pyarrow/), [Jinja2 3.1.6](https://pypi.org/project/Jinja2/), [pybaselines 1.2.1](https://pypi.org/project/pybaselines/), [statsmodels 0.14.6](https://pypi.org/project/statsmodels/), [uncertainties 3.2.3](https://pypi.org/project/uncertainties/), and [ruptures 1.1.10](https://pypi.org/project/ruptures/).

### Reproducibility, development, and supply chain

- [uv locking and syncing](https://docs.astral.sh/uv/concepts/projects/sync/) — lock freshness, exact sync, `--locked`/`--frozen`, and extras.
- Registry metadata for [Hatchling 1.31.0](https://pypi.org/project/hatchling/), [uv 0.11.28](https://pypi.org/project/uv/), [pytest 9.1.1](https://pypi.org/project/pytest/), [Hypothesis 6.156.6](https://pypi.org/project/hypothesis/), [Ruff 0.15.21](https://pypi.org/project/ruff/), [mypy 2.3.0](https://pypi.org/project/mypy/), [Sphinx 9.1.0](https://pypi.org/project/Sphinx/), and [pip-audit 2.10.1](https://pypi.org/project/pip-audit/) — verified tool versions and Python floors.
- [PyPI Trusted Publishing](https://docs.pypi.org/trusted-publishers/) — OIDC short-lived publishing credentials; [PyPI attestation security model](https://docs.pypi.org/attestations/security-model/) — default publish-action attestations.
- Official action repositories/releases: [checkout v6](https://github.com/actions/checkout), [setup-python v6](https://github.com/actions/setup-python), [setup-uv v8](https://github.com/astral-sh/setup-uv), and [PyPI publish v1.14.0](https://github.com/pypa/gh-action-pypi-publish/releases).
- [zizmor 1.26.1](https://pypi.org/project/zizmor/) — GitHub Actions security checks.

---
*Stack research for: LabRecipe*
*Researched: 2026-07-14*
