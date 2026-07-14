"""Isolated object-oriented Matplotlib rendering into in-memory assets."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping
from importlib.resources import files
from io import BytesIO
from typing import NoReturn

import matplotlib
import numpy as np
from matplotlib import ft2font, rc_context
from matplotlib.figure import Figure
from pydantic import ValidationError

from ..analyses.models import AnalysisResult, AnalysisRunResult
from ..diagnostics import Diagnostic, DiagnosticSeverity, JsonValue
from ..errors import LabRecipeError
from ..hashing import hash_bytes
from ..recipe.canonical import RecipeDocument
from ..recipe.models import Recipe
from ..registry import FigureDescriptor, OperationCategory, OperationRegistry
from ..serialization import canonical_json_bytes
from ..transforms.grouping import partition_snapshot
from ..transforms.models import FrameSnapshot, PointMask, TransformRunResult
from .models import (
    FigureParameters,
    FigureRunResult,
    FigureSpec,
    PlotDataReference,
    PlotEvidence,
    RenderedAsset,
    RenderedFigure,
    resolve_figure_spec,
)

_MEDIA_TYPES = {"png": "image/png", "svg": "image/svg+xml", "pdf": "application/pdf"}
_MASK_KINDS = ("missing", "imputed", "excluded", "edge_affected")
_MARKERS = {
    "missing": ("x", "#d62728"),
    "imputed": ("o", "#ff7f0e"),
    "excluded": ("s", "#7f7f7f"),
    "edge_affected": ("^", "#9467bd"),
}


class FigureError(LabRecipeError):
    default_message = "A figure failed before complete in-memory assets were produced."


def _fail(
    code: str,
    message: str,
    figure_id: str,
    *,
    details: Mapping[str, JsonValue] = {},
) -> NoReturn:
    raise FigureError(
        diagnostics=(
            Diagnostic(
                code=code,
                severity=DiagnosticSeverity.ERROR,
                stage="visualization",
                message=message,
                location=f"figures.{figure_id}",
                count=1,
                details={"figure_id": figure_id, **dict(details)},
                hint="Correct the figure source, table, columns, or rendering parameters.",
            ),
        )
    )


def _unit_label(column: str, unit: str | None) -> str:
    return column if unit is None else f"{column} [{unit}]"


def _mask_applies(mask: PointMask, snapshot: FrameSnapshot, column: str) -> bool:
    return mask.column is None or mask.column == column or mask.column in snapshot.to_frame()


def _mask_ids(snapshot: FrameSnapshot, kind: str, column: str) -> tuple[int, ...]:
    result: list[int] = []
    for mask in snapshot.masks:
        if mask.kind == kind and _mask_applies(mask, snapshot, column):
            result.extend(mask.source_row_ids)
    return tuple(dict.fromkeys(result))


def _segments(
    valid: np.ndarray, x: np.ndarray, gap_factor: float
) -> tuple[tuple[np.ndarray, ...], tuple[tuple[int, int], ...]]:
    if not len(valid):
        return (), ()
    gap_after: set[int] = set()
    gap_pairs: list[tuple[int, int]] = []
    if len(valid) >= 3:
        intervals = np.abs(np.diff(x[valid]))
        median = float(np.median(intervals))
        if median > 0:
            for index in np.flatnonzero(intervals > median * gap_factor):
                left = int(valid[index])
                right = int(valid[index + 1])
                gap_after.add(left)
                gap_pairs.append((left, right))
    groups: list[list[int]] = []
    for position in valid.tolist():
        if not groups or position != groups[-1][-1] + 1 or groups[-1][-1] in gap_after:
            groups.append([position])
        else:
            groups[-1].append(position)
    return tuple(np.asarray(group, dtype=int) for group in groups), tuple(gap_pairs)


def _trace_layers(
    figure: Figure,
    spec: FigureSpec,
    transforms: TransformRunResult,
    gap_factor: float,
) -> tuple[PlotEvidence, object]:
    axis = figure.subplots()
    layers: list[dict[str, JsonValue]] = []
    references: list[PlotDataReference] = []
    source_stages: list[tuple[str, str]] = []
    units: dict[str, JsonValue] = {}
    mask_sets: dict[str, set[int]] = defaultdict(set)
    plotted = 0
    effective_ids: set[int] = set()
    input_count = 0
    diagnostic_codes: list[str] = []
    gap_count = 0
    for stage_name, y_column in zip(spec.source_stages, spec.y_columns, strict=True):
        snapshot = transforms.stages[stage_name]
        source_stages.append((stage_name, snapshot.lineage_id))
        metadata = {item.name: item for item in snapshot.column_metadata}
        units[spec.x_column] = metadata[spec.x_column].unit
        units[y_column] = metadata[y_column].unit
        input_count += len(snapshot.source_row_ids)
        references.append(
            PlotDataReference(
                "stage",
                stage_name,
                snapshot.lineage_id,
                (spec.x_column, y_column),
                snapshot.source_row_ids,
            )
        )
        excluded = set(_mask_ids(snapshot, "excluded", y_column))
        missing = set(_mask_ids(snapshot, "missing", y_column))
        nonfinite = set(_mask_ids(snapshot, "nonfinite", y_column))
        for kind in _MASK_KINDS:
            mask_sets[kind].update(_mask_ids(snapshot, kind, y_column))
        for partition in partition_snapshot(snapshot):
            frame = partition.to_frame()
            x = frame[spec.x_column].to_numpy(dtype=float, na_value=np.nan)
            y = frame[y_column].to_numpy(dtype=float, na_value=np.nan)
            invalid = ~np.isfinite(x) | ~np.isfinite(y)
            for position, row_id in enumerate(partition.context.source_row_ids):
                if row_id in excluded | missing | nonfinite:
                    invalid[position] = True
            valid = np.flatnonzero(~invalid)
            segments, gaps = _segments(valid, x, gap_factor)
            for segment_index, segment in enumerate(segments):
                row_ids = tuple(partition.context.source_row_ids[int(i)] for i in segment)
                axis.plot(
                    x[segment],
                    y[segment],
                    label=(f"{stage_name}:{y_column}" if segment_index == 0 else None),
                )
                plotted += len(segment)
                effective_ids.update(row_ids)
                layers.append(
                    {
                        "kind": "line",
                        "stage": stage_name,
                        "column": y_column,
                        "group": dict(partition.context.group_labels),
                        "replicate": dict(partition.context.replicate_labels),
                        "source_row_ids": list(row_ids),
                        "x": x[segment].tolist(),
                        "y": y[segment].tolist(),
                    }
                )
            for left, right in gaps:
                gap_count += 1
                axis.axvspan(float(x[left]), float(x[right]), color="#cccccc", alpha=0.2)
                layers.append(
                    {
                        "kind": "acquisition_gap",
                        "stage": stage_name,
                        "left_source_row_id": partition.context.source_row_ids[left],
                        "right_source_row_id": partition.context.source_row_ids[right],
                        "x_left": float(x[left]),
                        "x_right": float(x[right]),
                    }
                )
        frame = snapshot.to_frame()
        positions = {row_id: i for i, row_id in enumerate(snapshot.source_row_ids)}
        raw_snapshot = transforms.stages["raw"]
        raw_frame = raw_snapshot.to_frame()
        raw_positions = {row_id: i for i, row_id in enumerate(raw_snapshot.source_row_ids)}
        finite_y = frame[y_column].to_numpy(dtype=float, na_value=np.nan)
        anchor = float(np.nanmin(finite_y)) if np.isfinite(finite_y).any() else 0.0
        for kind in _MASK_KINDS:
            row_ids = tuple(
                row_id
                for row_id in _mask_ids(snapshot, kind, y_column)
                if row_id in positions or row_id in raw_positions
            )
            if not row_ids:
                continue
            x_values: list[float] = []
            y_values: list[float] = []
            for row_id in row_ids:
                if row_id in positions:
                    row = frame.iloc[positions[row_id]]
                    x_values.append(float(row[spec.x_column]))
                    y_values.append(float(row[y_column]) if np.isfinite(row[y_column]) else anchor)
                else:
                    raw_row = raw_frame.iloc[raw_positions[row_id]]
                    x_values.append(float(raw_row[spec.x_column]))
                    raw_y = raw_row[y_column] if y_column in raw_frame else np.nan
                    y_values.append(float(raw_y) if np.isfinite(raw_y) else anchor)
            marker, color = _MARKERS[kind]
            axis.scatter(x_values, y_values, marker=marker, color=color, label=kind)
            layers.append(
                {
                    "kind": kind,
                    "stage": stage_name,
                    "source_row_ids": list(row_ids),
                    "x": x_values,
                    "y": y_values,
                }
            )
    for record in transforms.records:
        diagnostic_codes.extend(item.code for item in record.diagnostics)
    first = transforms.stages[spec.source_stages[0]]
    first_metadata = {item.name: item for item in first.column_metadata}
    x_unit = first_metadata[spec.x_column].unit
    first_y = spec.y_columns[0]
    y_unit = first_metadata[first_y].unit
    axis.set_xlabel(spec.x_label or _unit_label(spec.x_column, x_unit))
    axis.set_ylabel(spec.y_label or _unit_label(first_y, y_unit))
    if spec.title is not None:
        axis.set_title(spec.title)
    if spec.x_limits is not None:
        axis.set_xlim(*spec.x_limits)
    if spec.y_limits is not None:
        axis.set_ylim(*spec.y_limits)
    if layers:
        axis.legend()
    evidence = PlotEvidence(
        tuple(source_stages),
        tuple(dict.fromkeys((spec.x_column, *spec.y_columns))),
        units,
        input_count,
        plotted,
        len(effective_ids),
        len(mask_sets["excluded"]),
        {
            **{kind: len(mask_sets[kind]) for kind in _MASK_KINDS},
            "acquisition_gap": gap_count,
        },
        tuple(dict.fromkeys(diagnostic_codes)),
        spec.model_dump(mode="json"),
        tuple(references),
        tuple(layers),
    )
    return evidence, axis


def _analysis_results(analyses: AnalysisRunResult, spec: FigureSpec) -> tuple[AnalysisResult, ...]:
    selected = tuple(item for item in analyses.results if item.analysis_id == spec.analysis_id)
    if not selected:
        _fail(
            "FIGURE_ANALYSIS_RESULT_MISSING",
            "The selected analysis produced no result.",
            spec.id,
            details={"analysis_id": spec.analysis_id},
        )
    return selected


def _table(result: AnalysisResult, spec: FigureSpec):
    selected = next((item for item in result.tables if item.name == spec.table_id), None)
    if selected is None:
        _fail(
            "FIGURE_ANALYSIS_TABLE_MISSING",
            "The selected analysis result has no matching table.",
            spec.id,
            details={"analysis_id": spec.analysis_id, "table_id": spec.table_id},
        )
    return selected


def _analysis_layers(
    figure: Figure,
    spec: FigureSpec,
    analyses: AnalysisRunResult,
) -> tuple[PlotEvidence, object]:
    axis = figure.subplots()
    results = _analysis_results(analyses, spec)
    layers: list[dict[str, JsonValue]] = []
    references: list[PlotDataReference] = []
    input_count = plotted = effective = excluded = 0
    diagnostic_codes: list[str] = []
    units: dict[str, JsonValue] = {}
    for index, result in enumerate(results):
        table = _table(result, spec)
        units.update(dict(result.units))
        if spec.kind == "distribution":
            source_unit = result.units.get(result.columns[0])
            units.update(
                {
                    "left_edge": source_unit,
                    "right_edge": source_unit,
                    "count": "dimensionless",
                }
            )
        else:
            units.update(
                {
                    "x": result.units.get(result.columns[0]),
                    "y": result.units.get(result.columns[1]),
                }
            )
        input_count += result.effective_n + len(result.excluded_source_row_ids)
        effective += result.effective_n
        excluded += len(result.excluded_source_row_ids)
        diagnostic_codes.extend(result.diagnostic_codes)
        references.append(
            PlotDataReference(
                "analysis_table",
                result.source_stage,
                result.source_lineage_id,
                table.columns,
                result.source_row_ids,
                result.analysis_id,
                table.name,
            )
        )
        group = dict(result.group_key)
        if spec.kind == "distribution":
            left = np.asarray([row["left_edge"] for row in table.rows], dtype=float)
            right = np.asarray([row["right_edge"] for row in table.rows], dtype=float)
            counts = np.asarray([row["count"] for row in table.rows], dtype=float)
            axis.bar(
                left,
                counts,
                width=right - left,
                align="edge",
                alpha=0.6,
                label=str(group) if group else f"series-{index + 1}",
            )
            plotted += len(counts)
            layers.append(
                {
                    "kind": "histogram",
                    "analysis_id": result.analysis_id,
                    "table_id": table.name,
                    "group": group,
                    "left_edges": left.tolist(),
                    "right_edges": right.tolist(),
                    "counts": counts.tolist(),
                    "source_row_ids": list(result.source_row_ids),
                }
            )
        else:
            x = np.asarray([row[spec.x_column] for row in table.rows], dtype=float)
            y = np.asarray([row[spec.y_columns[0]] for row in table.rows], dtype=float)
            row_ids = tuple(int(row["source_row_id"]) for row in table.rows)
            axis.scatter(x, y, label=str(group) if group else f"series-{index + 1}")
            plotted += len(x)
            layers.append(
                {
                    "kind": "scatter",
                    "analysis_id": result.analysis_id,
                    "table_id": table.name,
                    "group": group,
                    "x": x.tolist(),
                    "y": y.tolist(),
                    "source_row_ids": list(row_ids),
                }
            )
    axis.set_xlabel(spec.x_label or _unit_label(spec.x_column, units.get(spec.x_column)))
    axis.set_ylabel(spec.y_label or _unit_label(spec.y_columns[0], units.get(spec.y_columns[0])))
    if spec.title is not None:
        axis.set_title(spec.title)
    if spec.x_limits is not None:
        axis.set_xlim(*spec.x_limits)
    if spec.y_limits is not None:
        axis.set_ylim(*spec.y_limits)
    axis.legend()
    source_stages = tuple(
        dict.fromkeys((result.source_stage, result.source_lineage_id) for result in results)
    )
    evidence = PlotEvidence(
        source_stages,
        (spec.x_column, *spec.y_columns),
        units,
        input_count,
        plotted,
        effective,
        excluded,
        {kind: 0 for kind in _MASK_KINDS},
        tuple(dict.fromkeys(diagnostic_codes)),
        spec.model_dump(mode="json"),
        tuple(references),
        tuple(layers),
    )
    return evidence, axis


def _assets(figure: Figure, spec: FigureSpec) -> tuple[RenderedAsset, ...]:
    assets: list[RenderedAsset] = []
    hash_salt = hash_bytes(canonical_json_bytes(spec.model_dump(mode="json")))
    metadata: dict[str, dict[str, object]] = {
        "png": {"Software": "LabRecipe"},
        "svg": {"Creator": "LabRecipe", "Date": None},
        "pdf": {
            "Creator": "LabRecipe",
            "Producer": "LabRecipe",
            "CreationDate": None,
            "ModDate": None,
        },
    }
    for format_name in spec.formats:
        buffer = BytesIO()
        with rc_context({"svg.hashsalt": hash_salt}):
            figure.savefig(
                buffer,
                format=format_name,
                dpi=spec.dpi,
                metadata=metadata[format_name],
            )
        assets.append(RenderedAsset(format_name, _MEDIA_TYPES[format_name], buffer.getvalue()))
    return tuple(assets)


def _recipe(value: Recipe | RecipeDocument) -> Recipe:
    return value.resolved if isinstance(value, RecipeDocument) else value


def render_figures(
    recipe_or_document: Recipe | RecipeDocument,
    transforms: TransformRunResult,
    analyses: AnalysisRunResult,
    registry: OperationRegistry,
) -> FigureRunResult:
    """Render every declared figure in recipe order without filesystem writes."""

    recipe = _recipe(recipe_or_document)
    rendered: list[RenderedFigure] = []
    style_path = files("labrecipe").joinpath("resources/labrecipe.mplstyle")
    for figure_recipe in recipe.figures:
        entry = registry.get(OperationCategory.FIGURE, figure_recipe.operation)
        if not isinstance(entry, FigureDescriptor):
            _fail(
                "FIGURE_DESCRIPTOR_REQUIRED",
                "Figure operation is not executable.",
                figure_recipe.id,
            )
        try:
            parameters = entry.validate_parameters(figure_recipe.parameters)
            assert isinstance(parameters, FigureParameters)
            spec = resolve_figure_spec(figure_recipe.id, entry.name, parameters)
        except ValidationError as error:
            _fail(
                "FIGURE_PARAMETERS_INVALID",
                "Figure parameters are invalid.",
                figure_recipe.id,
                details={"errors": error.errors(include_url=False, include_context=False)},
            )
        mpl_figure: Figure | None = None
        try:
            with rc_context(fname=style_path):
                mpl_figure = Figure(figsize=(spec.width_inches, spec.height_inches), dpi=spec.dpi)
                evidence, _ = (
                    _trace_layers(mpl_figure, spec, transforms, recipe.validation.gap_factor)
                    if spec.kind == "trace_overlay"
                    else _analysis_layers(mpl_figure, spec, analyses)
                )
                rendered.append(RenderedFigure(spec, evidence, _assets(mpl_figure, spec)))
        except FigureError:
            raise
        except Exception as error:
            _fail(
                "FIGURE_RENDER_FAILED",
                f"Figure rendering failed: {error}.",
                figure_recipe.id,
                details={"kind": spec.kind},
            )
        finally:
            if mpl_figure is not None:
                mpl_figure.clear()
    diagnostics = tuple(item for figure in rendered for item in ())
    renderer = (
        ("matplotlib", matplotlib.__version__),
        ("backend", str(matplotlib.get_backend())),
        ("freetype", str(ft2font.__freetype_version__)),
    )
    return FigureRunResult(tuple(rendered), diagnostics, renderer)
