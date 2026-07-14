# Requirements: LabRecipe

**Defined:** 2026-07-14
**Core Value:** 같은 원자료와 분석 레시피를 사용하면 누구나 동일한 전처리, 수치 결과, 그림과 provenance를 재생성할 수 있어야 한다.

## v1 Requirements

### Ingestion

- [x] **ING-01**: 사용자는 구분자, 인코딩, header, decimal/thousands, NA token과 날짜 형식을 명시하여 로컬 CSV 또는 TSV 파일 하나를 불러올 수 있다.
- [x] **ING-02**: 사용자는 `excel` extra를 설치한 뒤 sheet와 범위를 명시하여 `.xlsx` 파일 하나를 불러올 수 있으며, formula·merged cell·숨은 sheet 등 지원상 주의사항을 진단받는다.
- [x] **ING-03**: 시스템은 파싱 전에 입력 파일 bytes의 SHA-256과 크기를 기록하고 원자료를 수정하거나 덮어쓰지 않는다.
- [x] **ING-04**: 시스템은 실제 적용된 parser 또는 workbook engine, sheet, 범위와 해석 옵션을 resolved recipe 및 manifest에 기록한다.

### Recipe Contract

- [x] **REC-01**: 사용자는 `schema_version`이 있는 YAML recipe에서 source, column roles, units, validation, transforms, analyses, figures와 outputs를 선언할 수 있다.
- [x] **REC-02**: 시스템은 안전한 YAML loader와 strict typed schema를 사용하여 duplicate/unknown key, 잘못된 type, 중복 step ID와 실행 가능한 YAML tag 또는 expression을 거부한다.
- [x] **REC-03**: 시스템은 사용자가 제출한 recipe bytes와 모든 default·provider·parameter가 명시된 immutable resolved recipe를 각각 보존하고 hash한다.
- [x] **REC-04**: 시스템은 operation, column, stage, analysis와 figure reference 및 optional dependency를 실행 전에 검증하고, 오류 위치와 수정 힌트를 제공한다.

### Data Quality and Units

- [x] **QUAL-01**: 사용자는 axis, signal, group, replicate, metadata/ignored column 역할과 각 물리 단위를 명시할 수 있으며, unitless column도 명시적으로 선언한다.
- [x] **QUAL-02**: 시스템은 허용되는 단위 변환과 derived unit을 Pint로 검증하고, incompatible 또는 암묵적 차원 변환을 실행 전에 차단한다.
- [x] **QUAL-03**: 사용자는 전체 및 group별 shape, dtype/coercion, missing/non-finite 값, duplicate row/axis, monotonicity, sampling interval·jitter·gap, constant column과 최소 관측치 진단을 볼 수 있다.
- [x] **QUAL-04**: 모든 진단은 stable code, severity, stage, count, affected column/group, 대표 위치와 hint를 가진 JSON record와 사람이 읽는 보고서로 제공된다.
- [x] **QUAL-05**: 자동 점검은 데이터를 자동 수정하지 않으며, 사용자는 stable diagnostic code를 기준으로 warning을 error로 승격할 수 있다.

### Transform Pipeline

- [x] **TRN-01**: 각 transform은 명시적으로 이름 붙은 input stage를 받아 새 output stage를 생성하며 raw 또는 이전 stage를 mutation하지 않는다.
- [x] **TRN-02**: 사용자는 missing/non-finite 값에 대해 error, flag, drop 또는 제한된 interpolation 정책을 명시하고, 처리 전후 count·mask·최대 gap을 기록할 수 있다.
- [x] **TRN-03**: 사용자는 select/crop, stable sort, duplicate 처리와 column rename을 명시적 transform으로 실행하고 row/column 변화를 확인할 수 있다.
- [x] **TRN-04**: 사용자는 물리적으로 호환되는 column에 한해 source unit과 target unit이 기록되는 명시적 unit conversion을 실행할 수 있다.
- [x] **TRN-05**: 사용자는 rolling 및 Savitzky–Golay smoothing을 명시적 window, polynomial, sampling과 edge policy로 실행하고 raw/processed 및 edge 영향 정보를 확인할 수 있다.
- [x] **TRN-06**: 사용자는 detrend와 제한된 SciPy filter를 명시적 sampling frequency, order, cutoff, phase/padding 및 NaN policy로 실행하며 method precondition 위반 시 진단받는다.
- [x] **TRN-07**: 사용자는 reference/range normalization과 소수의 투명한 baseline 방법을 실행하고 denominator, estimated baseline 또는 residual 및 convergence 정보를 산출물로 받을 수 있다.
- [x] **TRN-08**: 모든 transform은 group/replicate 경계를 보존하고 method/provider version, effective parameters, input/output columns, row count delta, diagnostics와 lineage identifier를 기록한다.

### Scientific Analysis

