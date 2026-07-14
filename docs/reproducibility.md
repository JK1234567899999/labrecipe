# Reproducibility contract

LabRecipe distinguishes scientific equivalence from incidental file identity. The same raw
bytes and resolved recipe must reproduce the same logical evidence under the following
three-level contract.

## 1. Exact logical equivalence

These facts are exact:

- schema, column names/order, shapes, dtypes, and named stage order;
- roles, units, group/replicate columns and labels;
- source-row identities, NaN and positive/negative-infinity masks;
- missing, imputed, excluded, edge, and gap masks;
- diagnostic code/severity/count and provenance graph structure;
- effective parameters, provider records, artifact inventory, controlled paths, and trace
  references to raw SHA-256 and resolved recipe hash.

Structural mismatch fails before any floating comparison. Broadcasting or tolerance cannot
hide changed rows, units, groups, masks, or lineage.

## 2. Artifact-specific numerical equivalence

Floating columns compare candidate values to reference values under the exact rtol and atol
declared for that artifact and column:

absolute(candidate - reference) <= atol + rtol * absolute(reference)

Finite positions are compared only after exact non-finite masks match. Every floating artifact
must have a declared tolerance; there is no global approximate-equality escape hatch.

## 3. Environment-specific rendered bytes

PNG, SVG, and PDF bytes can vary with operating system, Matplotlib, backend, FreeType, fonts,
and metadata. Same-environment byte stability is useful evidence, but universal cross-platform
image-byte identity is not a scientific acceptance criterion. Cross-environment figure
equivalence uses the exact plot specification, semantic layers, units, diagnostics, and
source-data/analysis references.

## Run identity and manifest

The immutable submitted YAML bytes and hash are preserved separately from the fully defaulted
resolved recipe. Resolved identity includes the ordered operation/provider/version/API facts.
The run identity derives from the raw input SHA-256, resolved recipe hash, LabRecipe version,
and ordered provider facts; observation time and machine facts do not change it.

manifest.json records source/parser facts, submitted and resolved recipe hashes, Python,
LabRecipe and dependency versions, platform/locale/timezone, renderer facts, resolved plan,
operation-specific RNG evidence, ordered steps, diagnostics, and every non-manifest artifact
size/SHA-256. Each scientific artifact references named stages, lineage IDs, exact columns,
units, raw hash, and resolved recipe hash.

The manifest does not inventory itself. Publication writes immutable bytes in a sibling
staging directory, validates hashes and the on-disk inventory, writes the manifest last, and
atomically publishes without replacement.

## Reproducing a run in v1

Retain the original source bytes, submitted recipe, resolved recipe, complete bundle, package
version, and recorded environment/provider facts. Execute the recipe into a fresh directory
and compare exact facts first, numerical artifacts with their policies second, and rendered
figures semantically.

Version 0.1 deliberately has no command named labrecipe verify. Re-execution and semantic
comparison are documented here and tested internally; a stable public verification command
and external provenance exchange formats are deferred until their interface can be supported
without weakening this contract.
