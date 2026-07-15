---
gsd_state_version: 1.0
milestone: v1.0
milestone_name: Initial Release
status: complete
stopped_at: Milestone v1.0 Initial Release complete
last_updated: "2026-07-15T07:16:00Z"
last_activity: 2026-07-15
progress:
  total_phases: 5
  completed_phases: 5
  total_plans: 18
  completed_plans: 18
  percent: 100
---

# Project State

## Project Reference

See: .planning/PROJECT.md (updated 2026-07-14)

**Core value:** 같은 원자료와 분석 레시피를 사용하면 누구나 동일한 전처리, 수치 결과, 그림과 provenance를 재생성할 수 있어야 한다.
**Current focus:** v1.0.1 is publicly released; collect real user feedback and external contributions

## Current Position

Milestone: v1.0 Initial Release
Phase: 5 of 5 complete
Status: Complete — verified local release candidate
Last activity: 2026-07-15

Progress: [██████████] 100%

## Performance Metrics

**Velocity:**

- Total plans completed: 18
- Average duration: 12 min
- Total execution time: 221 min

**By Phase:**

| Phase | Plans | Total | Avg/Plan |
|-------|-------|-------|----------|
| Phase 1 | 4 | 21 min | 5 min |
| Phase 2 | 4 | 64 min | 16 min |
| Phase 3 | 3 | 39 min | 13 min |
| Phase 4 | 4 | 53 min | 13 min |
| Phase 5 | 3 | 44 min | 15 min |

**Recent Trend:**

- Last 5 plans: 04-03 (12 min), 04-04 (13 min), 05-01 (15 min), 05-02 (9 min), 05-03 (20 min)
- Trend: All v1 plans are complete with exact-wheel compatibility and trusted-release evidence

*Updated after each plan completion*
| Phase 02 P04 | 14 min | 2 tasks | 10 files |
| Phase 03 P01 | 15 min | 2 tasks | 10 files |
| Phase 03 P02 | 14 min | 2 tasks | 5 files |
| Phase 03 P03 | 10 min | 3 tasks | 13 files |
| Phase 04 P01 | 12 min | 2 tasks | 7 files |
| Phase 04 P02 | 16 min | 2 tasks | 12 files |
| Phase 04 P03 | 12 min | 2 tasks | 7 files |
| Phase 04 P04 | 13 min | 2 tasks | 19 files |
| Phase 05 P01 | 15 min | 2 tasks | 22 files |
| Phase 05 P02 | 9 min | 2 tasks | 23 files |
| Phase 05 P03 | 20 min | 2 tasks | 57 files |

## Accumulated Context

### Decisions

Decisions are logged in PROJECT.md Key Decisions table.
Recent roadmap decisions affecting current work:

