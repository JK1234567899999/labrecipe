# Security policy

## Supported versions

| Version | Supported |
|---|---|
| 0.1.x | Yes |
| Earlier or unreleased development snapshots | No |

Security fixes are applied to the latest supported 0.1.x release. This policy will be updated
when a later stable line is released.

## Report a vulnerability privately

Do not open a public issue, discussion, pull request, or social-media post for a suspected
vulnerability. Submit a private GitHub Security Advisory directly to the maintainers:

https://github.com/JK1234567899999/labrecipe/security/advisories/new

Include affected version, operating system and Python version, impact, minimal reproduction,
relevant source/recipe facts with sensitive data removed, and any proposed mitigation. Never
attach confidential experimental data or credentials.

Maintainers target an initial response within seven calendar days. Confirmation, severity,
fix timing, and release timing depend on reproducibility and impact. Reporter and maintainers
will coordinate disclosure so users have a reasonable opportunity to update before technical
details become public. Credit is offered when desired and safe.

## Scope

In scope are the LabRecipe package and CLI, recipe/YAML parsing, CSV/TSV/XLSX readers,
filesystem and atomic publication behavior, dependency or supply-chain vulnerabilities,
packaging metadata, and GitHub Actions/release workflows. Vulnerabilities in dependencies
should be reported here when LabRecipe's supported use exposes them; maintainers may coordinate
with the upstream project.

General bugs, scientific-method disagreements without a security impact, and requests for new
features belong in the public issue tracker after removing private data.
