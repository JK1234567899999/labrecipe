# Troubleshooting

Automate against Diagnostic.code, severity, stage, count, location, details, and hint. Human
message prose may improve without changing the public machine contract.

## Recipe and parser

| Stable code | Action |
|---|---|
| RECIPE_YAML_INVALID | Check UTF-8, duplicate keys, tags, aliases, nesting, and YAML syntax. Use ordinary finite data only. |
| RECIPE_SCHEMA_INVALID | Correct the exact reported location and strict type; remove unknown keys. |
| SOURCE_NOT_FOUND or SOURCE_NOT_FILE | Keep source.path relative to the recipe and confirm the immutable input exists as a regular file. |
| SOURCE_FORMAT_MISMATCH | Make source.format, extension, delimiter, and selected reader agree. |
| SOURCE_DELIMITER_INVALID or SOURCE_HEADER_INVALID | Declare the exported delimiter/header and inspect the raw bytes rather than editing them. |
| SOURCE_PARSE_FAILED | Declare encoding, decimal, thousands, NA tokens, quoting, date policy, and dtypes explicitly. |

## Units, missingness, and sampling

| Stable code | Action |
|---|---|
| UNIT_MISSING or UNIT_INVALID | Declare a valid Pint unit, or unitless true where scientifically correct. |
| UNIT_INCOMPATIBLE or UNIT_DIMENSION_MISMATCH | Convert only compatible physical dimensions and verify the declared source unit. |
| COLUMN_MISSING_VALUES or COLUMN_NONFINITE_VALUES | Add an explicit missing.handle policy; inspection itself never repairs values. |
| AXIS_NON_MONOTONIC or AXIS_DUPLICATE | Add sort.stable or duplicates.handle only when justified and retain their masks. |
| AXIS_IRREGULAR_SAMPLING or AXIS_GAP | Choose a method-specific gap/sampling policy; do not smooth, filter, integrate, or differentiate across an undocumented gap. |
| SMOOTH_SAMPLING_MISMATCH or SIGNAL_SAMPLING_MISMATCH | Check axis unit, interval, regularity, group length, and explicit sampling parameter. |

## Excel extra

SOURCE_PROVIDER_UNAVAILABLE during plan means the recipe selected XLSX but openpyxl is absent.
Install the optional provider with:

~~~console
python -m pip install "labrecipe[excel]"
~~~

Then keep one visible named worksheet, one closed A1 range, and explicit formula/merged-cell
policies. Legacy xls, macro-enabled xlsm, unbounded sheets, and implicit multi-sheet selection
are outside v1.

## Output and artifact failures

| Stable code | Action |
|---|---|
| ARTIFACT_TARGET_EXISTS | Choose a new output directory. LabRecipe never overwrites a successful bundle. |
| ARTIFACT_SOURCE_TARGET_OVERLAP or SOURCE_OUTPUT_ALIAS | Put output outside the immutable source path. |
| ARTIFACT_TARGET_SYMLINK or ARTIFACT_TARGET_ALIAS | Use a normalized real destination with a real existing parent. |
| ARTIFACT_PATH_COLLISION or ARTIFACT_ID_COLLISION | Report a package defect; a controlled artifact path or ID was emitted twice. |
| ARTIFACT_DISK_INVENTORY_MISMATCH or ARTIFACT_POST_WRITE_MISMATCH | Preserve the failed diagnostics and report the filesystem/environment; no successful target should remain. |
| MANIFEST_ARTIFACT_BYTES_MISMATCH | Do not edit bundle files in place; regenerate into a new directory from source and recipe. |

CLI exit 2 means usage/recipe/registry, exit 3 means source/data/science, and exit 4 means
rendering/serialization/artifact publication. Failed publication removes its staging
directory and does not replace an existing result.
