# Development guide

LabRecipe supports Python 3.12, 3.13, and 3.14. The commands below are run from the repository
root on a POSIX shell; Windows contributors may use the equivalent virtual-environment paths.

## Environment

~~~console
python3.12 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -e ".[dev,docs,excel]"
~~~

The editable install is for development only. Distribution tests build and install the wheel
outside the checkout.

## Focused and full checks

~~~console
.venv/bin/python -m pytest tests/test_docs.py -q
.venv/bin/python -m pytest tests/test_community_files.py -q
.venv/bin/python -m pytest -q
.venv/bin/python -m ruff check src tests scripts
.venv/bin/python -m mypy
.venv/bin/python -m sphinx -E -W --keep-going -b html docs docs/_build/html
.venv/bin/python -m build
.venv/bin/python -m twine check dist/*
~~~

Warnings are errors in release verification. Do not weaken scientific tests, diagnostic
contracts, or tolerances to make a platform pass.

## Regenerate authoritative resources

~~~console
.venv/bin/python scripts/export_recipe_schema.py
.venv/bin/python scripts/export_recipe_schema.py --check
~~~

The generated recipe schema must be committed with its Pydantic model change. To execute the
representative corpus and exact expected contracts:

~~~console
.venv/bin/python -m pytest tests/test_example_inventory.py tests/test_examples.py -q
~~~

The examples are immutable CC0 controls. Add a new source hash, explicit provenance/license,
complete recipe, expected diagnostic/mask/unit/metric/lineage contract, and analytical intent
when changing the corpus.

## Build artifacts

Build outputs belong in dist/ and are not committed. Inspect both wheel and sdist, install the
wheel in a fresh environment outside the checkout, then verify import, labrecipe --help, and
representative CLI/API recipes. See RELEASING.md once release automation is present.
