# Quickstart

## Install

LabRecipe requires Python 3.12 or newer. Install the core package for CSV and TSV sources:

~~~console
python -m pip install labrecipe
~~~

Install the optional bounded XLSX reader when a recipe names an xlsx source:

~~~console
python -m pip install "labrecipe[excel]"
~~~

For a local wheel built from this repository, replace labrecipe with the wheel path. The
commands below are tested against the committed clean time-series example.

## Five-minute CLI workflow

Run these commands from the repository root:

~~~console
labrecipe validate examples/clean_time_series/recipe.yaml
labrecipe inspect examples/clean_time_series/recipe.yaml
labrecipe plan examples/clean_time_series/recipe.yaml
labrecipe explain examples/clean_time_series/recipe.yaml
labrecipe run examples/clean_time_series/recipe.yaml --output clean-bundle
~~~

validate and plan/explain do not read the scientific source. inspect reads and diagnoses it
without running transforms, analyses, figures, or writing an output bundle. run requires a
previously nonexistent output directory and publishes it atomically only after its complete
inventory and hashes validate.

The resulting clean-bundle contains the submitted and resolved recipes, raw and derived
stage data, metric tables, figure assets, diagnostics, a quality report, and manifest.json.
The manifest connects every scientific artifact to the raw SHA-256 and resolved recipe hash.

Add --format json to any command for canonical machine-readable output.

## Equivalent Python workflow

~~~python
from pathlib import Path

from labrecipe import run_recipe

recipe = Path("examples/clean_time_series/recipe.yaml")
result = run_recipe(recipe, Path("clean-bundle-api"))

print(result.manifest.identity.run_id)
print(result.manifest_sha256)
print(result.artifact_paths)
~~~

run_recipe delegates to the same engine and defaults as the CLI. Always use a fresh target;
LabRecipe refuses to overwrite an existing directory.

## Next steps

- {doc}recipe-schema explains every top-level recipe section.
- {doc}cli-api documents all dry-run boundaries, signatures, and exit codes.
- {doc}methods states method assumptions and interpretation limits.
- {doc}reproducibility defines what is exact, tolerance-based, or environment-specific.
- The four committed controls are described in ../examples/README.md.
