---
phase: 2
slug: scientific-transform-engine-and-lineage
status: draft
nyquist_compliant: true
wave_0_complete: false
created: 2026-07-14
---

# Phase 2 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest 9.x |
| **Config file** | `pyproject.toml` — Phase 1 creates it; Plan 02-01 adds SciPy metadata |
| **Quick run command** | `.venv/bin/python -m pytest tests/test_transform_contract.py tests/test_transform_runner.py -q --tb=short` |
| **Full suite command** | `.venv/bin/python -m pytest -q && .venv/bin/python -m build` |
| **Estimated runtime** | <60 seconds for Phase 2 |

## Sampling Rate

- **After every task commit:** Run the task's focused test command and the transform contract tests when shared stage/runner code changes.
- **After every plan wave:** Run `.venv/bin/python -m pytest -q`.
- **Before phase verification:** Run the full suite, build the wheel, execute a built-wheel transform smoke test, and run `git diff --check`.
- **Max feedback latency:** 60 seconds.

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|-----------|-------------------|-------------|--------|
| 02-01-01 | 01 | 1 | TRN-01, TRN-08 | contract | `.venv/bin/python -m pytest tests/test_transform_contract.py -q` | ❌ W0 | ⬜ pending |
| 02-01-02 | 01 | 1 | TRN-01, TRN-08 | grouping/unit | `.venv/bin/python -m pytest tests/test_transform_runner.py -q -k 'group or replicate or failure'` | ❌ W0 | ⬜ pending |
| 02-01-03 | 01 | 1 | TRN-01, TRN-08 | integration | `.venv/bin/python -m pytest tests/test_transform_contract.py tests/test_transform_runner.py -q` | ❌ W0 | ⬜ pending |
| 02-02-01 | 02 | 2 | TRN-02 | unit/component | `.venv/bin/python -m pytest tests/test_missing_transforms.py -q` | ❌ W0 | ⬜ pending |
| 02-02-02 | 02 | 2 | TRN-03 | unit/component | `.venv/bin/python -m pytest tests/test_structural_transforms.py -q` | ❌ W0 | ⬜ pending |
| 02-02-03 | 02 | 2 | TRN-04 | unit/component | `.venv/bin/python -m pytest tests/test_unit_transform.py -q` | ❌ W0 | ⬜ pending |
| 02-03-01 | 03 | 2 | TRN-05 | numeric/edge | `.venv/bin/python -m pytest tests/test_smoothing_transforms.py -q` | ❌ W0 | ⬜ pending |
| 02-03-02 | 03 | 2 | TRN-06 | numeric/precondition | `.venv/bin/python -m pytest tests/test_signal_transforms.py -q` | ❌ W0 | ⬜ pending |
| 02-04-01 | 04 | 3 | TRN-07 | numeric/evidence | `.venv/bin/python -m pytest tests/test_normalize_baseline.py -q` | ❌ W0 | ⬜ pending |
| 02-04-02 | 04 | 3 | TRN-01..08 | integration | `.venv/bin/python -m pytest tests/test_transform_api.py -q` | ❌ W0 | ⬜ pending |

## Wave 0 Requirements

- [ ] `tests/test_transform_contract.py` — immutable snapshot, stage, lineage, and operation contract fixtures.
- [ ] `tests/test_transform_runner.py` — grouped/replicate runner and failure-atomicity fixtures.
- [ ] `tests/test_missing_transforms.py`, `tests/test_structural_transforms.py`, and `tests/test_unit_transform.py` — dirty structural operation fixtures.
- [ ] `tests/test_smoothing_transforms.py` and `tests/test_signal_transforms.py` — impulse, edge, gap, regularity, and short-group fixtures.
- [ ] `tests/test_normalize_baseline.py` and `tests/test_transform_api.py` — denominator, baseline, evidence, and full-recipe fixtures.
- [x] `.venv/` and pytest — established by Phase 1.

## Manual-Only Verifications

All Phase 2 behaviors have automated structural, analytic, numeric-tolerance, mutation, and grouped-equivalence verification.

## Validation Sign-Off

- [x] All planned tasks have an automated command or Wave 0 dependency.
- [x] Sampling continuity: no three consecutive tasks lack automated verification.
- [x] Wave 0 covers all missing test infrastructure.
- [x] No watch-mode flags are used.
- [x] Feedback latency target is under 60 seconds.
- [x] `nyquist_compliant: true` is set in frontmatter.

**Approval:** auto-approved 2026-07-14 under autonomous execution mandate