- [x] **ANL-01**: 사용자는 지정 stage에 대해 signal 및 group/replicate별 count, range, mean/median, spread/MAD, quantile, extrema 위치, area와 gradient 등 dimensionally valid한 summary를 계산할 수 있다.
- [x] **ANL-02**: 모든 metric과 통계 결과는 source stage, units, missing/exclusion policy, effective sample count와 experimental-unit aggregation을 기록한다.
- [x] **ANL-03**: 사용자는 명시적으로 선택한 variable에 대해 distribution, scatter와 Pearson 또는 Spearman correlation을 계산하고 assumptions, sample count와 multiplicity context를 확인할 수 있다.
- [x] **ANL-04**: 사용자는 robust outlier score와 하나의 보수적인 offline change-point score를 계산할 수 있으며, 결과는 물리적 결론이 아닌 parameter·score·sensitivity가 포함된 candidate로 표시된다.

### Visualization

- [x] **VIZ-01**: 사용자는 figure의 source stage, columns, grouping, size, DPI, format, labels, limits와 style을 recipe에 선언하여 PNG와 선택적 SVG/PDF를 생성할 수 있다.
- [x] **VIZ-02**: 사용자는 raw와 processed trace를 공통 축에서 비교하고 missing, imputed, excluded, edge-affected point와 acquisition gap을 식별할 수 있다.
- [x] **VIZ-03**: 모든 figure는 axis units, sample/exclusion context, relevant diagnostic code와 재생성에 필요한 plot specification 또는 source data reference를 기록한다.

### Evidence Bundle and Reproducibility

- [x] **EVD-01**: 성공한 run은 cleaned/derived CSV, metric CSV/JSON, figures, quality report, submitted/resolved recipes, diagnostics와 `manifest.json`을 하나의 완전한 output directory에 생성한다.
- [x] **EVD-02**: manifest는 input/recipe hashes, LabRecipe·Python·핵심 dependency·reader/provider versions, platform, parsing facts, 모든 step의 effective parameters·lineage·warnings와 artifact hashes를 포함한다.
- [x] **EVD-03**: 모든 metric, table과 figure는 raw input hash와 resolved recipe에서 자신이 사용한 named stage/columns까지 추적 가능하다.
- [x] **EVD-04**: stochastic method는 run seed에서 파생한 operation-specific RNG를 사용하고 algorithm, BitGenerator, seed, resample/batch facts를 기록한다.
- [x] **EVD-05**: 시스템은 stable ordering 및 명시적 CSV/JSON serialization 규칙을 사용하고, 구조적 동일성·NaN mask·units는 exact하게, numeric results는 artifact별 tolerance로 검증한다.
- [x] **EVD-06**: 모든 output은 sibling staging directory에서 생성·검증·hash된 뒤 atomic publish되며, 실패한 run은 성공 directory를 남기거나 기존 결과를 덮어쓰지 않는다.

### Interfaces

- [x] **API-01**: 사용자는 Python API와 CLI 양쪽에서 동일한 execution engine과 defaults를 사용하여 같은 recipe를 실행할 수 있다.
- [x] **API-02**: Python API와 CLI는 `inspect`, `validate`, `plan/explain`, `run` 동작을 제공하며 plan/explain은 과학 산출물을 쓰지 않는다.
- [x] **API-03**: Python API는 typed exception과 structured diagnostics를 반환하고 CLI는 usage/recipe, data/execution, artifact failure를 구분하는 문서화된 exit status를 반환한다.

### Open-Source Release

- [x] **OSS-01**: 사용자는 Python 3.12–3.14 환경에서 PyPI wheel로 LabRecipe core를 설치할 수 있고, macOS·Linux·Windows CI에서 core 및 `excel` extra가 검증된다.
- [x] **OSS-02**: 저장소는 clean/dirty time-series, grouped sweep와 `.xlsx` example data 및 recipe를 제공하고 모든 tutorial recipe와 expected diagnostic invariant를 CI에서 실행한다.
- [x] **OSS-03**: 문서는 quickstart, recipe schema, CLI/API reference, method assumptions·caveats·citations, troubleshooting과 reproducibility contract를 포함한다.
- [x] **OSS-04**: 저장소는 Apache-2.0 license, CONTRIBUTING, development guide, Code of Conduct, SECURITY policy, citation metadata와 신뢰 가능한 PyPI release workflow를 제공한다.

## v2 Requirements

### Verification and Exchange

- **VER-01**: 사용자는 `labrecipe verify`로 기존 bundle을 다시 실행하고 environment, logical structure, numeric 및 rendering 차이를 semantic diff로 확인할 수 있다.
- **VER-02**: 사용자는 lineage와 bundle metadata를 RO-Crate 또는 W3C PROV 호환 형식으로 export할 수 있다.

### Extensibility

