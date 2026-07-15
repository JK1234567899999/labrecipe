---
quick_id: 260715-kgp
description: 개인 GitHub 저장소 생성, canonical URL 수정, main push, CI 및 릴리스 보호 준비
must_haves:
  truths:
    - 모든 공개 프로젝트 URL이 실제 개인 GitHub 저장소를 가리킨다.
    - main 브랜치만 먼저 push되어 CI가 실행되고 미서명 릴리스 태그는 push되지 않는다.
    - 가능한 저장소 보호를 구성하고 계정 UI가 필요한 PyPI 단계를 명확히 남긴다.
  artifacts:
    - pyproject.toml
    - CITATION.cff
    - CHANGELOG.md
    - .planning/STATE.md
  key_links:
    - https://github.com/JK1234567899999/labrecipe
---

# Quick Task 260715-kgp Plan

## Task 1: Canonical repository identity

**Files:** `pyproject.toml`, `CITATION.cff`, `CHANGELOG.md`

**Action:** Replace the placeholder organization URL with the authenticated personal repository
URL, then run URL inventory, metadata tests, and distribution checks.

**Verify:** No `github.com/labrecipe/labrecipe` references remain and focused metadata tests pass.

**Done:** One atomic local commit contains the canonical identity change.

## Task 2: Create and validate the GitHub repository

**Files:** GitHub repository settings and `origin`

**Action:** Create a public personal repository, push `main` without tags, set conservative
repository defaults, and observe the quality plus 18 compatibility jobs.

**Verify:** `origin` resolves to the intended repository, remote `main` matches local HEAD, and all
19 GitHub Actions jobs pass.

**Done:** The public repository is usable while `v0.1.0` remains local until signing and protected
publication are ready.

## Task 3: Protect and record the release boundary

**Files:** `.planning/STATE.md`, quick-task summary

**Action:** Configure supported main-branch/environment protections, inspect local signing options,
and record any PyPI UI-only owner gate without creating a reusable credential.

**Verify:** GitHub settings are read back through the API, the worktree is clean, and the summary
distinguishes completed infrastructure from owner-authenticated PyPI actions.

**Done:** External state and remaining release gates are reproducibly documented.
