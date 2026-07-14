# LabRecipe

## What This Is

LabRecipe는 계측기에서 내보낸 CSV, TSV, Excel 형식의 실험 데이터를 재현 가능하게 분석하는 오픈소스 Python 패키지다. 연구자는 사람이 읽을 수 있는 하나의 분석 레시피에 데이터 구조, 전처리, 지표, 통계 분석, 그림을 선언하고, 명령 한 번으로 정리된 데이터·표·그림·품질 보고서·provenance manifest를 다시 생성할 수 있다.

초기 사용자는 물리, 재료, 전자소자, 화학 등에서 시간축 또는 파라미터 스윕 데이터를 반복 분석하는 연구자와 대학원생이다. 장기적으로는 실제 사용자가 의존하고 외부 기여자가 함께 유지하는 과학 Python 생태계 프로젝트를 지향한다.

## Core Value

같은 원자료와 분석 레시피를 사용하면 누구나 동일한 전처리, 수치 결과, 그림과 provenance를 재생성할 수 있어야 한다.

## Requirements

### Validated

(None yet — ship to validate)

### Active

- [ ] CSV와 TSV를 불러오고 열, 자료형, 단위 표기, 샘플링 간격, 결측치, 중복값과 정렬 문제를 자동 점검한다.
- [ ] YAML 분석 레시피로 입력 데이터, 열 역할, 전처리 순서, 분석 지표와 출력 그림을 선언한다.
- [ ] 결측치 처리, 필터링, 평활화, 정규화와 baseline correction을 명시적인 파라미터로 실행한다.
- [ ] 시계열·스윕 요약, 분포, 상관관계, 이상치와 regime/change-point 후보를 투명한 통계 방법으로 분석한다.
- [ ] 정리된 데이터, 수치 지표, publication-ready 그림과 사람이 읽을 수 있는 품질 보고서를 생성한다.
- [ ] 입력 파일 해시, 레시피, 패키지 버전, 실행 시각과 경고를 provenance manifest에 기록한다.
- [ ] Python API와 CLI가 동일한 분석 엔진을 사용하고 결정론적으로 동작한다.
- [ ] 예제 데이터, 튜토리얼, 테스트, 기여 가이드와 행동강령을 제공하여 외부 사용과 기여가 가능하다.

### Out of Scope

- 계측기 제어와 실시간 데이터 수집 — v1은 이미 생성된 파일의 분석과 재현성에 집중한다.
- 데스크톱 GUI 또는 클라우드 서비스 — 먼저 작고 신뢰할 수 있는 Python API와 CLI를 검증한다.
- 모든 실험 분야의 전용 알고리즘 내장 — v1은 공통 전처리와 분석 기반을 제공하고 분야별 확장은 후속 플러그인으로 다룬다.
- AI/LLM이 필수인 분석 — 핵심 결과는 네트워크나 상용 모델 없이 재현 가능해야 한다.
- 원자료를 자동 수정하거나 덮어쓰기 — 원자료는 불변 입력으로 취급한다.

## Context

- 출발점은 반복되는 실험 데이터 분석에서 파일별 임시 스크립트, 수동 전처리, 파라미터 누락과 그림 재현 실패가 발생한다는 문제다.
- 기존 과학 Python 도구는 강력하지만 pandas, scipy, matplotlib와 분야별 패키지를 연구자가 직접 접착해야 하는 경우가 많다.
- pybaselines와 chemotools처럼 전처리 알고리즘에 집중하는 패키지, Expipe처럼 실험 데이터 관리에 집중하는 도구와 경쟁하기보다 이들을 조합할 수 있는 얇고 투명한 실행·provenance 계층을 지향한다.
- Claude for Open Source 신청 자체가 제품 목적은 아니다. 유의미한 downstream 사용과 외부 기여를 만드는 것이 먼저이며, 지원 프로그램 자격은 그 결과로 평가한다.
- 작업명 `LabRecipe`는 2026-07-14 기준 PyPI에서 동일 프로젝트를 찾지 못했지만, 최초 공개 전 패키지명·저장소명·상표 충돌을 다시 확인한다.

## Constraints

- **Tech stack**: Python 3.12+, NumPy, pandas, SciPy, matplotlib 중심 — 현행 과학 Python 스택을 사용하면서 초기부터 별도의 구버전 의존성 레인을 유지하지 않는다.
- **Transparency**: 모든 변환은 이름, 파라미터, 입력·출력 열과 경고를 기록해야 한다 — 숨은 자동 보정은 과학적 해석을 훼손할 수 있다.
- **Reproducibility**: 동일 입력과 레시피는 플랫폼 허용 오차 안에서 동일 결과를 생성해야 한다 — 결과 검증과 논문 재생성의 기반이다.
- **Compatibility**: macOS, Linux, Windows와 Jupyter 환경을 지원한다 — 연구실 환경의 진입 장벽을 낮춘다.
- **License**: OSI 승인 permissive license를 사용한다. 초기 기본안은 Apache-2.0이다 — 학계와 산업의 재사용 및 특허 조항을 함께 고려한다.
- **Scope**: v1은 단일 로컬 데이터셋의 batch analysis에 집중한다 — 분산 실행과 대규모 데이터 플랫폼은 초기 검증에 불필요하다.
- **Community integrity**: 다운로드, dependents, PR 또는 contributor 수를 인위적으로 만들지 않는다 — 실제 사용 가치와 실질 기여만 성장 지표로 인정한다.

## Key Decisions

| Decision | Rationale | Outcome |
|----------|-----------|---------|
| 일반 EDA 도구가 아니라 recipe-driven experimental analysis를 만든다 | 기존 범용 도구와 차별화하면서 반복 실험의 실제 재현성 문제를 해결한다 | — Pending |
| 원자료를 불변으로 취급하고 파생 산출물만 생성한다 | 데이터 손실을 방지하고 모든 변환을 감사 가능하게 한다 | — Pending |
| Python API와 CLI가 하나의 실행 엔진을 공유한다 | 노트북 사용자와 자동화 사용자가 동일한 결과를 얻도록 한다 | — Pending |
| Python 3.12 이상을 지원 기준으로 삼는다 | 2026년 현행 NumPy/SciPy/문서 도구와 일관된 지원 범위를 유지한다 | — Pending |
| Apache-2.0을 기본 라이선스 후보로 사용한다 | 폭넓은 재사용과 명시적 특허 허여를 제공한다 | — Pending |
| Claude 프로그램 수치가 아니라 실제 과학적 유용성과 공동 유지보수를 최적화한다 | 인위적 지표를 피하고 장기적으로 자격을 만드는 정상적인 경로다 | — Pending |

## Evolution

This document evolves at phase transitions and milestone boundaries.

**After each phase transition** (via `$gsd-transition`):
1. Requirements invalidated? → Move to Out of Scope with reason
2. Requirements validated? → Move to Validated with phase reference
3. New requirements emerged? → Add to Active
4. Decisions to log? → Add to Key Decisions
5. "What This Is" still accurate? → Update if drifted

**After each milestone** (via `$gsd-complete-milestone`):
1. Full review of all sections
2. Core Value check — still the right priority?
3. Audit Out of Scope — reasons still valid?
4. Update Context with current state

---
*Last updated: 2026-07-14 after initialization*
