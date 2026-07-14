from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
from pydantic import ValidationError

from labrecipe.data.models import ColumnMetadata
from labrecipe.errors import TransformError
from labrecipe.recipe.models import ColumnRole
from labrecipe.transforms.baseline import (
    FitRange,
    PolynomialBaselineParams,
    RollingQuantileBaselineParams,
    polynomial_baseline,
    rolling_quantile_baseline,
)
from labrecipe.transforms.grouping import GroupContext, partition_frame, reassemble_partitions
from labrecipe.transforms.normalize import (
    RangeNormalizeParams,
    ReferenceNormalizeParams,
    ScalarReference,
    normalize_range,
    normalize_reference,
)


def context(row_count: int, group: str = "A", start: int = 101) -> GroupContext:
    key = (("group", group),)
    return GroupContext(
        key,
        key,
        (),
        tuple(range(start, start + row_count)),
        {"row_count": row_count},
    )


def metadata(
    *, signal_unit: str | None = "V", signal_unitless: bool = False
) -> tuple[ColumnMetadata, ...]:
    return (
        ColumnMetadata("time", ColumnRole.AXIS, "float64", "s", False),
        ColumnMetadata(
            "signal",
            ColumnRole.SIGNAL,
            "float64",
            signal_unit,
            signal_unitless,
        ),
        ColumnMetadata("reference", ColumnRole.SIGNAL, "float64", "mV", False),
        ColumnMetadata("group", ColumnRole.GROUP, "string", None, True),
    )


def frame(signal: list[float], **columns: list[float]) -> pd.DataFrame:
    size = len(signal)
    return pd.DataFrame(
        {
            "time": np.arange(size, dtype=float),
            "signal": signal,
            "reference": columns.pop("reference", [1000.0] * size),
            "group": pd.Series(columns.pop("group", ["A"] * size), dtype="string"),
            **columns,
        }
    )


def scalar_params(
    *,
    magnitude: float = 500.0,
    unit: str | None = "mV",
    unitless: bool = False,
    zero_tolerance: float = 0.0,
    nan_policy: str = "error",
) -> ReferenceNormalizeParams:
    return ReferenceNormalizeParams(
        input_column="signal",
        output_column="normalized",
        reference="scalar",
        scalar=ScalarReference(magnitude=magnitude, unit=unit, unitless=unitless),
        reference_column=None,
        zero_tolerance=zero_tolerance,
        nan_policy=nan_policy,
    )


def test_scalar_reference_converts_units_and_records_exact_denominator() -> None:
    source = frame([1.0, 2.0])
    outcome = normalize_reference(
        source, context(2), scalar_params(), metadata()
    )

    np.testing.assert_allclose(outcome.to_frame()["normalized"], [2.0, 4.0])
    pd.testing.assert_series_equal(outcome.to_frame()["signal"], source["signal"])
    assert outcome.column_metadata is not None
    assert outcome.column_metadata[-1].unit is None
    assert outcome.column_metadata[-1].unitless is True
    evidence = outcome.evidence[0].as_record()["values"]
    assert evidence["submitted_denominator_unit"] == "mV"
    assert evidence["effective_denominator_unit"] == "V"
    assert evidence["denominator_minimum"] == pytest.approx(0.5)
    assert evidence["denominator_maximum"] == pytest.approx(0.5)
    assert evidence["denominator_count"] == 2
    assert evidence["output_unit"] == "dimensionless"


def test_column_reference_converts_each_denominator_and_is_group_local() -> None:
    first = frame([1.0, 2.0], reference=[1000.0, 500.0])
    second = frame([3.0, 4.0], reference=[500.0, 2000.0], group=["B", "B"])
    parameters = ReferenceNormalizeParams(
        input_column="signal",
        output_column="normalized",
        reference="column",
        scalar=None,
        reference_column="reference",
        zero_tolerance=0.0,
        nan_policy="error",
    )

    first_outcome = normalize_reference(first, context(2), parameters, metadata())
    second_outcome = normalize_reference(
        second, context(2, "B", 201), parameters, metadata()
    )

    np.testing.assert_allclose(first_outcome.to_frame()["normalized"], [1.0, 4.0])
    np.testing.assert_allclose(second_outcome.to_frame()["normalized"], [6.0, 2.0])
    assert first_outcome.evidence[0].values["denominator_minimum"] == pytest.approx(0.5)
    assert second_outcome.evidence[0].values["denominator_maximum"] == pytest.approx(2.0)


