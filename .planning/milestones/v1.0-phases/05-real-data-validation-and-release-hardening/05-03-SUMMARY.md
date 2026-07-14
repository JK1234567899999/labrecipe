---
phase: 05-real-data-validation-and-release-hardening
plan: "03"
subsystem: distribution-ci-and-trusted-release
tags: [uv, github-actions, pypi-oidc, wheel, sdist, cross-platform-ci]
requires:
  - phase: 05-01
    provides: executable clean, dirty, grouped, and XLSX scientific examples
  - phase: 05-02
    provides: warnings-free documentation and validated public package/community metadata
provides:
  - Frozen uv maintainer environment and least-privilege quality workflow
  - Exact 18-combination Python, OS, and core/Excel built-wheel compatibility matrix
  - Clean-environment public import, CLI, API, example, and manifest smoke validation
  - Tag/version-gated immutable artifact handoff to protected OIDC PyPI publication
  - Maintainer release checklist covering setup, review, post-install, and incidents
affects: [release, maintainers, contributors, pypi, downstream-installers]
tech-stack:
  added: [uv, pip-audit, zizmor, pandas-stubs, types-PyYAML]
  patterns:
    - Lock maintainer and CI tools while leaving published runtime dependency metadata solver-friendly
    - Build once, test exact wheel bytes, hash artifacts, and publish the downloaded bytes without rebuilding
    - Grant OIDC write authority only to the protected publication job
key-files:
  created:
    - uv.lock
    - .github/workflows/ci.yml
    - .github/workflows/release.yml
    - scripts/smoke_built_wheel.py
    - tests/test_distribution.py
    - tests/test_workflows.py
    - RELEASING.md
  modified:
    - pyproject.toml
    - .python-version
key-decisions:
  - Every supported compatibility combination builds and smokes the exact pure-Python wheel with no exclusions or repository-source import.
  - Release publication consumes one tested and hashed artifact handoff through a protected PyPI environment with no reusable credential or rebuild.
  - Strict mypy enforcement begins at the public API, hashing, and randomness boundaries while the full historical package annotation backlog remains explicit future work.
patterns-established:
  - "Compatibility proof: frozen environment -> exact wheel -> outside-checkout core/Excel smoke."
  - "Trusted release: semantic tag guard -> test once -> hash/upload -> download/verify -> OIDC publish once."
requirements-completed: [OSS-01, OSS-02, OSS-03, OSS-04]
duration: 20min
completed: 2026-07-14
---

# Phase 5 Plan 03: Distribution CI and Trusted Release Summary

**A frozen maintainer environment, exact 18-way built-wheel matrix, and hashed OIDC artifact handoff now prove and protect the installable LabRecipe release**

## Performance

- **Duration:** 20 min
- **Started:** 2026-07-14T12:02:00Z
- **Completed:** 2026-07-14T12:22:35Z
- **Tasks:** 2
- **Files modified:** 57

## Accomplishments

- Locked the complete test, lint, type, documentation, security, and release environment with
  uv 0.11.28 while retaining lower-bound published runtime requirements.
- Added least-privilege quality checks and all 18 combinations of Ubuntu/macOS/Windows,
  Python 3.12-3.14, and core/Excel exact-wheel smoke with no exclusions.
- Installed built wheels outside the checkout, cleared source-path influence, exercised public
  imports, CLI and API paths, ran every representative example, and validated complete bundle
  manifests plus the core missing-Excel diagnostic contract.
- Added semantic-tag/project/CFF version guards and a build-once release workflow whose exact
  sdist, wheel, and SHA-256 inventory is handed to a protected OIDC publish job without checkout,
  rebuild, reusable secret, or broader write authority.
- Documented one-time Trusted Publisher/environment setup, preflight and attestation review,
  fresh core/Excel post-install smoke, and yank/security incident handling.

## Task Commits

Both plan tasks were delivered in the verified implementation commit:

1. **Task 1: Validate built distributions in the exact supported compatibility matrix** - `da9a25b` (feat)
2. **Task 2: Add tag-gated trusted PyPI artifact publication and release checklist** - `da9a25b` (feat)

## Files Created/Modified

- `uv.lock`, `.python-version`, and `pyproject.toml` - frozen maintainer/CI resolution,
  supported Python metadata, dependency groups, and strict public-core type-check scope.
