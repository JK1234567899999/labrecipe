"""Focused analytic and adversarial tests for guarded signal transforms."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
from pydantic import ValidationError
from scipy.signal import butter, detrend, sosfilt, sosfiltfilt

from labrecipe.data.models import ColumnMetadata
from labrecipe.errors import TransformError
from labrecipe.recipe.models import ColumnRole
from labrecipe.transforms.grouping import GroupContext, partition_frame
from labrecipe.transforms.signal import (
    ButterworthParams,
    DetrendParams,
    butterworth_filter,
    detrend_signal,
)


def _metadata(axis_unit: str = "s") -> tuple[ColumnMetadata, ...]:
    return (
        ColumnMetadata("time", ColumnRole.AXIS, "float64", axis_unit, False),
        ColumnMetadata("signal", ColumnRole.SIGNAL, "float64", "V", False),
        ColumnMetadata("group", ColumnRole.GROUP, "object", None, True),
    )


def _context(count: int, *, start: int = 1, label: str = "A") -> GroupContext:
    return GroupContext(
        (("group", label),),
        (("group", label),),
        (),
        tuple(range(start, start + count)),
        {"row_count": count},
    )


def _filter_params(**updates: object) -> ButterworthParams:
    values: dict[str, object] = {
        "input_column": "signal",
        "output_column": "filtered",
        "axis_column": "time",
        "kind": "lowpass",
        "order": 4,
        "cutoff": {"magnitude": 5.0, "unit": "Hz"},
        "sampling_frequency": {"magnitude": 100.0, "unit": "Hz"},
        "sampling_rtol": 1e-9,
        "phase": "zero",
        "padding": "odd",
        "pad_length": 15,
        "nan_policy": "error",
    }
    values.update(updates)
    return ButterworthParams.model_validate(values)


def test_constant_and_linear_detrend_match_scipy_and_preserve_input() -> None:
    axis = np.arange(12.0)
    for kind, signal in (("constant", np.full(12, 7.0)), ("linear", 3.0 * axis + 2.0)):
        frame = pd.DataFrame({"time": axis, "signal": signal, "group": "A"})
        original = frame.copy(deep=True)
        params = DetrendParams(
            input_column="signal",
            output_column="residual",
            kind=kind,
            nan_policy="error",
        )
        result = detrend_signal(frame, _context(12), params, _metadata())
        np.testing.assert_allclose(result.to_frame()["residual"], detrend(signal, type=kind))
        np.testing.assert_allclose(result.to_frame()["residual"], 0.0, atol=1e-12)
        pd.testing.assert_frame_equal(frame, original)
        facts = result.evidence[0].as_record()["values"]
        assert facts["effective_sample_count"] == 12
        assert abs(facts["residual_mean"]) < 1e-12


def test_causal_lowpass_matches_direct_scipy_sos_call() -> None:
    axis = np.arange(200) / 100.0
    signal = np.sin(2 * np.pi * axis) + 0.3 * np.sin(2 * np.pi * 20 * axis)
    frame = pd.DataFrame({"time": axis, "signal": signal, "group": "A"})
    params = _filter_params(phase="causal", padding="none", pad_length=None)
    result = butterworth_filter(frame, _context(200), params, _metadata())
    expected_sos = butter(4, 5.0, btype="lowpass", output="sos", fs=100.0)
    np.testing.assert_allclose(result.to_frame()["filtered"], sosfilt(expected_sos, signal))
    facts = result.evidence[0].as_record()["values"]
    assert facts["phase"] == "causal"
    assert facts["effective_pad_length"] == 0
    assert facts["sos"] == expected_sos.tolist()


def test_zero_phase_highpass_matches_exact_padding_and_attenuates_low_tone() -> None:
    axis = np.arange(300) / 100.0
    low = np.sin(2 * np.pi * axis)
    high = 0.5 * np.sin(2 * np.pi * 20 * axis)
    signal = low + high
    frame = pd.DataFrame({"time": axis, "signal": signal, "group": "A"})
    params = _filter_params(
        kind="highpass",
        cutoff={"magnitude": 10.0, "unit": "Hz"},
        pad_length=21,
    )
    result = butterworth_filter(frame, _context(300), params, _metadata())
    expected_sos = butter(4, 10.0, btype="highpass", output="sos", fs=100.0)
    expected = sosfiltfilt(expected_sos, signal, padtype="odd", padlen=21)
    np.testing.assert_allclose(result.to_frame()["filtered"], expected)
    assert np.std(expected) < np.std(signal)
    assert result.masks[0].source_row_ids == (*range(1, 22), *range(280, 301))
    facts = result.evidence[0].as_record()["values"]
    assert facts["phase"] == "zero"
    assert facts["padding"] == "odd"
    assert facts["effective_pad_length"] == 21


def test_millisecond_axis_converts_hz_and_khz_to_inverse_axis_units() -> None:
    axis = np.arange(200.0)
    signal = np.sin(2 * np.pi * 0.005 * axis)
    frame = pd.DataFrame({"time": axis, "signal": signal, "group": "A"})
    params = _filter_params(
        cutoff={"magnitude": 0.05, "unit": "kHz"},
        sampling_frequency={"magnitude": 1.0, "unit": "kHz"},
        pad_length=15,
    )
    result = butterworth_filter(frame, _context(200), params, _metadata("ms"))
    facts = result.evidence[0].as_record()["values"]
    assert facts["effective_sampling_frequency"] == pytest.approx(1.0)
    assert facts["effective_cutoffs"] == pytest.approx([0.05])
    assert facts["expected_interval_axis_units"] == pytest.approx(1.0)


@pytest.mark.parametrize(
    ("axis", "code"),
    [
        ([0.0, 0.01, 0.01, 0.03], "SIGNAL_AXIS_DUPLICATE"),
        ([0.0, 0.02, 0.01, 0.03], "SIGNAL_AXIS_NOT_INCREASING"),
        ([0.0, 0.01, 0.03, 0.04], "SIGNAL_SAMPLING_MISMATCH"),
    ],
)
def test_filter_rejects_duplicate_descending_and_gapped_axes(axis: list[float], code: str) -> None:
    frame = pd.DataFrame({"time": axis, "signal": np.arange(4.0), "group": "A"})
    params = _filter_params(phase="causal", padding="none", pad_length=None)
    with pytest.raises(TransformError) as error:
        butterworth_filter(frame, _context(4), params, _metadata())
    assert error.value.diagnostics[0].code == code


def test_filter_rejects_cutoff_units_nyquist_order_and_excessive_padding() -> None:
    axis = np.arange(40) / 100.0
    frame = pd.DataFrame({"time": axis, "signal": np.ones(40), "group": "A"})
    incompatible = _filter_params(cutoff={"magnitude": 1.0, "unit": "meter"})
    with pytest.raises(TransformError) as error:
        butterworth_filter(frame, _context(40), incompatible, _metadata())
    assert error.value.diagnostics[0].code == "SIGNAL_FREQUENCY_UNIT_INCOMPATIBLE"
    nyquist = _filter_params(cutoff={"magnitude": 50.0, "unit": "Hz"})
    with pytest.raises(TransformError) as error:
        butterworth_filter(frame, _context(40), nyquist, _metadata())
    assert error.value.diagnostics[0].code == "SIGNAL_CUTOFF_NYQUIST"
    reversed_band = _filter_params(
        kind="bandpass",
        cutoff=(
            {"magnitude": 20.0, "unit": "Hz"},
            {"magnitude": 10.0, "unit": "Hz"},
        ),
    )
    with pytest.raises(TransformError) as error:
        butterworth_filter(frame, _context(40), reversed_band, _metadata())
    assert error.value.diagnostics[0].code == "SIGNAL_CUTOFF_ORDER"
    excessive = _filter_params(pad_length=40)
    with pytest.raises(TransformError) as error:
        butterworth_filter(frame, _context(40), excessive, _metadata())
    assert error.value.diagnostics[0].code == "SIGNAL_PADDING_TOO_LONG"


def test_signal_operations_reject_nonfinite_and_invalid_phase_configuration() -> None:
    frame = pd.DataFrame(
        {"time": np.arange(5.0) / 100.0, "signal": [1.0, 2.0, np.inf, 4.0, 5.0], "group": "A"}
    )
    params = DetrendParams(
        input_column="signal",
        output_column="residual",
        kind="linear",
        nan_policy="error",
    )
    with pytest.raises(TransformError) as error:
        detrend_signal(frame, _context(5), params, _metadata())
    assert error.value.diagnostics[0].code == "SIGNAL_NONFINITE"
    with pytest.raises(ValidationError, match="causal"):
        _filter_params(phase="causal", padding="odd")


def test_interleaved_groups_never_share_filter_state() -> None:
    rows = 60
    frame = pd.DataFrame(
        {
            "time": np.repeat(np.arange(rows) / 100.0, 2),
            "signal": np.tile([0.0, 100.0], rows),
            "group": ["A", "B"] * rows,
        }
    )
    params = _filter_params(phase="causal", padding="none", pad_length=None)
    partitions = partition_frame(frame, tuple(range(1, 2 * rows + 1)), _metadata())
    outputs = [
        butterworth_filter(partition.to_frame(), partition.context, params, _metadata())
        for partition in partitions
    ]
    np.testing.assert_allclose(outputs[0].to_frame()["filtered"], 0.0)
    expected = sosfilt(
        butter(4, 5.0, btype="lowpass", output="sos", fs=100.0),
        np.full(rows, 100.0),
    )
    np.testing.assert_allclose(outputs[1].to_frame()["filtered"], expected)
