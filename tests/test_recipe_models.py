from __future__ import annotations

import pytest
from pydantic import ValidationError

from labrecipe.hashing import canonical_json
from labrecipe.recipe.models import Recipe, recipe_json_schema


def valid_mapping() -> dict[str, object]:
    return {
        "schema_version": 1,
        "source": {"path": "data/input.csv", "format": "csv"},
        "columns": [
            {"name": "time", "role": "axis", "unit": "s"},
            {"name": "current", "role": "signal", "unit": "A"},
        ],
        "transforms": [
            {
                "id": "smooth",
                "operation": "rolling",
                "input_stage": "raw",
                "output_stage": "smoothed",
                "parameters": {"window": 3},
            }
        ],
    }


def test_recipe_is_frozen_strict_and_fully_defaulted() -> None:
    recipe = Recipe.model_validate(valid_mapping())

    assert recipe.source.parser.encoding == "utf-8"
    assert recipe.source.parser.delimiter == ","
    assert recipe.source.parser.keep_default_na is False
    assert recipe.validation.minimum_observations == 2
    assert recipe.outputs.figure_formats == ("png",)
    with pytest.raises(ValidationError, match="frozen"):
        recipe.random_seed = 4  # type: ignore[misc]
    with pytest.raises(TypeError):
        recipe.transforms[0].parameters["window"] = 5  # type: ignore[index]


def test_recipe_rejects_unknown_fields_and_wrong_strict_types() -> None:
    unknown = valid_mapping()
    unknown["surprise"] = True
    with pytest.raises(ValidationError, match="Extra inputs"):
        Recipe.model_validate(unknown)

    wrong = valid_mapping()
    wrong["random_seed"] = "7"
    with pytest.raises(ValidationError, match="valid integer"):
        Recipe.model_validate(wrong)


@pytest.mark.parametrize(
    ("field", "values", "message"),
    [
        ("columns", [{"name": "x", "role": "axis", "unit": "s"}] * 2, "unique"),
        (
            "transforms",
            [
                {"id": "same", "operation": "one", "output_stage": "a"},
                {"id": "same", "operation": "two", "output_stage": "b"},
            ],
            "unique",
        ),
    ],
)
def test_recipe_rejects_duplicate_names_and_ids(
    field: str, values: list[dict[str, object]], message: str
) -> None:
    mapping = valid_mapping()
    mapping[field] = values
    with pytest.raises(ValidationError, match=message):
        Recipe.model_validate(mapping)


def test_recipe_rejects_absolute_or_escaping_source_paths() -> None:
    for source_path in ("/tmp/data.csv", "../data.csv", "C:/data.csv"):
        mapping = valid_mapping()
        mapping["source"] = {"path": source_path, "format": "csv"}
        with pytest.raises(ValidationError, match="recipe directory"):
            Recipe.model_validate(mapping)


def test_recipe_schema_describes_version_and_forbids_unknown_fields() -> None:
    schema = recipe_json_schema()

    assert schema["properties"]["schema_version"]["const"] == 1
    assert schema["additionalProperties"] is False


@pytest.mark.parametrize(("format", "delimiter"), [("csv", ","), ("tsv", "\t")])
def test_omitted_and_explicit_format_delimiters_have_same_canonical_identity(
    format: str, delimiter: str
) -> None:
    omitted = valid_mapping()
    omitted["source"] = {"path": f"data/input.{format}", "format": format}
    explicit = valid_mapping()
    explicit["source"] = {
        "path": f"data/input.{format}",
        "format": format,
        "parser": {"delimiter": delimiter},
    }

    omitted_recipe = Recipe.model_validate(omitted)
    explicit_recipe = Recipe.model_validate(explicit)

    assert omitted_recipe.source.parser.delimiter == delimiter
    assert canonical_json(omitted_recipe) == canonical_json(explicit_recipe)