- Follow the fixed five-stage order: recipe/input → transforms → analysis/visualization → bundle/interfaces → validation/release.
- Add optional named-sheet `.xlsx` ingestion in Phase 4 after the CSV/TSV engine is proven.
- Keep v2 verification/export, public plugin, multi-file, and convenience-output features outside the v1 roadmap.
- Hash the fully defaulted recipe together with ordered provider/version/API facts as complete resolved identity.
- Treat logical record plus physical start/end lines as authoritative source locations and fail on scanner/parser disagreement.
- Report datetime sampling intervals in seconds and numeric intervals in their declared unit, with bounded affected locations.
- Publish transform stages through a persistent insertion-ordered store only after all group outcomes and runtime schema facts validate.
- Use stable source logical-record IDs for masks, partitioning, filter/reorder evidence, and group-isolation enforcement.
- Require executable transform descriptors to declare strict parameters, row semantics, schema effects, provider facts, and one callable.
- [Phase 02]: Normalize compatible references in the input unit and emit explicit unitless outputs. — This prevents prefix-scale errors and makes denominator evidence dimensionally reviewable.
- [Phase 02]: Report polynomial coefficients with derived units and rank/condition evidence. — Baseline correction remains transparent and fit failures stop before stage publication.
- [Phase 02]: Assemble all 14 built-ins explicitly and route transform_source through the shared runner. — Planning, inspection, Python API execution, defaults, providers, and lineage use one protocol.
- [Phase 03]: Resolve every analysis against one named immutable stage and carry source lineage into every metric record. — Analysis never silently selects the latest frame.
- [Phase 03]: Segment area and gradient at missing, excluded, and current-stage acquisition-gap boundaries. — Numerical calculus never bridges undocumented gaps.
- [Phase 03]: Summarize inside each replicate before equal-weight group reduction. — Effective n reflects experimental units rather than pooled rows.
- [Phase 03]: Execute only explicitly declared EDA variable pairs and retain exact pairwise sample identities. — This prevents hidden search and denominator drift.
- [Phase 03]: Segment change-candidate scores at excluded rows and label every score candidate_not_conclusion. — Exploratory evidence remains auditable without overclaim.
- [Phase 03]: Render only from named snapshots or exact analysis tables and retain semantic layers separately from bytes. — Scientific equivalence does not depend on cross-platform image identity.
- [Phase 03]: Route transforms, analyses, and figures through one non-publishing analyze_source path. — Phase 4 can publish without duplicating scientific execution.
- [Phase 04]: Accept XLSX only through one named sheet and closed A1 range over fingerprinted bytes. — Spreadsheet ambiguity and unbounded reads remain outside the scientific pipeline.
- [Phase 04]: Validate exact logical structure and masks before reference-oriented numeric tolerances. — Numerical closeness cannot hide schema, unit, identity, or missingness drift.
- [Phase 04]: Derive each stochastic stream from the run seed, operation category, and stable ID. — Operation ordering and global NumPy state cannot change its random sequence.
- [Phase 04]: Require every scientific artifact to trace through a named stage and lineage to raw and resolved recipe hashes. — Incomplete evidence cannot enter a complete manifest.
- [Phase 04]: Build every non-manifest artifact as immutable bytes before any output path is allocated. — Inventory and scientific trace failures remain filesystem-free.
- [Phase 04]: Publish only with same-parent OS no-replace primitives after manifest-last disk validation. — A target directory is either absent or a complete immutable success.
- [Phase 04]: Route validate, inspect, plan, analyze, and run through one frozen request contract. — Python and CLI cannot diverge in resolution, defaults, science, or publication behavior.
- [Phase 04]: Derive stochastic generators per stable operation context and stabilize renderer metadata. — Global RNG state cannot affect results, and same-environment figure bytes are repeatable.
- [Phase 04]: Map typed engine failures to CLI exits 2/3/4 without retries or recomputation. — Automation receives one stable error classification and never a partial success.
- [Phase 05]: Keep expected scientific facts beside each immutable synthetic source and complete recipe. — Corpus acceptance remains reviewable, offline, and independent of rendered image bytes.
- [Phase 05]: Assign repeated grouped analysis tables stable result ordinals only when collision would occur. — Group-local tables remain complete without changing legacy unique paths.
- [Phase 05]: Generate committed recipe schema bytes only from the frozen Recipe model. — Authoring documentation and validation cannot drift into a second schema implementation.
- [Phase 05]: Validate archive inventories and community metadata as executable contracts. — Release claims are proven from built wheel/sdist contents rather than repository appearance.
- [Phase 05]: Prove every supported Python, OS, and optional-extra combination from the exact built wheel with no matrix exclusions. — Source-tree success cannot substitute for installable distribution behavior.
- [Phase 05]: Publish only downloaded, hash-verified build artifacts through the protected PyPI OIDC environment. — The tested bytes are the published bytes and no reusable credential is required.
- [Phase 05]: Enforce strict typing first at public API, hashing, and randomness boundaries. — Release CI gains a meaningful baseline without globally suppressing the historical annotation backlog.

### Pending Todos

None yet.

### Blockers/Concerns

- No release blocker remains. `labrecipe==0.1.1` is public on PyPI and the protected GitHub
  release contains the exact CI-built wheel, sdist, and SHA-256 inventory.
- The protected `v0.1.1` tag is SSH-signed, but GitHub reports `no_user` for its historical
  tagger email. Repository-local email is now the account noreply address for future signatures.

### Quick Tasks Completed

| # | Description | Date | Commit | Status | Directory |
|---|-------------|------|--------|--------|-----------|
| 260715-kgp | 개인 GitHub 저장소 생성, canonical URL 수정, main push, CI 및 릴리스 보호 준비 | 2026-07-15 | 426ca4c | Verified | [260715-kgp-github-canonical-url-main-push-ci](./quick/260715-kgp-github-canonical-url-main-push-ci/) |

## Session Continuity

Last session: 2026-07-15T07:16:00Z
Stopped at: LabRecipe 0.1.1 published on PyPI and GitHub
Resume file: None