- **EXT-01**: 외부 패키지는 typed transform/analyzer entry point와 conformance tests를 통해 명시적으로 enable되는 plugin을 제공할 수 있다.
- **EXT-02**: 사용자는 안정화된 contract를 통해 추가 reader, specialist baseline/statistics와 domain plugin collection을 설치할 수 있다.

### Expanded Workflows

- **FLOW-01**: 사용자는 여러 파일을 batch 실행하고 각 독립 bundle을 보존한 채 replicate/cohort comparison index를 생성할 수 있다.
- **FLOW-02**: 사용자는 optional Parquet와 self-contained HTML 또는 Excel summary를 convenience artifact로 생성할 수 있다.
- **FLOW-03**: 사용자는 legacy `.xls` 또는 명시적으로 선택한 여러 Excel sheet를 reader adapter로 처리할 수 있다.

## Out of Scope

| Feature | Reason |
|---------|--------|
| 계측기 제어와 실시간 acquisition | v1은 이미 생성된 원자료의 신뢰 가능한 분석에 집중한다. |
| 원자료 또는 workbook의 in-place 수정 | source evidence와 rollback 가능성을 훼손한다. |
| silent sort/drop/interpolate/unit inference/auto-tuning | 숨은 과학적 선택이 결과를 바꾸고 재현성을 파괴한다. |
| 임의 Python, shell, Jinja 또는 LLM 결과의 recipe 실행 | 정적 검증, 안전성, 결정론과 provenance를 무너뜨린다. |
| 데스크톱 GUI, 계정, cloud workspace와 telemetry | 로컬 실행 코어 검증보다 상태·개인정보·배포 복잡성을 크게 늘린다. |
| 범용 DAG/workflow engine, HPC scheduler 또는 experiment catalog | Snakemake, DataLad, Expipe 등 기존 도구와 중복되며 v1 핵심이 아니다. |
| exhaustive algorithm catalog | 각 방법의 검증·문서·citation·회귀 부담이 초기 유지관리 범위를 넘는다. |
| universal byte-identical cross-platform output | BLAS, font와 renderer 차이 때문에 불가능하며 scientific equivalence와 구분해야 한다. |
| AI가 생성한 물리적 해석 또는 change-point의 자동 결론화 | 통계 후보를 실험적 인과나 물리 전이로 과장할 위험이 있다. |
| 지표·다운로드·contributor 수의 인위적 생성 | 실제 생태계 가치와 프로그램 취지에 반한다. |

## Traceability

Every v1 requirement is owned by exactly one roadmap phase.

| Requirement | Phase | Status |
|-------------|-------|--------|
| ING-01 | Phase 1 | Complete |
| ING-02 | Phase 4 | Complete |
| ING-03 | Phase 1 | Complete |
| ING-04 | Phase 1 | Complete |
| REC-01 | Phase 1 | Complete |
| REC-02 | Phase 1 | Complete |
| REC-03 | Phase 1 | Complete |
| REC-04 | Phase 1 | Complete |
| QUAL-01 | Phase 1 | Complete |
| QUAL-02 | Phase 1 | Complete |
| QUAL-03 | Phase 1 | Complete |
| QUAL-04 | Phase 1 | Complete |
| QUAL-05 | Phase 1 | Complete |
| TRN-01 | Phase 2 | Complete |
| TRN-02 | Phase 2 | Complete |
| TRN-03 | Phase 2 | Complete |
| TRN-04 | Phase 2 | Complete |
| TRN-05 | Phase 2 | Complete |
| TRN-06 | Phase 2 | Complete |
| TRN-07 | Phase 2 | Complete |
| TRN-08 | Phase 2 | Complete |
| ANL-01 | Phase 3 | Complete |
| ANL-02 | Phase 3 | Complete |
| ANL-03 | Phase 3 | Complete |
| ANL-04 | Phase 3 | Complete |
| VIZ-01 | Phase 3 | Complete |
| VIZ-02 | Phase 3 | Complete |
| VIZ-03 | Phase 3 | Complete |
| EVD-01 | Phase 4 | Complete |
| EVD-02 | Phase 4 | Complete |
| EVD-03 | Phase 4 | Complete |
| EVD-04 | Phase 4 | Complete |
| EVD-05 | Phase 4 | Complete |
| EVD-06 | Phase 4 | Complete |
| API-01 | Phase 4 | Complete |
| API-02 | Phase 4 | Complete |
| API-03 | Phase 4 | Complete |
| OSS-01 | Phase 5 | Complete |
| OSS-02 | Phase 5 | Complete |
| OSS-03 | Phase 5 | Complete |
| OSS-04 | Phase 5 | Complete |

**Coverage:**
- v1 requirements: 41 total
- Mapped to phases: 41
- Unmapped: 0

---
*Requirements defined: 2026-07-14*
*Last updated: 2026-07-14 after Phase 5 plan completion*
