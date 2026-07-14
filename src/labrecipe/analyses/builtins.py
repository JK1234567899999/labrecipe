"""Deterministic registration hook for curated built-in analyses."""

from __future__ import annotations

from ..registry import AnalysisDescriptor, OperationRegistry
from .candidates import ROBUST_CHANGE_CANDIDATE_DESCRIPTOR, ROBUST_OUTLIER_DESCRIPTOR
from .eda import CORRELATION_DESCRIPTOR, DISTRIBUTION_DESCRIPTOR, SCATTER_DESCRIPTOR
from .summary import SUMMARY_DESCRIPTOR

BUILTIN_ANALYSES: tuple[AnalysisDescriptor, ...] = (
    SUMMARY_DESCRIPTOR,
    DISTRIBUTION_DESCRIPTOR,
    SCATTER_DESCRIPTOR,
    CORRELATION_DESCRIPTOR,
    ROBUST_OUTLIER_DESCRIPTOR,
    ROBUST_CHANGE_CANDIDATE_DESCRIPTOR,
)


def register_builtin_analyses(registry: OperationRegistry) -> OperationRegistry:
    """Register package-owned analyses and preserve registry collision checks."""

    for descriptor in BUILTIN_ANALYSES:
        registry.register(descriptor)
    return registry
