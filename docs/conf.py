"""Sphinx configuration for the public LabRecipe documentation."""

from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

project = "LabRecipe"
author = "LabRecipe contributors"
release = "0.1.0"

extensions = [
    "myst_parser",
    "sphinx.ext.autodoc",
    "sphinx.ext.napoleon",
]
source_suffix = {".md": "markdown"}
root_doc = "index"
exclude_patterns = ["_build"]
myst_enable_extensions = ["colon_fence", "deflist", "fieldlist"]
autodoc_typehints = "description"
nitpicky = True

html_theme = "pydata_sphinx_theme"
html_title = "LabRecipe 0.1"
html_theme_options = {
    "github_url": "https://github.com/JK1234567899999/labrecipe",
    "show_toc_level": 2,
}
