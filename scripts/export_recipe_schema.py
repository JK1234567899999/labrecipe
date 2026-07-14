"""Export the authoritative LabRecipe v1 JSON Schema deterministically."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT = PROJECT_ROOT / "src/labrecipe/resources/recipe.schema.json"
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from labrecipe.recipe.models import Recipe  # noqa: E402


def schema_bytes() -> bytes:
    """Return sorted, indented, finite JSON with exactly one terminal LF."""

    schema: dict[str, Any] = Recipe.model_json_schema()
    rendered = json.dumps(
        schema,
        allow_nan=False,
        ensure_ascii=False,
        indent=2,
        sort_keys=True,
    )
    return f"{rendered}\n".encode()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument(
        "--check",
        action="store_true",
        help="fail instead of writing when the committed schema differs",
    )
    args = parser.parse_args()
    expected = schema_bytes()
    output = args.output.resolve(strict=False)
    if args.check:
        if not output.is_file() or output.read_bytes() != expected:
            parser.error(
                "recipe schema drift detected; run scripts/export_recipe_schema.py"
            )
        return 0
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(expected)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
