# LabRecipe

LabRecipe is a Python 3.12+ foundation for recipe-driven, reproducible inspection of one
local experimental CSV or TSV file. Phase 1 safely validates a versioned YAML recipe,
fingerprints the raw bytes, records every parser option, validates declared column roles and
physical units, and reports quality findings for the complete dataset and each group.

## Install for development

```bash
python -m venv .venv
.venv/bin/python -m pip install -e '.[dev]'
```

## Recipe

Every parser choice, scientific role, and unit is explicit. Paths are relative to the recipe.

```yaml
schema_version: 1
source:
  path: experiment.csv
  format: csv
  parser:
    encoding: utf-8
    delimiter: ","
    header: 0
    decimal: "."
    thousands: null
    na_values: [""]
    keep_default_na: false
    quoting: 0
    date_policy: none
    date_columns: []
    engine: python
    dtypes: {}
columns:
  - name: time
    role: axis
    unit: s
  - name: current
    role: signal
    unit: A
  - name: sample
    role: metadata
    unitless: true
validation:
  promote_warnings: []
  minimum_observations: 2
  gap_factor: 5.0
transforms: []
analyses: []
figures: []
outputs:
  directory: labrecipe-output
  data_formats: [csv]
  figure_formats: [png]
random_seed: 42
```

## Python inspection

```python
from labrecipe import inspect_source, load_recipe, plan_recipe, validate_recipe

recipe = load_recipe("recipe.yaml")
validate_recipe(recipe)
plan = plan_recipe(recipe)
result = inspect_source(recipe)

print(result.resolved_recipe_hash)
print(result.source_facts.sha256)
for diagnostic in result.diagnostics:
    print(diagnostic.render())
```

`load_recipe` preserves submitted bytes and returns the immutable resolved recipe.
`validate_recipe` checks the typed schema without opening scientific data. `plan_recipe`
resolves operation and stage references before source access. `inspect_source` then hashes and
parses the same byte value, validates roles and Pint units, and returns source facts, parser
facts, column metadata, a defensive dataframe copy, and an `InspectionReport`.

Diagnostics have stable codes, severity, stage, count, location, structured details, and a
repair hint. Selected warning codes can be promoted to errors. Inspection **does not repair**,
sort, drop, interpolate, deduplicate, coerce, smooth, or overwrite experimental data.

## Current boundary

This release provides the Phase 1 recipe, CSV/TSV, unit, planning, and inspection contracts.
Scientific transform execution, statistical analysis, figure rendering, final evidence bundles,
Excel input, and CLI run workflows are not implemented yet. Recipes containing unregistered
operations fail during planning before the source file is opened.
