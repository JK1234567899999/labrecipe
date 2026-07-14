"""Explicit selected-variable distributions, scatter tables, and correlations."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Literal, NoReturn

import numpy as np
import pandas as pd
import scipy
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from scipy.stats import pearsonr, spearmanr

from ..diagnostics import Diagnostic, DiagnosticSeverity, JsonValue
from ..registry import AnalysisDescriptor
from ..transforms.grouping import GroupPartition, partition_snapshot
from ..transforms.models import FrameSnapshot, PointMask
from .common import AnalysisInvocation, ordered_union
from .models import AnalysisResult, AnalysisTable, MetricRecord
from .runner import AnalysisError


class DistributionParams(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    variables: tuple[str, ...]
    missing_policy: Literal["error", "exclude"]
    bins: int | None = Field(default=None, gt=0)
    bin_edges: tuple[float, ...] | None = None

    @model_validator(mode="after")
    def validate_bins(self) -> DistributionParams:
        if not self.variables or len(set(self.variables)) != len(self.variables):
            raise ValueError("variables must be a non-empty unique ordered list")
        if (self.bins is None) == (self.bin_edges is None):
            raise ValueError("declare exactly one of bins or bin_edges")
        if self.bin_edges is not None:
            edges = np.asarray(self.bin_edges, dtype=float)
            if len(edges) < 2 or not np.isfinite(edges).all() or not np.all(np.diff(edges) > 0):
                raise ValueError("bin_edges must be finite, increasing, and contain two values")
        return self


class ScatterParams(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    x: str = Field(min_length=1)
    y: str = Field(min_length=1)
    missing_policy: Literal["error", "exclude"]

    @model_validator(mode="after")
    def distinct_variables(self) -> ScatterParams:
        if self.x == self.y:
            raise ValueError("scatter x and y must be distinct")
        return self


class CorrelationPair(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    x: str = Field(min_length=1)
    y: str = Field(min_length=1)

    @model_validator(mode="after")
    def distinct_variables(self) -> CorrelationPair:
        if self.x == self.y:
            raise ValueError("correlation pair variables must be distinct")
        return self


class CorrelationParams(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    pairs: tuple[CorrelationPair, ...]
    method: Literal["pearson", "spearman"]
    alternative: Literal["two-sided", "less", "greater"]
    missing_policy: Literal["error", "exclude"]
    comparison_family: str = Field(min_length=1)
    planned_comparisons: int = Field(gt=0)
    correction: Literal["none"]

    @field_validator("pairs")
    @classmethod
    def unique_pairs(cls, value: tuple[CorrelationPair, ...]) -> tuple[CorrelationPair, ...]:
        keys = tuple((item.x, item.y) for item in value)
        if not value or len(keys) != len(set(keys)):
            raise ValueError("pairs must be a non-empty unique ordered list")
        return value

    @model_validator(mode="after")
    def validate_family(self) -> CorrelationParams:
        if self.planned_comparisons < len(self.pairs):
            raise ValueError("planned_comparisons cannot be smaller than requested pairs")
        return self


def distribution_columns(parameters: BaseModel) -> tuple[str, ...]:
    if not isinstance(parameters, DistributionParams):
        raise TypeError("distribution columns require validated parameters")
    return parameters.variables


def scatter_columns(parameters: BaseModel) -> tuple[str, ...]:
    if not isinstance(parameters, ScatterParams):
        raise TypeError("scatter columns require validated parameters")
    return (parameters.x, parameters.y)


def correlation_columns(parameters: BaseModel) -> tuple[str, ...]:
    if not isinstance(parameters, CorrelationParams):
        raise TypeError("correlation columns require validated parameters")
    return ordered_union(*(tuple((pair.x, pair.y)) for pair in parameters.pairs))


def _fail(
    code: str,
    message: str,
    invocation: AnalysisInvocation,
    partition: GroupPartition,
    *,
    details: Mapping[str, JsonValue] = {},
) -> NoReturn:
    raise AnalysisError(
        diagnostics=(
            Diagnostic(
                code=code,
                severity=DiagnosticSeverity.ERROR,
                stage="analysis.eda",
                message=message,
                location=invocation.location,
                count=1,
                details={
                    "analysis_id": invocation.spec.id,
                    "group": dict(partition.context.group_labels),
                    "replicate": dict(partition.context.replicate_labels),
                    **dict(details),
                },
                hint="Select numeric variables and an explicit missing-data policy.",
            ),
        ),
        analysis_id=invocation.spec.id,
    )


def _numeric(
    frame: pd.DataFrame,
    column: str,
    invocation: AnalysisInvocation,
    partition: GroupPartition,
) -> np.ndarray:
    if not pd.api.types.is_numeric_dtype(frame[column]):
        _fail(
            "EDA_COLUMN_NOT_NUMERIC",
            f"EDA column {column!r} must be numeric.",
            invocation,
            partition,
            details={"column": column, "dtype": str(frame[column].dtype)},
        )
    return frame[column].to_numpy(dtype=float, na_value=np.nan)


def _mask_ids(
    masks: Sequence[PointMask], partition: GroupPartition, columns: set[str]
) -> tuple[int, ...]:
    result: list[int] = []
    for mask in masks:
        if mask.kind not in {"missing", "nonfinite", "excluded"}:
            continue
        if mask.group_key and mask.group_key != partition.context.key:
            continue
        if mask.column is not None and mask.column not in columns:
            continue
        result.extend(
            row_id for row_id in mask.source_row_ids if row_id in partition.context.source_row_ids
        )
    return tuple(dict.fromkeys(result))


def _selection(
    snapshot: FrameSnapshot,
    partition: GroupPartition,
    columns: tuple[str, ...],
    policy: str,
    invocation: AnalysisInvocation,
) -> tuple[dict[str, np.ndarray], np.ndarray, tuple[int, ...], tuple[int, ...]]:
    frame = partition.to_frame()
    arrays = {column: _numeric(frame, column, invocation, partition) for column in columns}
    invalid = np.zeros(len(frame), dtype=bool)
    for values in arrays.values():
        invalid |= ~np.isfinite(values)
    masked = _mask_ids(snapshot.masks, partition, set(columns))
    positions = {row_id: index for index, row_id in enumerate(partition.context.source_row_ids)}
    for row_id in masked:
        if row_id in positions:
            invalid[positions[row_id]] = True
    excluded = tuple(
        dict.fromkeys(
            (*masked, *(partition.context.source_row_ids[i] for i in np.flatnonzero(invalid)))
        )
    )
    if excluded and policy == "error":
        _fail(
            "EDA_SELECTED_VALUES_INVALID",
            "Selected EDA values contain missing, non-finite, or masked points.",
            invocation,
            partition,
            details={"columns": list(columns), "source_row_ids": list(excluded)},
        )
    valid = np.flatnonzero(~invalid)
    if not len(valid):
        _fail(
            "EDA_NO_VALID_VALUES",
            "No valid selected EDA values remain.",
            invocation,
            partition,
            details={"columns": list(columns), "source_row_ids": list(excluded)},
        )
    retained = tuple(partition.context.source_row_ids[i] for i in valid)
    return arrays, valid, retained, excluded


def _record(
    snapshot: FrameSnapshot,
    invocation: AnalysisInvocation,
    partition: GroupPartition,
    *,
    method: str,
    columns: tuple[str, ...],
    units: Mapping[str, JsonValue],
    policy: str,
    retained: tuple[int, ...],
    excluded: tuple[int, ...],
    metric: str,
    value: JsonValue,
    assumptions: tuple[str, ...],
    details: Mapping[str, JsonValue],
) -> MetricRecord:
    return MetricRecord(
        analysis_id=invocation.spec.id,
        method=method,
        source_stage=snapshot.stage,
        source_lineage_id=snapshot.lineage_id,
        columns=columns,
        units=units,
        missing_policy=policy,
        exclusion_policy="selected_pairwise_missing_nonfinite_masked",
        effective_n=len(retained),
        experimental_unit="row",
        aggregation="rows",
        assumptions=assumptions,
        diagnostic_codes=("EDA_ROWS_EXCLUDED",) if excluded else (),
        group_key=partition.context.group_labels,
        replicate_key=partition.context.replicate_labels,
        source_row_ids=retained,
        excluded_source_row_ids=excluded,
        metric=metric,
        value=value,
        details=details,
    )


def _result(
    snapshot: FrameSnapshot,
    invocation: AnalysisInvocation,
    partition: GroupPartition,
    *,
    method: str,
    columns: tuple[str, ...],
    units: Mapping[str, JsonValue],
    policy: str,
    retained: tuple[int, ...],
    excluded: tuple[int, ...],
    assumptions: tuple[str, ...],
    records: tuple[MetricRecord, ...],
    tables: tuple[AnalysisTable, ...],
) -> AnalysisResult:
    return AnalysisResult(
        analysis_id=invocation.spec.id,
        method=method,
        source_stage=snapshot.stage,
        source_lineage_id=snapshot.lineage_id,
        columns=columns,
        units=units,
        group_key=partition.context.group_labels,
        replicate_key=partition.context.replicate_labels,
        missing_policy=policy,
        exclusion_policy="selected_pairwise_missing_nonfinite_masked",
        effective_n=len(retained),
        experimental_unit="row",
        aggregation="rows",
        assumptions=assumptions,
        diagnostic_codes=("EDA_ROWS_EXCLUDED",) if excluded else (),
        source_row_ids=retained,
        excluded_source_row_ids=excluded,
        records=records,
        tables=tables,
    )


def distribution_analysis(
    snapshot: FrameSnapshot, invocation: AnalysisInvocation, parameters: BaseModel
) -> tuple[AnalysisResult, ...]:
    assert isinstance(parameters, DistributionParams)
    metadata = {item.name: item for item in snapshot.column_metadata}
    results: list[AnalysisResult] = []
    for partition in partition_snapshot(snapshot):
        for variable in parameters.variables:
            arrays, valid, retained, excluded = _selection(
                snapshot,
                partition,
                (variable,),
                parameters.missing_policy,
                invocation,
            )
            values = arrays[variable][valid]
            counts, edges = np.histogram(
                values,
                bins=parameters.bins if parameters.bin_edges is None else parameters.bin_edges,
            )
            unit = metadata[variable].unit
            assumptions = ("histogram uses only the explicitly selected variable",)
            details: dict[str, JsonValue] = {
                "resolved_edges": edges.tolist(),
                "counts": counts.tolist(),
                "excluded_count": len(excluded),
            }
            record = _record(
                snapshot,
                invocation,
                partition,
                method="distribution",
                columns=(variable,),
                units={"variable": unit, "count": "dimensionless"},
                policy=parameters.missing_policy,
                retained=retained,
                excluded=excluded,
                metric="histogram",
                value=counts.tolist(),
                assumptions=assumptions,
                details=details,
            )
            table = AnalysisTable(
                "distribution_bins",
                ("left_edge", "right_edge", "count"),
                tuple(
                    {
                        "left_edge": float(edges[index]),
                        "right_edge": float(edges[index + 1]),
                        "count": int(count),
                    }
                    for index, count in enumerate(counts)
                ),
            )
            results.append(
                _result(
                    snapshot,
                    invocation,
                    partition,
                    method="distribution",
                    columns=(variable,),
                    units={variable: unit},
                    policy=parameters.missing_policy,
                    retained=retained,
                    excluded=excluded,
                    assumptions=assumptions,
                    records=(record,),
                    tables=(table,),
                )
            )
    return tuple(results)


def scatter_analysis(
    snapshot: FrameSnapshot, invocation: AnalysisInvocation, parameters: BaseModel
) -> tuple[AnalysisResult, ...]:
    assert isinstance(parameters, ScatterParams)
    metadata = {item.name: item for item in snapshot.column_metadata}
    results: list[AnalysisResult] = []
    for partition in partition_snapshot(snapshot):
        columns = (parameters.x, parameters.y)
        arrays, valid, retained, excluded = _selection(
            snapshot, partition, columns, parameters.missing_policy, invocation
        )
        units = {
            parameters.x: metadata[parameters.x].unit,
            parameters.y: metadata[parameters.y].unit,
        }
        assumptions = ("x and y are paired by stable source-row identity",)
        record = _record(
            snapshot,
            invocation,
            partition,
            method="scatter",
            columns=columns,
            units=units,
            policy=parameters.missing_policy,
            retained=retained,
            excluded=excluded,
            metric="paired_count",
            value=len(retained),
            assumptions=assumptions,
            details={"excluded_pair_count": len(excluded)},
        )
        table = AnalysisTable(
            "scatter_pairs",
            ("source_row_id", "x", "y"),
            tuple(
                {
                    "source_row_id": row_id,
                    "x": float(arrays[parameters.x][position]),
                    "y": float(arrays[parameters.y][position]),
                }
                for position, row_id in zip(valid, retained, strict=True)
            ),
        )
        results.append(
            _result(
                snapshot,
                invocation,
                partition,
                method="scatter",
                columns=columns,
                units=units,
                policy=parameters.missing_policy,
                retained=retained,
                excluded=excluded,
                assumptions=assumptions,
                records=(record,),
                tables=(table,),
            )
        )
    return tuple(results)


def correlation_analysis(
    snapshot: FrameSnapshot, invocation: AnalysisInvocation, parameters: BaseModel
) -> tuple[AnalysisResult, ...]:
    assert isinstance(parameters, CorrelationParams)
    metadata = {item.name: item for item in snapshot.column_metadata}
    results: list[AnalysisResult] = []
    for partition in partition_snapshot(snapshot):
        for pair in parameters.pairs:
            columns = (pair.x, pair.y)
            arrays, valid, retained, excluded = _selection(
                snapshot, partition, columns, parameters.missing_policy, invocation
            )
            if len(valid) < 3:
                _fail(
                    "EDA_CORRELATION_TOO_SHORT",
                    "Correlation requires at least three valid pairs.",
                    invocation,
                    partition,
                    details={"effective_n": len(valid), "columns": list(columns)},
                )
            x_values = arrays[pair.x][valid]
            y_values = arrays[pair.y][valid]
            if np.ptp(x_values) == 0.0 or np.ptp(y_values) == 0.0:
                _fail(
                    "EDA_CORRELATION_CONSTANT",
                    "Correlation is undefined for a constant selected variable.",
                    invocation,
                    partition,
                    details={"columns": list(columns)},
                )
            statistic = (
                pearsonr(x_values, y_values, alternative=parameters.alternative)
                if parameters.method == "pearson"
                else spearmanr(x_values, y_values, alternative=parameters.alternative)
            )
            coefficient = float(statistic.statistic)
            p_value = float(statistic.pvalue)
            units = {pair.x: metadata[pair.x].unit, pair.y: metadata[pair.y].unit}
            assumptions = (
                "pairs are explicitly declared and source-row aligned",
                "observations are independent within the requested experimental context",
                (
                    "Pearson correlation assumes a linear relationship"
                    if parameters.method == "pearson"
                    else "Spearman correlation assumes a monotonic relationship"
                ),
            )
            details = {
                "coefficient": coefficient,
                "p_value": p_value,
                "alternative": parameters.alternative,
                "comparison_family": parameters.comparison_family,
                "planned_comparisons": parameters.planned_comparisons,
                "correction": parameters.correction,
                "excluded_pair_count": len(excluded),
                "provider": "scipy",
                "provider_version": scipy.__version__,
            }
            record = _record(
                snapshot,
                invocation,
                partition,
                method=f"correlation.{parameters.method}",
                columns=columns,
                units={**units, "coefficient": "dimensionless", "p_value": "dimensionless"},
                policy=parameters.missing_policy,
                retained=retained,
                excluded=excluded,
                metric="correlation",
                value={"coefficient": coefficient, "p_value": p_value},
                assumptions=assumptions,
                details=details,
            )
            results.append(
                _result(
                    snapshot,
                    invocation,
                    partition,
                    method=f"correlation.{parameters.method}",
                    columns=columns,
                    units=units,
                    policy=parameters.missing_policy,
                    retained=retained,
                    excluded=excluded,
                    assumptions=assumptions,
                    records=(record,),
                    tables=(),
                )
            )
    return tuple(results)


DISTRIBUTION_DESCRIPTOR = AnalysisDescriptor(
    "distribution",
    DistributionParams,
    distribution_analysis,
    distribution_columns,
)
SCATTER_DESCRIPTOR = AnalysisDescriptor(
    "scatter",
    ScatterParams,
    scatter_analysis,
    scatter_columns,
)
CORRELATION_DESCRIPTOR = AnalysisDescriptor(
    "correlation",
    CorrelationParams,
    correlation_analysis,
    correlation_columns,
    provider="scipy",
    version=scipy.__version__,
    provider_import="scipy",
)
