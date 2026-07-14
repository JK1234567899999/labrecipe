"""Shared immutable invocation context and analysis helpers."""

from __future__ import annotations

from dataclasses import dataclass

from ..recipe.models import AnalysisSpec
from ..transforms.models import TransformRecord


@dataclass(frozen=True, slots=True)
class AnalysisInvocation:
    """Recipe and transform evidence supplied to one analysis callable."""

    spec: AnalysisSpec
    source_stage: str
    source_lineage_id: str
    location: str
    transform_records: tuple[TransformRecord, ...]
    gap_factor: float


def ordered_union(*values: tuple[str, ...]) -> tuple[str, ...]:
    """Return unique strings in stable first-seen order."""

    return tuple(dict.fromkeys(item for group in values for item in group))
