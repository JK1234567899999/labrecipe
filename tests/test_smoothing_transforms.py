"""Focused scientific contracts for group-local smoothing transforms."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
from pydantic import ValidationError
from scipy.signal import savgol_filter

from labrecipe.data.models import ColumnMetadata
from labrecipe.errors import TransformError
from labrecipe.recipe.models import ColumnRole
from labrecipe.transforms.grouping import GroupContext, partition_frame
from labrecipe.transforms.smooth import (
    RollingParams,
    SavgolParams,
    rolling_smooth,
    savgol_smooth,
)


def _metadata(*, axis_unit: str = "s") -> tuple[ColumnMetadata, ...]:
    return (
        ColumnMetadata("time", ColumnRole.AXIS, "float64", axis_unit, False),
        ColumnMetadata("signal", ColumnRole.SIGNAL, "float64", "V", False),
        ColumnMetadata("group", ColumnRole.GROUP, "object", None, True),
    )


def _context(row_count: int, *, start: int = 1, label: str = "A") -> GroupContext:
    return GroupContext(
        (("group", label),),
        (("group", label),),
        (),
        tuple(range(start, start + row_count)),
        {"row_count": row_count},
    )


def _savgol_params(**updates: object) -> SavgolParams:
    values: dict[str, object] = {
        "input_column": "signal",
        "output_column": "smooth",
        "axis_column": "time",
        "window_length": 5,
        "polyorder": 2,
        "sampling_interval": {"magnitude": 1.0, "unit": "s"},
        "sampling_rtol": 1e-9,
        "mode": "interp",
        "nan_policy": "error",
    }
    values.update(updates)
    return SavgolParams.model_validate(values)


def test_rolling_matches_pandas_and_records_exact_edges_without_mutation() -> None:
    frame = pd.DataFrame(
        {"time": np.arange(5.0), "signal": [1.0, 2.0, 3.0, 4.0, 5.0], "group": "A"}
    )
    original = frame.copy(deep=True)
    params = RollingParams(
        input_column="signal",
        output_column="smooth",
        method="mean",
        window_samples=3,
        center=True,
        min_periods=1,
        edge_policy="partial",
        nan_policy="error",
    )

    result = rolling_smooth(frame, _context(5), params, _metadata())

    expected = frame["signal"].rolling(3, center=True, min_periods=1).mean()
    np.testing.assert_allclose(result.to_frame()["smooth"], expected)
    pd.testing.assert_frame_equal(frame, original)
    assert result.masks[0].source_row_ids == (1, 5)
    evidence = result.evidence[0].as_record()["values"]
    assert evidence["window_duration_axis_units"] == 3.0
    assert evidence["edge_source_row_ids"] == [1, 5]
    assert evidence["row_count"] == 5


def test_rolling_nan_policy_propagates_without_interpolation() -> None:
    frame = pd.DataFrame(
        {"time": np.arange(5.0), "signal": [1.0, np.nan, 3.0, 4.0, 5.0], "group": "A"}
    )
    params = RollingParams(
        input_column="signal",
        output_column="smooth",
        method="median",
        window_samples=3,
        center=True,
        min_periods=1,
        edge_policy="partial",
        nan_policy="propagate",
    )
    output = rolling_smooth(frame, _context(5), params, _metadata()).to_frame()["smooth"]
    assert output.iloc[:3].isna().all()
    assert output.iloc[3:].notna().all()


def test_savgol_matches_scipy_for_ramp_and_exposes_distortion_evidence() -> None:
    axis = np.arange(9.0)
    signal = 2.0 * axis + 3.0
    frame = pd.DataFrame({"time": axis, "signal": signal, "group": "A"})
    params = _savgol_params(mode="mirror")

    result = savgol_smooth(frame, _context(9), params, _metadata())

    np.testing.assert_allclose(
        result.to_frame()["smooth"],
        savgol_filter(signal, 5, 2, delta=1.0, mode="mirror"),
    )
    assert result.masks[0].source_row_ids == (1, 2, 8, 9)
    evidence = result.evidence[0].as_record()["values"]
    assert evidence["provider"] == "scipy"
    assert evidence["effective_interval"] == {"magnitude": 1.0, "unit": "second"}
    assert evidence["window_duration"] == {"magnitude": 5.0, "unit": "second"}
    assert evidence["input"]["area"] is not None
    assert evidence["output"]["maximum"] is not None


def test_equivalent_second_and_millisecond_intervals_resolve_identically() -> None:
    frame = pd.DataFrame(
        {"time": np.arange(0.0, 9_000.0, 1_000.0), "signal": np.arange(9.0), "group": "A"}
    )
    milliseconds = _savgol_params(sampling_interval={"magnitude": 1000.0, "unit": "ms"})
    seconds = _savgol_params(sampling_interval={"magnitude": 1.0, "unit": "s"})
    first = savgol_smooth(frame, _context(9), milliseconds, _metadata(axis_unit="ms"))
    second = savgol_smooth(frame, _context(9), seconds, _metadata(axis_unit="ms"))
    assert first.evidence[0].as_record()["values"]["effective_interval"]["magnitude"] == 1000.0
    assert second.evidence[0].as_record()["values"]["effective_interval"]["magnitude"] == 1000.0
    np.testing.assert_allclose(first.to_frame()["smooth"], second.to_frame()["smooth"])


@pytest.mark.parametrize(
    ("axis", "code"),
    [
        ([0.0, 1.0, 1.0, 2.0, 3.0], "SMOOTH_AXIS_DUPLICATE"),
        ([0.0, 2.0, 1.0, 3.0, 4.0], "SMOOTH_AXIS_NOT_INCREASING"),
        ([0.0, 1.0, 2.0, 4.0, 5.0], "SMOOTH_SAMPLING_MISMATCH"),
    ],
)
def test_savgol_rejects_invalid_axes_before_scipy(axis: list[float], code: str) -> None:
    frame = pd.DataFrame({"time": axis, "signal": np.arange(5.0), "group": "A"})
    with pytest.raises(TransformError) as error:
        savgol_smooth(frame, _context(5), _savgol_params(), _metadata())
    assert error.value.diagnostics[0].code == code


def test_savgol_rejects_short_nonfinite_and_incompatible_interval() -> None:
    short = pd.DataFrame({"time": np.arange(3.0), "signal": np.arange(3.0), "group": "A"})
    with pytest.raises(TransformError, match="smaller"):
        savgol_smooth(short, _context(3), _savgol_params(), _metadata())
    nonfinite = pd.DataFrame(
        {"time": np.arange(5.0), "signal": [0.0, 1.0, np.nan, 3.0, 4.0], "group": "A"}
    )
    with pytest.raises(TransformError) as error:
        savgol_smooth(nonfinite, _context(5), _savgol_params(), _metadata())
    assert error.value.diagnostics[0].code == "SMOOTH_NONFINITE"
    regular = pd.DataFrame({"time": np.arange(5.0), "signal": np.arange(5.0), "group": "A"})
    incompatible = _savgol_params(sampling_interval={"magnitude": 1.0, "unit": "meter"})
    with pytest.raises(TransformError) as error:
        savgol_smooth(regular, _context(5), incompatible, _metadata())
    assert error.value.diagnostics[0].code == "SMOOTH_INTERVAL_UNIT_INCOMPATIBLE"


def test_savgol_parameter_guards_are_strict() -> None:
    with pytest.raises(ValidationError, match="odd"):
        _savgol_params(window_length=4)
    with pytest.raises(ValidationError, match="polyorder"):
        _savgol_params(polyorder=5)
    with pytest.raises(ValidationError, match="min_periods"):
        RollingParams(
            input_column="signal",
            output_column="smooth",
            method="mean",
            window_samples=3,
            center=False,
            min_periods=4,
            edge_policy="nan",
            nan_policy="error",
        )


def test_interleaved_groups_are_smoothed_independently() -> None:
    frame = pd.DataFrame(
        {
            "time": [0.0, 0.0, 1.0, 1.0, 2.0, 2.0, 3.0, 3.0, 4.0, 4.0],
            "signal": [0.0, 100.0, 0.0, 100.0, 10.0, 100.0, 0.0, 100.0, 0.0, 100.0],
            "group": ["A", "B"] * 5,
        }
    )
    params = _savgol_params(window_length=3, polyorder=1)
    partitions = partition_frame(frame, tuple(range(1, 11)), _metadata())
    outputs = [
        savgol_smooth(partition.to_frame(), partition.context, params, _metadata())
        for partition in partitions
    ]
    a = outputs[0].to_frame()["smooth"].to_numpy()
    b = outputs[1].to_frame()["smooth"].to_numpy()
    np.testing.assert_allclose(a, savgol_filter([0.0, 0.0, 10.0, 0.0, 0.0], 3, 1))
    np.testing.assert_allclose(b, 100.0)
