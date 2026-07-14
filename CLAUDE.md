<!-- GSD:project-start source:PROJECT.md -->
## Project

**LabRecipe**

LabRecipe는 계측기에서 내보낸 CSV, TSV, Excel 형식의 실험 데이터를 재현 가능하게 분석하는 오픈소스 Python 패키지다. 연구자는 사람이 읽을 수 있는 하나의 분석 레시피에 데이터 구조, 전처리, 지표, 통계 분석, 그림을 선언하고, 명령 한 번으로 정리된 데이터·표·그림·품질 보고서·provenance manifest를 다시 생성할 수 있다.

초기 사용자는 물리, 재료, 전자소자, 화학 등에서 시간축 또는 파라미터 스윕 데이터를 반복 분석하는 연구자와 대학원생이다. 장기적으로는 실제 사용자가 의존하고 외부 기여자가 함께 유지하는 과학 Python 생태계 프로젝트를 지향한다.

**Core Value:** 같은 원자료와 분석 레시피를 사용하면 누구나 동일한 전처리, 수치 결과, 그림과 provenance를 재생성할 수 있어야 한다.

### Constraints

- **Tech stack**: Python 3.12+, NumPy, pandas, SciPy, matplotlib 중심 — 현행 과학 Python 스택을 사용하면서 초기부터 별도의 구버전 의존성 레인을 유지하지 않는다.
- **Transparency**: 모든 변환은 이름, 파라미터, 입력·출력 열과 경고를 기록해야 한다 — 숨은 자동 보정은 과학적 해석을 훼손할 수 있다.
- **Reproducibility**: 동일 입력과 레시피는 플랫폼 허용 오차 안에서 동일 결과를 생성해야 한다 — 결과 검증과 논문 재생성의 기반이다.
- **Compatibility**: macOS, Linux, Windows와 Jupyter 환경을 지원한다 — 연구실 환경의 진입 장벽을 낮춘다.
- **License**: OSI 승인 permissive license를 사용한다. 초기 기본안은 Apache-2.0이다 — 학계와 산업의 재사용 및 특허 조항을 함께 고려한다.
- **Scope**: v1은 단일 로컬 데이터셋의 batch analysis에 집중한다 — 분산 실행과 대규모 데이터 플랫폼은 초기 검증에 불필요하다.
- **Community integrity**: 다운로드, dependents, PR 또는 contributor 수를 인위적으로 만들지 않는다 — 실제 사용 가치와 실질 기여만 성장 지표로 인정한다.
<!-- GSD:project-end -->

<!-- GSD:stack-start source:research/STACK.md -->
## Technology Stack

## Executive Recommendation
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
## Architecture and Reproducibility Patterns
### One engine, thin adapters
### Canonical data model
- Use pandas `DataFrame` for table/labels and NumPy arrays inside numerical kernels.
- Require recipes to declare column roles (independent/time, signal/response, grouping, uncertainty) and unit strings. Do not infer scientific roles from column names.
- Keep unit metadata separate from numeric dtypes. Validate dimensions with one Pint registry; record original unit, target unit, scale/offset conversion, and output column.
- Treat the raw file as immutable. Preserve source row numbers where practical and write derived columns with explicit names.
- Never silently interpolate, sort, deduplicate, coerce non-numeric values, drop rows, or repair sampling. Inspection reports candidates; recipes authorize transformations.
### Output and provenance contract
- manifest and recipe schema versions;
- SHA-256 and byte size of every input plus the original recipe;
- normalized recipe and its SHA-256;
- LabRecipe, Python, NumPy, pandas, SciPy, Matplotlib, Pint, reader, and optional-adapter versions from `importlib.metadata`;
- UTC start/end timestamps, OS/architecture, locale/time zone, and relevant BLAS/build information;
- input parsing options (encoding, delimiter, decimal/thousands convention, sheet, engine, header rows, NA tokens, dtype/date policy);
- every transformation in order with effective parameters, input/output columns, row counts, warnings, and random seed if applicable;
- output file hashes and a run status.
### Deterministic scientific defaults
- Use `numpy.random.default_rng(seed)` and require/record a seed for stochastic methods; never depend on global RNG state.
- Specify filter type/order/cutoff, sampling frequency, padding, phase behavior, window, boundary mode, and NaN policy in the recipe and report.
- Prefer second-order-section filters and zero-phase application only when scientifically appropriate; never choose them silently.
- Record degrees of freedom, alternative hypothesis, confidence level, correction method, and sample counts for statistics.
- Save Matplotlib figures with a package style sheet, explicit size/DPI/layout, fixed metadata, and controlled fonts. SVG paths improve cross-machine appearance; editable SVG text trades that for installed-font dependence.
## Installation and Maintainer Workflow
# Install uv separately using the official installer/package manager, then:
# Fast local checks
# Build and test distributions
# User installs
## CI, Release, and Security
### GitHub Actions matrix
- Pull requests: Ubuntu/Python 3.13 runs Ruff, mypy, unit/integration tests, docs warnings-as-errors, build, wheel install, `twine check`, and manifest reproducibility tests.
- Compatibility matrix: Python 3.12, 3.13, and 3.14 on Ubuntu; Python 3.13 on macOS and Windows. Add minimum-dependency and all-extras jobs. Keep ruptures out of the Python 3.14 extra job until compatible.
- Nightly/scheduled: latest compatible dependencies, link check, pip-audit for base and extras, and optional pre-release Python/dependency smoke tests that are allowed to fail but open actionable issues.
- Pin third-party actions to full commit SHAs with version comments. Current major lines verified during research are `actions/checkout` v6, `actions/setup-python` v6, `astral-sh/setup-uv` v8, and `pypa/gh-action-pypi-publish` v1.14.0. Dependabot may propose SHA updates.
- Give normal CI only `contents: read`; do not expose release permissions to pull-request jobs, especially forked PRs.
### Release path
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
<!-- GSD:stack-end -->

<!-- GSD:conventions-start source:CONVENTIONS.md -->
## Conventions

Conventions not yet established. Will populate as patterns emerge during development.
<!-- GSD:conventions-end -->

<!-- GSD:architecture-start source:ARCHITECTURE.md -->
## Architecture

Architecture not yet mapped. Follow existing patterns found in the codebase.
<!-- GSD:architecture-end -->

<!-- GSD:workflow-start source:GSD defaults -->
## GSD Workflow Enforcement

Before using Edit, Write, or other file-changing tools, start work through a GSD command so planning artifacts and execution context stay in sync.

Use these entry points:
- `/gsd:quick` for small fixes, doc updates, and ad-hoc tasks
- `/gsd:debug` for investigation and bug fixing
- `/gsd:execute-phase` for planned phase work

Do not make direct repo edits outside a GSD workflow unless the user explicitly asks to bypass it.
<!-- GSD:workflow-end -->



<!-- GSD:profile-start -->
## Developer Profile

> Profile not yet configured. Run `/gsd:profile-user` to generate your developer profile.
> This section is managed by `generate-claude-profile` -- do not edit manually.
<!-- GSD:profile-end -->
