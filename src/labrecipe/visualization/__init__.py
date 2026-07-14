"""Public in-memory scientific visualization contracts."""

from .models import (
    FigureRunResult,
    FigureSpec,
    PlotDataReference,
    PlotEvidence,
    RenderedAsset,
    RenderedFigure,
)
from .renderer import FigureError, render_figures

__all__ = [
    "FigureError",
    "FigureRunResult",
    "FigureSpec",
    "PlotDataReference",
    "PlotEvidence",
    "RenderedAsset",
    "RenderedFigure",
    "render_figures",
]