def test_reference_propagates_nan_exactly_but_rejects_infinity() -> None:
    source = frame([1.0, np.nan, 3.0])
    outcome = normalize_reference(
        source,
        context(3),
        scalar_params(nan_policy="propagate"),
        metadata(),
    )
    assert np.isnan(outcome.to_frame().loc[1, "normalized"])
    assert outcome.masks[0].source_row_ids == (102,)
    assert outcome.evidence[0].values["propagated_source_row_ids"] == (102,)

    with pytest.raises(TransformError) as caught:
        normalize_reference(
            frame([1.0, np.inf]),
            context(2),
            scalar_params(nan_policy="propagate"),
            metadata(),
        )
    assert caught.value.diagnostics[0].code == "NORMALIZE_NONFINITE"


@pytest.mark.parametrize(
    ("parameters", "declared", "code"),
    [
        (
            scalar_params(magnitude=1e-9, unit="V", zero_tolerance=1e-8),
            metadata(),
            "NORMALIZE_ZERO_DENOMINATOR",
        ),
        (
            scalar_params(magnitude=1.0, unit="s"),
            metadata(),
            "NORMALIZE_REFERENCE_UNIT_INCOMPATIBLE",
        ),
        (
            scalar_params(magnitude=1.0, unit=None, unitless=True),
            metadata(),
            "NORMALIZE_REFERENCE_UNIT_INCOMPATIBLE",
        ),
    ],
)
def test_invalid_scalar_denominators_fail_with_group_column_diagnostics(
    parameters: ReferenceNormalizeParams,
    declared: tuple[ColumnMetadata, ...],
    code: str,
) -> None:
    with pytest.raises(TransformError) as caught:
        normalize_reference(frame([1.0, 2.0]), context(2), parameters, declared)
    assert caught.value.diagnostics[0].code == code
    assert caught.value.diagnostics[0].location == "columns.signal"
    assert caught.value.group_key == (("group", "A"),)


def test_range_normalization_is_group_local_and_records_observed_denominator() -> None:
    parameters = RangeNormalizeParams(
        input_column="signal",
        output_column="scaled",
        output_min=-1.0,
        output_max=1.0,
        nan_policy="error",
    )
    first = normalize_range(frame([0.0, 5.0, 10.0]), context(3), parameters, metadata())
    second = normalize_range(
        frame([100.0, 200.0], group=["B", "B"]),
        context(2, "B", 201),
        parameters,
        metadata(),
    )

    np.testing.assert_allclose(first.to_frame()["scaled"], [-1.0, 0.0, 1.0])
    np.testing.assert_allclose(second.to_frame()["scaled"], [-1.0, 1.0])
    evidence = first.evidence[0].as_record()["values"]
    assert evidence["denominator"] == 10.0
    assert evidence["denominator_count"] == 3
    assert evidence["input_range"] == [0.0, 10.0]
    assert evidence["output_range"] == [-1.0, 1.0]
    assert first.column_metadata is not None
    assert first.column_metadata[-1].unitless is True


def test_range_propagates_nan_and_rejects_constant_all_missing_and_infinity() -> None:
    propagate = RangeNormalizeParams(
        input_column="signal",
        output_column="scaled",
        output_min=0.0,
        output_max=1.0,
        nan_policy="propagate",
    )
    outcome = normalize_range(
        frame([0.0, np.nan, 2.0]), context(3), propagate, metadata()
    )
    np.testing.assert_allclose(outcome.to_frame()["scaled"], [0.0, np.nan, 1.0], equal_nan=True)
    assert outcome.masks[0].source_row_ids == (102,)

    for values, code in [
        ([2.0, 2.0], "NORMALIZE_CONSTANT_RANGE"),
        ([np.nan, np.nan], "NORMALIZE_ALL_MISSING"),
        ([0.0, np.inf], "NORMALIZE_NONFINITE"),
    ]:
        with pytest.raises(TransformError) as caught:
            normalize_range(frame(values), context(len(values)), propagate, metadata())
        assert caught.value.diagnostics[0].code == code


def test_reference_parameter_union_and_range_parameters_are_strict() -> None:
    with pytest.raises(ValidationError, match="scalar reference"):
        ReferenceNormalizeParams(
            input_column="signal",
            output_column="x",
            reference="scalar",
            scalar=None,
            reference_column="reference",
            zero_tolerance=0.0,
            nan_policy="error",
        )
    with pytest.raises(ValidationError, match="exactly one"):
        ScalarReference(magnitude=1.0, unit="V", unitless=True)
    with pytest.raises(ValidationError, match="output_min"):
        RangeNormalizeParams(
            input_column="signal",
            output_column="x",
            output_min=1.0,
            output_max=1.0,
            nan_policy="error",
        )


def polynomial_params(
    *,
    degree: int = 1,
    fit_ranges: tuple[FitRange, ...] | None = None,
    nan_policy: str = "error",
) -> PolynomialBaselineParams:
    return PolynomialBaselineParams(
        axis_column="time",
        signal_column="signal",
        baseline_column="baseline",
        corrected_column="corrected",
        degree=degree,
        fit_ranges=fit_ranges,
        nan_policy=nan_policy,
    )


