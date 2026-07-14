---
phase: 3
slug: analysis-and-evidence-bearing-visualization
status: draft
nyquist_compliant: true
wave_0_complete: false
created: 2026-07-14
---

# Phase 3 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest 9.x |
| **Config file** | `pyproject.toml` — established in Phase 1 |
| **Quick run command** | `.venv/bin/python -m pytest tests/test_analysis_models.py tests/test_summary_analysis.py tests/test_eda_analysis.py tests/test_candidate_analysis.py tests/test_visualization.py -q --tb=short` |
| **Full suite command** | `.venv/bin/python -m pytest -q` |
| **Estimated runtime** | <45 seconds for Phase 3 focused tests |

## Sampling Rate

- **After every task commit:** Run the task's focused `.venv/bin/python -m pytest ... -q` command.
- **After every plan wave:** Run `.venv/bin/python -m pytest -q`.
- **Before phase verification:** Full suite, semantic figure tests, `git diff --check`, and no-write/no-mutation integration tests must pass.
- **Max feedback latency:** 45 seconds.

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|-----------|-------------------|-------------|--------|
| 03-01-01 | 01 | 1 | ANL-02 | unit/contract | `.venv/bin/python -m pytest tests/test_analysis_models.py -q` | ❌ W0 | ⬜ pending |
| 03-01-02 | 01 | 1 | ANL-01, ANL-02 | component | `.venv/bin/python -m pytest tests/test_summary_analysis.py -q` | ❌ W0 | ⬜ pending |
| 03-02-01 | 02 | 2 | ANL-03 | component | `.venv/bin/python -m pytest tests/test_eda_analysis.py -q` | ❌ W0 | ⬜ pending |
| 03-02-02 | 02 | 2 | ANL-04 | component | `.venv/bin/python -m pytest tests/test_candidate_analysis.py -q` | ❌ W0 | ⬜ pending |
| 03-03-01 | 03 | 3 | VIZ-01, VIZ-03 | semantic/render | `.venv/bin/python -m pytest tests/test_visualization.py -q -k 'spec or format or evidence or state'` | ❌ W0 | ⬜ pending |
| 03-03-02 | 03 | 3 | VIZ-02, VIZ-03 | integration | `.venv/bin/python -m pytest tests/test_visualization.py tests/test_scientific_api.py -q` | ❌ W0 | ⬜ pending |
| 03-03-03 | 03 | 3 | ANL-01..04, VIZ-01..03 | vertical integration | `.venv/bin/python -m pytest tests/test_scientific_api.py -q -W error` | ❌ W0 | ⬜ pending |

## Wave 0 Requirements

- [ ] `tests/test_analysis_models.py` and `tests/test_summary_analysis.py` — result and summary contracts.
- [ ] `tests/test_eda_analysis.py` and `tests/test_candidate_analysis.py` — EDA/candidate fixtures.
- [ ] `tests/test_visualization.py` and `tests/test_scientific_api.py` — semantic renderer and vertical-slice integration.
- [ ] Matplotlib is available through project runtime dependencies and tests force a headless backend.

## Manual-Only Verifications

All Phase 3 behaviors have automated verification. Visual polish is secondary to semantic plot-data/specification tests and is not a manual gate.

## Validation Sign-Off

- [x] All planned tasks have an automated command or Wave 0 dependency.
- [x] Sampling continuity: no three consecutive tasks lack automated verification.
- [x] Wave 0 covers all missing test infrastructure.
- [x] No watch-mode flags are used.
- [x] Feedback latency target is under 45 seconds.
- [x] `nyquist_compliant: true` is set in frontmatter.

**Approval:** auto-approved 2026-07-14 under autonomous execution mandate
