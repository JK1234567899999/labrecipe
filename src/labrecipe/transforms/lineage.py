"""Deterministic, domain-separated transform lineage identifiers."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from ..data.models import ColumnMetadata, ParserFacts
from ..hashing import hash_canonical_json

_RAW_DOMAIN = "labrecipe.raw-lineage.v1"
_DERIVED_DOMAIN = "labrecipe.stage-lineage.v1"


def _identifier(payload: Mapping[str, Any]) -> str:
    return f"sha256:{hash_canonical_json(payload)}"


def raw_lineage_id(
    *,
    source_hash: str,
    recipe_hash: str,
    parser_facts: ParserFacts | Mapping[str, Any],
    column_metadata: Sequence[ColumnMetadata],
) -> str:
    parser = parser_facts.as_record() if isinstance(parser_facts, ParserFacts) else parser_facts
    columns = [
        {
            "name": item.name,
            "role": item.role.value,
            "dtype": item.dtype,
            "unit": item.unit,
            "unitless": item.unitless,
            "compatible_with": item.compatible_with,
        }
        for item in column_metadata
    ]
    return _identifier(
        {
            "domain": _RAW_DOMAIN,
            "source_hash": source_hash,
            "recipe_hash": recipe_hash,
            "parser_facts": parser,
            "column_metadata": columns,
        }
    )


def derive_lineage_id(
    *,
    parent_lineage_id: str,
    step_id: str,
    operation: str,
    provider: str,
    provider_version: str,
    provider_api: str,
    effective_parameters: Mapping[str, Any],
    input_stage: str,
    output_stage: str,
    input_columns: Sequence[str],
    output_columns: Sequence[str],
) -> str:
    return _identifier(
        {
            "domain": _DERIVED_DOMAIN,
            "parent": parent_lineage_id,
            "step_id": step_id,
            "operation": operation,
            "provider": provider,
            "provider_version": provider_version,
            "provider_api": provider_api,
            "parameters": effective_parameters,
            "input_stage": input_stage,
            "output_stage": output_stage,
            "input_columns": list(input_columns),
            "output_columns": list(output_columns),
        }
    )
