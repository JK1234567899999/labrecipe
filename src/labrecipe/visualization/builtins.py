"""Deterministic registration for in-memory Matplotlib figures."""

from __future__ import annotations

import matplotlib

from ..registry import FigureDescriptor, OperationRegistry
from .models import FigureParameters


def _render_placeholder(*args: object) -> object:
    raise RuntimeError("figure descriptors are dispatched by the shared renderer")


TRACE_OVERLAY_DESCRIPTOR = FigureDescriptor(
    "trace_overlay",
    FigureParameters,
    _render_placeholder,
    version=matplotlib.__version__,
)
DISTRIBUTION_FIGURE_DESCRIPTOR = FigureDescriptor(
    "distribution",
    FigureParameters,
    _render_placeholder,
    required_analysis_operation="distribution",
    required_table="distribution_bins",
    table_columns=("left_edge", "right_edge", "count"),
    version=matplotlib.__version__,
)
SCATTER_FIGURE_DESCRIPTOR = FigureDescriptor(
    "scatter",
    FigureParameters,
    _render_placeholder,
    required_analysis_operation="scatter",
    required_table="scatter_pairs",
    table_columns=("source_row_id", "x", "y"),
    version=matplotlib.__version__,
)

BUILTIN_FIGURES = (
    TRACE_OVERLAY_DESCRIPTOR,
    DISTRIBUTION_FIGURE_DESCRIPTOR,
    SCATTER_FIGURE_DESCRIPTOR,
)


def register_builtin_figures(registry: OperationRegistry) -> OperationRegistry:
    for descriptor in BUILTIN_FIGURES:
        registry.register(descriptor)
    return registry
