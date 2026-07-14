---
phase: 5
slug: real-data-validation-and-release-hardening
status: in_progress
nyquist_compliant: true
wave_0_complete: true
created: 2026-07-14
---

# Phase 5 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest 9.x + Sphinx/MyST + build/Twine + GitHub Actions static checks |
| **Config file** | `pyproject.toml` and `.github/workflows/*.yml` |
| **Quick run command** | `.venv/bin/python -m pytest tests/test_examples.py tests/test_docs.py tests/test_distribution.py tests/test_workflows.py -q --tb=short` |
| **Full suite command** | `.venv/bin/python -m pytest -q && .venv/bin/python -m sphinx -W --keep-going -b html docs docs/_build/html && .venv/bin/python -m build && .venv/bin/python -m twine check dist/*` |
| **Estimated runtime** | <3 minutes locally; compatibility matrix runs separately on CI |

## Sampling Rate

- **After every task commit:** Run the focused `.venv/bin/python -m pytest ... -q` command in that task.
- **After every plan wave:** Run `.venv/bin/python -m pytest -q`; after documentation exists also build docs with warnings as errors.
- **Before phase verification:** Full local suite/docs/build/Twine checks and the complete required CI matrix must pass.
- **Max feedback latency:** 3 minutes locally.

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|-----------|-------------------|-------------|--------|
| 05-01-01 | 01 | 1 | OSS-02 | fixture/contract | `.venv/bin/python -m pytest tests/test_example_inventory.py -q` | ✅ | ✅ passed |
| 05-01-02 | 01 | 1 | OSS-02 | integration | `.venv/bin/python -m pytest tests/test_examples.py -q` | ✅ | ✅ passed |
| 05-02-01 | 02 | 2 | OSS-03 | docs/executable | `.venv/bin/python -m pytest tests/test_docs.py -q && .venv/bin/python -m sphinx -W --keep-going -b html docs docs/_build/html` | ✅ | ✅ passed |
| 05-02-02 | 02 | 2 | OSS-04 | repository metadata | `.venv/bin/python -m pytest tests/test_community_files.py -q` | ✅ | ✅ passed |
| 05-03-01 | 03 | 3 | OSS-01 | distribution/workflow | `.venv/bin/python -m pytest tests/test_distribution.py tests/test_workflows.py -q && .venv/bin/python -m build` | ✅ | ✅ passed |
| 05-03-02 | 03 | 3 | OSS-04 | release/security | `.venv/bin/python -m pytest tests/test_workflows.py -q -k 'release or oidc or permissions or pin'` | ✅ | ✅ passed |

## Wave 0 Requirements

- [x] Four example directories with source, recipe, expected invariants, and provenance/license records.
- [x] `tests/test_example_inventory.py`, `tests/test_examples.py`, `tests/test_docs.py`, `tests/test_community_files.py`, `tests/test_distribution.py`, and `tests/test_workflows.py`.
- [x] Sphinx/MyST, Twine, and workflow-validation dependencies declared and installed in the development environment.
- [x] GitHub Actions CI/release files and clean-wheel smoke helper.

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| First public PyPI publication and protected-environment handoff | OSS-04 | External PyPI/GitHub owner configuration and irreversible public publication are outside test execution | Follow `RELEASING.md` only after all CI jobs pass; confirm Trusted Publisher, protected `pypi` environment, tag/version, artifact hashes/attestations, then verify a fresh public install. |

## Validation Sign-Off

- [x] All planned tasks have an automated command or Wave 0 dependency.
- [x] Sampling continuity: no three consecutive tasks lack automated verification.
- [x] Wave 0 covers all missing test infrastructure.
- [x] No watch-mode flags are used.
- [x] Local feedback latency target is under 3 minutes.
- [x] `nyquist_compliant: true` is set in frontmatter.
- [x] Focused distribution/workflow verification passed 10 tests.
- [x] Full `-W error` suite passed 353 tests; Ruff, strict public-core mypy, clean Sphinx,
  build/Twine, and actual core plus Excel/XLSX exact-wheel smoke all passed.

**Approval:** auto-approved 2026-07-14 under autonomous execution mandate