def test_polynomial_fit_ranges_recover_linear_baseline_and_coefficient_units() -> None:
    source = frame([1.0, 3.0, 15.0, 7.0, 9.0])
    parameters = polynomial_params(
        fit_ranges=(FitRange(minimum=0.0, maximum=1.0), FitRange(minimum=3.0, maximum=4.0))
    )
    outcome = polynomial_baseline(source, context(5), parameters, metadata())

    np.testing.assert_allclose(outcome.to_frame()["baseline"], [1, 3, 5, 7, 9], atol=1e-12)
    np.testing.assert_allclose(outcome.to_frame()["corrected"], [0, 0, 10, 0, 0], atol=1e-12)
    pd.testing.assert_series_equal(outcome.to_frame()["signal"], source["signal"])
    evidence = outcome.evidence[0].as_record()["values"]
    np.testing.assert_allclose(evidence["coefficients_descending"], [2.0, 1.0])
    assert evidence["coefficient_units_descending"] == ["volt / second", "volt"]
    assert evidence["fit_count"] == 4
    assert evidence["fit_residual"]["rmse"] == pytest.approx(0.0, abs=1e-12)
    assert evidence["provider_version"] == np.__version__
    assert outcome.column_metadata is not None
    assert [item.unit for item in outcome.column_metadata[-2:]] == ["V", "V"]


def test_quadratic_baseline_recovers_analytic_values() -> None:
    x = np.arange(6, dtype=float)
    expected = x**2 + 2 * x + 3
    outcome = polynomial_baseline(
        frame(expected.tolist()), context(6), polynomial_params(degree=2), metadata()
    )
    np.testing.assert_allclose(outcome.to_frame()["baseline"], expected, atol=1e-11)
    np.testing.assert_allclose(outcome.to_frame()["corrected"], 0.0, atol=1e-11)
    coefficients = outcome.evidence[0].values["coefficients_descending"]
    np.testing.assert_allclose(coefficients, [1.0, 2.0, 3.0], atol=1e-11)


def test_polynomial_omit_fit_records_exclusion_and_retains_nan_outputs() -> None:
    outcome = polynomial_baseline(
        frame([1.0, np.nan, 5.0, 7.0]),
        context(4),
        polynomial_params(nan_policy="omit_fit"),
        metadata(),
    )
    assert np.isnan(outcome.to_frame().loc[1, "baseline"])
    assert np.isnan(outcome.to_frame().loc[1, "corrected"])
    assert [(mask.kind, mask.source_row_ids) for mask in outcome.masks] == [
        ("excluded", (102,)),
        ("missing", (102,)),
        ("missing", (102,)),
    ]
    evidence = outcome.evidence[0].as_record()["values"]
    assert evidence["excluded_fit_source_row_ids"] == [102]
    assert evidence["excluded_fit_count"] == 1
    assert evidence["fit_count"] == 3


@pytest.mark.parametrize(
    ("source", "parameters", "code"),
    [
        (frame([1.0, np.nan, 5.0]), polynomial_params(), "BASELINE_NONFINITE"),
        (
            pd.DataFrame(
                {
                    "time": [0.0, 2.0, 1.0],
                    "signal": [1.0, 5.0, 3.0],
                    "reference": [1.0] * 3,
                    "group": pd.Series(["A"] * 3, dtype="string"),
                }
            ),
            polynomial_params(),
            "BASELINE_AXIS_NOT_INCREASING",
        ),
        (
            frame([1.0, 3.0]),
            polynomial_params(degree=2),
            "BASELINE_FIT_INSUFFICIENT",
        ),
    ],
)
def test_polynomial_invalid_data_fails_without_output(
    source: pd.DataFrame,
    parameters: PolynomialBaselineParams,
    code: str,
) -> None:
    before = source.copy(deep=True)
    with pytest.raises(TransformError) as caught:
        polynomial_baseline(source, context(len(source)), parameters, metadata())
    assert caught.value.diagnostics[0].code == code
    pd.testing.assert_frame_equal(source, before)
    assert "baseline" not in source


def rolling_params(
    *,
    quantile: float = 0.5,
    edge_policy: str = "partial",
    nan_policy: str = "error",
    min_periods: int = 1,
) -> RollingQuantileBaselineParams:
    return RollingQuantileBaselineParams(
        signal_column="signal",
        baseline_column="baseline",
        corrected_column="corrected",
        window=3,
        quantile=quantile,
        center=True,
        min_periods=min_periods,
        edge_policy=edge_policy,
        nan_policy=nan_policy,
    )


