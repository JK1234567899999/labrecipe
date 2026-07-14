---
phase: 1
slug: package-recipe-and-input-contract
status: draft
nyquist_compliant: true
wave_0_complete: false
created: 2026-07-14
---

# Phase 1 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest 9.x |
| **Config file** | `pyproject.toml` — Wave 0 creates it |
| **Quick run command** | `.venv/bin/python -m pytest -q --tb=short` |
| **Full suite command** | `.venv/bin/python -m pytest -q && .venv/bin/python -m build` |
| **Estimated runtime** | <30 seconds for Phase 1 |

## Sampling Rate

- **After every task commit:** Run the focused test file in the task plus `.venv/bin/python -m pytest -q --tb=short` when shared contracts change.
- **After every plan wave:** Run `.venv/bin/python -m pytest -q && .venv/bin/python -m build`.
- **Before phase verification:** Full suite, built-wheel import/smoke test, and `git diff --check` must pass.
- **Max feedback latency:** 30 seconds.

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|-----------|-------------------|-------------|--------|
| 01-01-01 | 01 | 1 | REC-01..04 | unit/contract | `.venv/bin/python -m pytest tests/test_recipe_loader.py tests/test_recipe_models.py tests/test_plan.py -q` | ❌ W0 | ⬜ pending |
| 01-01-02 | 01 | 1 | QUAL-04..05 | unit | `.venv/bin/python -m pytest tests/test_diagnostics.py tests/test_hashing.py -q` | ❌ W0 | ⬜ pending |
| 01-02-01 | 02 | 2 | ING-01, ING-03, ING-04 | component | `.venv/bin/python -m pytest tests/test_sources.py -q` | ❌ W0 | ⬜ pending |
| 01-02-02 | 02 | 2 | QUAL-01..03 | component | `.venv/bin/python -m pytest tests/test_units.py tests/test_inspection.py -q` | ❌ W0 | ⬜ pending |
| 01-03-01 | 03 | 3 | all Phase 1 | integration | `.venv/bin/python -m pytest tests/test_public_api.py -q` | ❌ W0 | ⬜ pending |
| 01-03-02 | 03 | 3 | all Phase 1 | distribution | `.venv/bin/python -m pytest -q && .venv/bin/python -m build` | ❌ W0 | ⬜ pending |

## Wave 0 Requirements

- [ ] `pyproject.toml` — runtime, test, lint and build configuration.
- [ ] `tests/fixtures/` — clean and dirty CSV/TSV/YAML fixtures.
- [ ] `tests/test_recipe_loader.py` and `tests/test_recipe_models.py` — recipe contract stubs.
- [ ] `tests/test_sources.py` and `tests/test_inspection.py` — ingestion/inspection stubs.
- [x] `.venv/` — local Python 3.12 execution environment (ignored from version control); published lower bounds remain in `pyproject.toml`.

## Manual-Only Verifications

All Phase 1 behaviors have automated verification.

## Validation Sign-Off

- [x] All planned tasks have an automated command or Wave 0 dependency.
- [x] Sampling continuity: no three consecutive tasks lack automated verification.
- [x] Wave 0 covers all missing test infrastructure.
- [x] No watch-mode flags are used.
- [x] Feedback latency target is under 30 seconds.
- [x] `nyquist_compliant: true` is set in frontmatter.

**Approval:** auto-approved 2026-07-14 under autonomous execution mandate
