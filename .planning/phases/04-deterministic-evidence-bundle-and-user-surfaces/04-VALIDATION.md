---
phase: 4
slug: deterministic-evidence-bundle-and-user-surfaces
status: draft
nyquist_compliant: true
wave_0_complete: false
created: 2026-07-14
---

# Phase 4 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest 9.x with Click `CliRunner` |
| **Config file** | `pyproject.toml` — established in Phase 1; Plan 04-01 adds the `excel` extra and Plan 04-04 console entry point |
| **Quick run command** | `.venv/bin/python -m pytest tests/test_excel_source.py tests/test_serialization.py tests/test_provenance.py tests/test_artifact_store.py tests/test_cli_api_parity.py -q --tb=short` |
| **Full suite command** | `.venv/bin/python -m pytest -q && .venv/bin/python -m build` |
| **Estimated runtime** | <90 seconds for Phase 4 focused tests |

## Sampling Rate

- **After every task commit:** Run the task's focused `.venv/bin/python -m pytest ... -q` command.
- **After every plan wave:** Run `.venv/bin/python -m pytest -q`.
- **Before phase verification:** Full suite, built-wheel core/CLI/Excel-extra smoke tests, repeat-run scientific hash comparison, failure cleanup, and `git diff --check` must pass.
- **Max feedback latency:** 90 seconds.

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|-----------|-------------------|-------------|--------|
| 04-01-01 | 01 | 1 | ING-02 | schema/component | `.venv/bin/python -m pytest tests/test_excel_source.py -q -k 'schema or range or extra'` | ❌ W0 | ⬜ pending |
| 04-01-02 | 01 | 1 | ING-02 | adversarial/component | `.venv/bin/python -m pytest tests/test_excel_source.py -q` | ❌ W0 | ⬜ pending |
| 04-02-01 | 02 | 1 | EVD-04, EVD-05 | unit/golden | `.venv/bin/python -m pytest tests/test_serialization.py tests/test_randomness.py -q` | ❌ W0 | ⬜ pending |
| 04-02-02 | 02 | 1 | EVD-02, EVD-03, EVD-05 | contract | `.venv/bin/python -m pytest tests/test_provenance.py -q` | ❌ W0 | ⬜ pending |
| 04-03-01 | 03 | 2 | EVD-01, EVD-03, EVD-05 | integration | `.venv/bin/python -m pytest tests/test_bundle.py -q` | ❌ W0 | ⬜ pending |
| 04-03-02 | 03 | 2 | EVD-06 | fault/security | `.venv/bin/python -m pytest tests/test_artifact_store.py -q` | ❌ W0 | ⬜ pending |
| 04-04-01 | 04 | 3 | API-01, API-02 | contract/parity | `.venv/bin/python -m pytest tests/test_engine_modes.py tests/test_cli_api_parity.py -q` | ❌ W0 | ⬜ pending |
| 04-04-02 | 04 | 3 | API-03, all Phase 4 | integration/distribution | `.venv/bin/python -m pytest tests/test_cli.py tests/test_cli_api_parity.py -q && .venv/bin/python -m build` | ❌ W0 | ⬜ pending |

## Wave 0 Requirements

- [ ] `tests/test_excel_source.py` plus generated workbook fixtures — bounded sheet/range/formula/merge/hidden/limit coverage.
- [ ] `tests/test_serialization.py`, `tests/test_randomness.py`, and `tests/test_provenance.py` — deterministic byte and traceability contracts.
- [ ] `tests/test_bundle.py` and `tests/test_artifact_store.py` — exact inventory and publication fault/security fixtures.
- [ ] `tests/test_engine_modes.py`, `tests/test_cli.py`, and `tests/test_cli_api_parity.py` — no-write, parity, exit-code, entry-point, and complete-run coverage.
- [x] `.venv/`, pytest, and build tooling — established by Phase 1.

## Manual-Only Verifications

All Phase 4 behaviors have automated verification. Cross-platform installation and renderer variation expand in Phase 5 CI rather than becoming manual Phase 4 gates.

## Validation Sign-Off

- [x] All planned tasks have an automated command or Wave 0 dependency.
- [x] Sampling continuity: no three consecutive tasks lack automated verification.
- [x] Wave 0 covers all missing test infrastructure.
- [x] No watch-mode flags are used.
- [x] Feedback latency target is under 90 seconds.
- [x] `nyquist_compliant: true` is set in frontmatter.

**Approval:** auto-approved 2026-07-14 under autonomous execution mandate
