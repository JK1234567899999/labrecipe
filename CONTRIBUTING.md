# Contributing to LabRecipe

Thank you for improving transparent experimental-data analysis. By participating, you agree
to follow [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md).

## Before opening work

1. Search existing [issues](https://github.com/JK1234567899999/labrecipe/issues).
2. Open or comment on an issue before a large change so scope and scientific intent are clear.
3. Keep pull requests small, focused, and independently reviewable.
4. Base work on the current default branch and do not mix unrelated formatting or generated
   changes.

Bug reports should include a minimal redistributable source/recipe, LabRecipe and Python
versions, operating system, exact stable diagnostic codes, expected behavior, and actual
behavior. Remove sensitive experimental data.

## Pull requests

- Explain the user-visible scientific or maintenance outcome and its limits.
- Add focused tests first or with the implementation; include dirty and edge cases.
- Preserve raw-input immutability, named-stage non-mutation, group/replicate isolation,
  deterministic ordering, typed errors, and atomic publication.
- Update documentation and CHANGELOG.md for public behavior.
- Regenerate the recipe schema when its authoritative model changes.
- Run the commands in [DEVELOPMENT.md](DEVELOPMENT.md).
- Link the issue and state any compatibility or reproducibility impact.

## Adding or changing a public scientific method

A method contribution is incomplete unless it includes all of the following:

1. A strict typed parameter model with explicit defaults and finite bounds.
2. Documented assumptions, caveats, and an appropriate primary citation.
3. Explicit unit, sampling, axis, group/replicate, missing/non-finite, and short-data
   preconditions.
4. Analytical numerical controls plus clean, dirty, and failure fixtures.
5. Tests proving input/prior-stage non-mutation and no cross-group or cross-replicate leakage.
6. Stable structured diagnostics for every rejected precondition.
7. Complete effective-parameter, method/provider, mask, exclusion, unit, and lineage evidence.
8. Reference-oriented numerical tolerances and semantic figure checks where relevant.
9. User documentation, recipe examples, and an Unreleased changelog entry.

Candidate detectors must remain candidates rather than automatic physical conclusions or
silent exclusions. New methods may not add executable YAML, implicit parameter tuning, or
third-party plugin discovery to v1.

## Review and licensing

Maintainers review correctness, scientific transparency, tests, compatibility, documentation,
security, and scope. Contributions intentionally submitted for inclusion are accepted under
the repository's [Apache-2.0 license](LICENSE).