- `.github/workflows/ci.yml` and `.github/dependabot.yml` - immutable action pins,
  warnings-as-errors quality gates, exact compatibility matrix, and reviewed monthly updates.
- `scripts/smoke_built_wheel.py` - clean temporary core/Excel installs and executable public,
  example, diagnostic, and manifest invariants against one exact wheel.
- `tests/test_distribution.py` and `tests/test_workflows.py` - archive/install execution plus
  matrix, permission, immutable pin, version guard, artifact handoff, and no-secret proof.
- `.github/workflows/release.yml` and `RELEASING.md` - protected trusted publication and the
  complete maintainer runbook.

## Decisions Made

- Used a full Cartesian matrix rather than representative exclusions so each claimed Python,
  operating system, and optional-extra combination executes the same built-wheel contract.
- Kept ordinary CI at `contents: read`; only the protected `publish` job receives
  `id-token: write`, and that job downloads and verifies rather than checks out or builds.
- Scoped strict mypy to the public API plus hashing/randomness correctness boundaries. This
  creates a meaningful enforced baseline without disguising 152 pre-existing full-package
  annotation errors as release regressions.
- Pinned every third-party action to a verified 40-hex release commit with its readable version
  comment; mutable tags are rejected by static tests.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] Established the repository-wide formatter baseline required by CI**

- **Found during:** Task 1 (quality workflow verification)
- **Issue:** The locked Ruff release reformatted pre-existing multi-line expressions, so the
  planned repository-wide `ruff format --check .` gate could not pass against the prior tree.
- **Fix:** Applied Ruff's mechanical formatting baseline across the existing source and tests.
- **Files modified:** existing `src/`, `tests/`, and schema-export Python files
- **Verification:** Ruff format/check passed on 94 files and the full warnings-as-errors suite
  passed with 353 tests.
- **Committed in:** `da9a25b`

**2. [Rule 3 - Blocking] Made the installed-wheel test robust to the bundled macOS interpreter**

- **Found during:** Task 1 (clean temporary distribution install)
- **Issue:** The Codex-bundled Python aborted while bootstrapping a stdlib venv in the pytest
  temporary path, although the package and wheel were valid.
- **Fix:** Used a short `/private/tmp` root on macOS and the committed uv environment builder in
  the local distribution test. The cross-platform smoke helper retains the standard-library
  implementation used by CI.
- **Files modified:** `tests/test_distribution.py`
- **Verification:** Focused distribution/workflow suite passed all 10 tests; separate real core
  and Excel/XLSX exact-wheel smoke runs both passed.
- **Committed in:** `da9a25b`

---

**Total deviations:** 2 auto-fixed (2 blocking). **Impact:** Both changes were required to make
the declared quality and clean-install gates executable; neither altered the scientific or
release contract.

## Issues Encountered

- Sandbox DNS initially prevented uv from resolving the lock. The same lock operation completed
  with approved network access, and the committed lock subsequently passed the offline freshness
  check.
- Full-package strict mypy exposed 152 historical annotation errors. The release gate therefore
  enforces strict typing on three public correctness boundaries and records the broader cleanup
  as future maintenance rather than suppressing errors globally.

## Verification

- Focused distribution and workflow tests: 10 passed
- Full warnings-as-errors test suite: 353 passed
- Ruff format/check: 94 files passed
- Strict mypy public-core boundary: 3 files passed
- Sphinx clean warnings-as-errors build: all 7 pages passed
- Build and Twine: one sdist and one `py3-none-any` wheel passed
- Actual exact-wheel smoke: core and Excel/XLSX modes both passed
- Git whitespace validation: passed

## User Setup Required

None during plan execution. First public publication intentionally remains owner-controlled;
maintainers must complete the one-time Trusted Publisher and protected `pypi` environment steps
in `RELEASING.md` before pushing a release tag.

## Next Phase Readiness

- All 18 v1 plans and all four Phase 5 requirements now have executable implementation evidence.
- Phase-level verification can audit the milestone locally and then observe the committed
  compatibility matrix; ordinary tests do not publish or require PyPI authority.
- The first irreversible public release remains gated by the signed tag, protected environment,
  artifact/hash/attestation review, and fresh post-publication installs documented for owners.

---
*Phase: 05-real-data-validation-and-release-hardening*
*Completed: 2026-07-14*
