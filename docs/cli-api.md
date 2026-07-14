# CLI and Python API

Both interfaces construct the same immutable engine request. Defaults, planning, source
resolution, science, diagnostics, randomness, bundle assembly, and publication therefore do
not diverge between notebooks and automation.

## CLI

Every command accepts RECIPE and --format text or --format json.

| Command | Reads source | Runs science | Writes bundle | Meaning |
|---|---:|---:|---:|---|
| labrecipe validate | no | no | no | Parse strict YAML, resolve defaults, and validate references. |
| labrecipe plan | no | no | no | Return stages, providers, effective parameters, and outputs. |
| labrecipe explain | no | no | no | Exact alias of plan. |
| labrecipe inspect | yes | no | no | Fingerprint, parse, and report source quality. |
| labrecipe run --output DIR | yes | yes | yes | Atomically publish one complete new bundle. |

run requires a previously nonexistent output directory. It validates the target before
science, writes through a same-parent staging directory, validates the complete disk
inventory, and publishes without replacement.

### Exit status

| Status | Class |
|---:|---|
| 0 | Success. |
| 2 | CLI usage, recipe, or registry failure. |
| 3 | Source, data validation, transform, or analysis failure. |
| 4 | Rendering, serialization, inventory, or publication failure. |

Expected failures emit stable structured diagnostics and no traceback. JSON mode writes a
canonical error object to stderr.

## Stable Python functions

All recipe inputs may be a path or supported in-memory recipe input. recipe_directory is used
for byte inputs; a recipe path resolves its source relative to the recipe file.

- load_recipe(submitted, *, recipe_directory=".") -> RecipeDocument
- validate_recipe(submitted, *, recipe_directory=".", registry=None) -> RecipeDocument
- plan_recipe(submitted, *, recipe_directory=".", registry=None) -> ExecutionPlan
- explain_recipe is an exact alias of plan_recipe
- inspect_source(submitted, *, recipe_directory=".", registry=None) -> InspectionResult
- transform_source(recipe_or_loaded, *, recipe_directory=".", registry=None) -> TransformRunResult
- analyze_source(recipe_or_path, *, recipe_directory=".", registry=None) -> ScientificRunResult
- run_recipe(recipe_or_path, output_dir=None, *, recipe_directory=".", registry=None) -> RunResult

The dry functions return immutable typed evidence and do not publish scientific artifacts.
run_recipe returns the validated Manifest, manifest SHA-256, and controlled artifact paths.
Failures are typed subclasses of LabRecipeError and carry Diagnostic records.

## Generated API reference

:::{automodule} labrecipe.api
:members: load_recipe, validate_recipe, plan_recipe, explain_recipe, inspect_source, transform_source, analyze_source, run_recipe
:undoc-members:
:::
