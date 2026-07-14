# Releasing LabRecipe

Ordinary tests and pull requests never publish a release. Publication happens only from a
protected semantic tag through the repository's trusted PyPI environment.

## One-time repository setup

1. Recheck that the `labrecipe` package name, GitHub repository name, documentation address,
   and project trademark position are available and appropriate before the first public tag.
2. On PyPI, configure a Trusted Publisher for this repository, workflow
   `.github/workflows/release.yml`, and environment `pypi`. Do not create a reusable upload
   credential.
3. In GitHub, create the protected `pypi` environment, restrict its deployment branches/tags,
   and require maintainer review. Protect signed release tags and the default branch.

## Preflight

1. Require the CI quality job and all 18 compatibility combinations: Ubuntu, macOS, and
   Windows; Python 3.12, 3.13, and 3.14; core and Excel installs.
2. Confirm `uv.lock` is current with `uv lock --check` and that Dependabot has no unresolved
   security update relevant to the release.
3. Update `CHANGELOG.md`, `pyproject.toml`, and `CITATION.cff` to one semantic version. Export
   and check the recipe schema, then run the commands in `DEVELOPMENT.md`.
4. Build locally and inspect exactly one source archive and one `py3-none-any` wheel. Run Twine
   and the core/Excel wheel smoke checks; review the archive inventories.

## Publish

1. Create a signed, protected tag `vX.Y.Z` whose value exactly matches the project and CFF
   versions, and push that tag once.
2. Review the release workflow's build job. It must test the distributions, upload the exact
   wheel and source archive with `SHA256SUMS`, and hand those immutable bytes to the publish
   job without rebuilding.
3. Approve the protected `pypi` environment only after checking artifact names, SHA-256 values,
   workflow provenance, and generated attestations. The publish job receives short-lived OIDC
   authority only in this environment.

## Post-publication

1. In fresh environments, install `labrecipe` and `labrecipe[excel]` from PyPI and repeat the
   CLI/API clean, dirty, grouped, and named-range workbook smoke checks.
2. Verify the published metadata, license, documentation links, hashes, and attestations on
   PyPI, then create matching GitHub release notes from the changelog.

## Incident response

PyPI files are immutable. If a release is defective, stop further approvals, preserve workflow
logs and hashes, and yank the affected version with a precise reason. Do not overwrite or reuse
the tag or version; fix forward with a new patch release. For a vulnerability or compromised
dependency/workflow, follow `SECURITY.md`, coordinate disclosure, revoke affected repository or
environment access, and rotate any unrelated credentials that may have been exposed.
