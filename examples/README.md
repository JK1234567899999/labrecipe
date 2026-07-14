# LabRecipe representative examples

These four small datasets are synthetic, reviewable instrument-style fixtures. They are
dedicated to the public domain under CC0-1.0 and do not represent measurements or support
physical conclusions. Their purpose is to exercise LabRecipe's documented scientific and
reproducibility contracts offline.

Each directory contains one immutable source, one complete versioned recipe, and one
machine-readable `expected.json`. The expected contract checks stable diagnostic codes and
counts, source-row identities and masks, groups and replicates, units, tolerance-bearing
metrics, required artifacts, and raw-to-result trace references. Rendered image bytes are
not a cross-platform scientific acceptance criterion.

- `clean_time_series`: an exact linear trace with analytically known mean, area, and gradient.
- `dirty_time_series`: two replicates with explicit ordering, duplicate, missing, infinity,
  and acquisition-gap evidence handled by named transforms.
- `grouped_sweep`: two devices by two replicates with four known linear slopes.
- `xlsx_named_range`: the grouped sweep encoded in visible sheet `SweepData`, bounded to
  `A1:D13`; the unrelated `Notes` sheet is intentionally outside the selected source.

Run a recipe through the public interfaces, always choosing a fresh output directory:

```bash
labrecipe run examples/clean_time_series/recipe.yaml --output /private/tmp/labrecipe-clean
```

```python
from labrecipe import run_recipe

result = run_recipe("examples/clean_time_series/recipe.yaml", "/private/tmp/labrecipe-clean-api")
print(result.manifest.identity.run_id)
```

The workbook example requires the `excel` extra. Exact source hashes, sizes, provenance,
license, and scientific intent are recorded in `data_manifest.json`.
