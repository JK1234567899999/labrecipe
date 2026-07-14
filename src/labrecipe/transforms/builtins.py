"""Deterministic explicit registration for the curated Phase 2 transforms."""

from __future__ import annotations

from ..registry import OperationRegistry, TransformDescriptor
from .baseline import (
    POLYNOMIAL_BASELINE_DESCRIPTOR,
    ROLLING_QUANTILE_BASELINE_DESCRIPTOR,
)
from .convert import unit_convert_descriptor
from .missing import missing_descriptor
from .normalize import RANGE_NORMALIZE_DESCRIPTOR, REFERENCE_NORMALIZE_DESCRIPTOR
from .signal import BUTTERWORTH_DESCRIPTOR, DETREND_DESCRIPTOR
from .smooth import ROLLING_DESCRIPTOR, SAVGOL_DESCRIPTOR
from .structural import (
    crop_descriptor,
    duplicate_descriptor,
    rename_descriptor,
    sort_descriptor,
)


def builtin_transform_descriptors() -> tuple[TransformDescriptor, ...]:
    """Return a new deterministic descriptor tuple without registry side effects."""

    return (
        missing_descriptor(),
        crop_descriptor(),
        sort_descriptor(),
        duplicate_descriptor(),
        rename_descriptor(),
        unit_convert_descriptor(),
        ROLLING_DESCRIPTOR,
        SAVGOL_DESCRIPTOR,
        DETREND_DESCRIPTOR,
        BUTTERWORTH_DESCRIPTOR,
        REFERENCE_NORMALIZE_DESCRIPTOR,
        RANGE_NORMALIZE_DESCRIPTOR,
        POLYNOMIAL_BASELINE_DESCRIPTOR,
        ROLLING_QUANTILE_BASELINE_DESCRIPTOR,
    )


def register_builtin_transforms(registry: OperationRegistry) -> OperationRegistry:
    """Register every built-in explicitly in stable protocol order."""

    for descriptor in builtin_transform_descriptors():
        registry.register(descriptor)
    return registry