@pytest.mark.parametrize(
    "signal",
    [[0.0, 0.0, 10.0, 0.0, 0.0], [0.0, 0.0, -10.0, 0.0, 0.0]],
)
def test_rolling_quantile_handles_positive_and_negative_peaks_with_exact_edges(
    signal: list[float],
) -> None:
    outcome = rolling_quantile_baseline(
        frame(signal), context(5), rolling_params(), metadata()
    )
    np.testing.assert_allclose(outcome.to_frame()["baseline"], 0.0)
    np.testing.assert_allclose(outcome.to_frame()["corrected"], signal)
    assert [(mask.kind, mask.source_row_ids) for mask in outcome.masks] == [
        ("edge_affected", (101, 105)),
        ("edge_affected", (101, 105)),
    ]
    assert outcome.evidence[0].values["edge_source_row_ids"] == (101, 105)


def test_rolling_quantile_nan_propagation_overrides_pandas_skipna() -> None:
    outcome = rolling_quantile_baseline(
        frame([0.0, 0.0, np.nan, 0.0, 0.0]),
        context(5),
        rolling_params(nan_policy="propagate"),
        metadata(),
    )
    expected = np.array([0.0, np.nan, np.nan, np.nan, 0.0])
    np.testing.assert_allclose(outcome.to_frame()["baseline"], expected, equal_nan=True)
    assert outcome.evidence[0].values["propagated_source_row_ids"] == (102, 103, 104)
    missing_masks = [mask for mask in outcome.masks if mask.kind == "missing"]
    assert all(mask.source_row_ids == (102, 103, 104) for mask in missing_masks)


def test_rolling_quantile_edge_nan_policy_and_short_group_are_explicit() -> None:
    outcome = rolling_quantile_baseline(
        frame([5.0, 0.0]),
        context(2),
        rolling_params(edge_policy="nan", min_periods=1),
        metadata(),
    )
    assert outcome.to_frame()["baseline"].isna().all()
    assert outcome.to_frame()["corrected"].isna().all()
    assert outcome.evidence[0].values["effective_min_periods"] == 3
    assert outcome.evidence[0].values["edge_source_row_ids"] == (101, 102)


def test_grouped_rolling_quantile_equals_separate_partition_execution() -> None:
    grouped = pd.DataFrame(
        {
            "time": [0.0, 0.0, 1.0, 1.0, 2.0, 2.0],
            "signal": [0.0, 10.0, 0.0, 10.0, 6.0, 10.0],
            "reference": [1000.0] * 6,
            "group": pd.Series(["A", "B", "A", "B", "A", "B"], dtype="string"),
        }
    )
    row_ids = (101, 102, 103, 104, 105, 106)
    declared = metadata()
    partitions = partition_frame(grouped, row_ids, declared)
    parameters = rolling_params()
    outcomes = tuple(
        rolling_quantile_baseline(
            partition.to_frame(), partition.context, parameters, declared
        )
        for partition in partitions
    )
    reassembled = reassemble_partitions(
        original_frame=grouped,
        original_source_row_ids=row_ids,
        input_metadata=declared,
        partitions=partitions,
        outcomes=outcomes,
        row_semantics="preserve",
    )

    np.testing.assert_allclose(
        reassembled.to_frame()["baseline"], [0.0, 10.0, 0.0, 10.0, 3.0, 10.0]
    )
    assert reassembled.source_row_ids == row_ids
    assert [outcome.evidence[0].values["group"] for outcome in outcomes] == [
        {"group": "A"},
        {"group": "B"},
    ]
    assert [outcome.evidence[0].values["edge_source_row_ids"] for outcome in outcomes] == [
        (101, 105),
        (102, 106),
    ]


def test_rolling_quantile_rejects_nan_under_error_and_infinity_under_propagate() -> None:
    for values, parameters, code in [
        ([0.0, np.nan, 0.0], rolling_params(), "BASELINE_MISSING"),
        (
            [0.0, np.inf, 0.0],
            rolling_params(nan_policy="propagate"),
            "BASELINE_NONFINITE",
        ),
    ]:
        with pytest.raises(TransformError) as caught:
            rolling_quantile_baseline(
                frame(values), context(3), parameters, metadata()
            )
        assert caught.value.diagnostics[0].code == code


def test_baseline_parameter_models_reject_hidden_choices_and_collisions() -> None:
    with pytest.raises(ValidationError, match="ordered"):
        polynomial_params(
            fit_ranges=(
                FitRange(minimum=2.0, maximum=3.0),
                FitRange(minimum=1.0, maximum=1.5),
            )
        )
    with pytest.raises(ValidationError, match="odd"):
        RollingQuantileBaselineParams(
            signal_column="signal",
            baseline_column="baseline",
            corrected_column="corrected",
            window=4,
            quantile=0.5,
            center=True,
            min_periods=1,
            edge_policy="partial",
            nan_policy="error",
        )
    with pytest.raises(ValidationError, match="Extra inputs"):
        PolynomialBaselineParams.model_validate(
            {**polynomial_params().model_dump(mode="json"), "method": "auto"}
        )
