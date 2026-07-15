---
quick_id: 260715-kgp
status: complete
completed: 2026-07-15
implementation_commits:
  - b04f6c4
  - 9bf4d84
  - 426ca4c
---

# Quick Task 260715-kgp Summary

## Outcome

LabRecipe now has an owner-controlled public release path from the canonical GitHub repository
to PyPI without reusable credentials.

- Repository: https://github.com/JK1234567899999/labrecipe
- PyPI: https://pypi.org/project/labrecipe/0.1.1/
- GitHub Release: https://github.com/JK1234567899999/labrecipe/releases/tag/v0.1.1
- Successful release run: https://github.com/JK1234567899999/labrecipe/actions/runs/29396306314

## Delivered

- Replaced all placeholder public URLs with the authenticated personal repository and pushed
  `main` without prematurely pushing a release tag.
- Configured repository defaults, strict 19-check main protection, protected semantic-version
  tags, and a manually approved `pypi` deployment environment.
- Registered the existing RSA public key as a GitHub signing key and created SSH-signed release
  tags.
- Registered the PyPI pending Trusted Publisher for
  `JK1234567899999/labrecipe`, workflow `release.yml`, environment `pypi`.
- Corrected CI to invoke pytest as a module and observed one quality job plus all 18 OS/Python/
  extra compatibility jobs pass for package 0.1.1.
- Diagnosed the failed 0.1.0 publication as an annotated-tag-object SHA being used instead of
  the PyPA action's underlying commit SHA. No 0.1.0 distribution reached PyPI.
- Published 0.1.1 through GitHub OIDC after pinning the signed PyPA v1.13.0 release's underlying
  commit `ed0c53931b1dc9bd32cbe73a98c7f6766f8a527e`.
- Attached the exact CI-built wheel, sdist, and `SHA256SUMS` to the GitHub Release.

## Verification

- Local: 353 warnings-as-errors tests, Ruff, mypy, Sphinx, twine, core smoke, and Excel smoke.
- Hosted CI: quality plus 18 compatibility jobs passed on run `29396122449`.
- Release: build and publish jobs passed on run `29396306314`.
- Public install: a clean Python 3.12 environment installed `labrecipe==0.1.1`; import reported
  `0.1.1` and the `labrecipe` CLI exposed all five commands.
- Integrity: PyPI and GitHub Release report matching SHA-256 digests:
  - wheel: `5a8d66a3124ae84c6dd96c1d5dba7c5ab943dda08e7a2f511142eab1e53adf7c`
  - sdist: `0d6420208035a837ff50eaad62d5227acd4f69084ce618a3f9a53122ec60a130`
- PyPI exposes one provenance attestation bundle for each distribution.

## Signing Note

The protected `v0.1.1` tag contains a valid SSH signature and cannot be rewritten under the tag
ruleset. GitHub's API labels the historical signature `no_user` because the tagger address was a
local hostname rather than an address linked to the account. Repository-local `user.email` is now
`218270812+JK1234567899999@users.noreply.github.com` so future commits and tags can be associated
with the registered signing key.
