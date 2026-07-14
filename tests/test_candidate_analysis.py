from __future__ import annotations

import json

import numpy as np
import pandas as pd
import pytest

from labrecipe.analyses.runner import AnalysisError, run_analyses
from labrecipe.data.models import ColumnMetadata
from labrecipe.recipe.models import ColumnRole, Recipe
from labrecipe.registry import default_registry
from labrecipe.transforms.models import FrameSnapshot, PointMask, StageStore, TransformRunResult


def _run(
    frame: pd.DataFrame,
    operation: str,
    parameters: dict[str, object],
    *,
    masks: tuple[PointMask, ...] = (),
    row_ids: tuple[int, ...] | None = None,
):
    columns = [
        {"name": "time", "role": "axis", "unit": "s"},
        {"name": "signal", "role": "signal", "unit": "V"},
    ]
    metadata = [
        ColumnMetadata("time", ColumnRole.AXIS, str(frame["time"].dtype), "s", False),
        ColumnMetadata("signal", ColumnRole.SIGNAL, str(frame["signal"].dtype), "V", False),
    ]
    if "group" in frame:
        columns.append({"name": "group", "role": "group", "unitless": True})
        metadata.append(
            ColumnMetadata("group", ColumnRole.GROUP, str(frame["group"].dtype), None, True)
        )
    recipe = Recipe.model_validate(
        {
            "schema_version": 1,
            "source": {"path": "data.csv", "format": "csv"},
            "columns": columns,
            "analyses": [
                {
                    "id": "candidates",
                    "operation": operation,
                    "stage": "raw",
                    "parameters": parameters,
                }
            ],
        }
    )
    ids = tuple(range(1, len(frame) + 1)) if row_ids is None else row_ids
    snapshot = FrameSnapshot("raw", "candidate-lineage", frame, ids, tuple(metadata), masks)
    transformed = TransformRunResult(StageStore(snapshot), (), (), "raw")
    return run_analyses(recipe, transformed, default_registry())


def _outlier_params(missing_policy: str = "error") -> dict[str, object]:
    return {"signal": "signal", "threshold": 3.5, "missing_policy": missing_policy}


def _change_params(
    *, threshold: float = 2.0, min_segment_size: int = 2, missing_policy: str = "error"
) -> dict[str, object]:
    return {
        "signal": "signal",
        "axis": "time",
        "threshold": threshold,
        "min_segment_size": min_segment_size,
        "missing_policy": missing_policy,
    }


def test_one_outlier_has_exact_robust_score_and_source_identity() -> None:
    frame = pd.DataFrame({"time": np.arange(5.0), "signal": [0.0, 1.0, 2.0, 3.0, 100.0]})
    result = _run(frame, "robust_outlier", _outlier_params()).results[0]
    rows = result.tables[0].rows
    assert rows[-1]["score"] == pytest.approx(0.67448975 * 98.0)
    assert rows[-1]["source_row_id"] == 5
    assert rows[-1]["candidate"] is True
    assert result.records[0].value == 1
    assert result.records[0].details["threshold"] == 3.5
    assert result.records[0].details["median"] == 2.0
    assert result.records[0].details["mad"] == 1.0
    assert result.records[0].details["interpretation"] == "candidate_not_conclusion"


def test_step_candidate_locates_split_and_records_full_curve_and_sensitivity() -> None:
    frame = pd.DataFrame({"time": np.arange(10.0), "signal": [0.0] * 5 + [10.0] * 5})
    result = _run(frame, "robust_change_candidate", _change_params()).results[0]
    record = result.records[0]
    split = record.details["candidate_split"]
    assert split["left_source_row_id"] == 5
    assert split["right_source_row_id"] == 6
    assert split["axis_position"] == 4.5
    assert len(result.tables[0].rows) == 7
    assert record.details["min_segment_size"] == 2
    assert record.details["sensitivity_threshold_multipliers"] == {
        "0.8": True,
        "1.0": True,
        "1.2": False,
    }
    assert record.details["interpretation"] == "candidate_not_conclusion"


def test_outlier_exclusion_records_exact_ids_and_error_policy_rejects() -> None:
    frame = pd.DataFrame({"time": np.arange(6.0), "signal": [0.0, 1.0, np.nan, 2.0, 3.0, 100.0]})
    result = _run(frame, "robust_outlier", _outlier_params("exclude")).results[0]
    assert result.source_row_ids == (1, 2, 4, 5, 6)
    assert result.excluded_source_row_ids == (3,)
    assert result.effective_n == 5
    with pytest.raises(AnalysisError) as caught:
        _run(frame, "robust_outlier", _outlier_params("error"))
    assert caught.value.diagnostics[0].code == "CANDIDATE_SELECTED_VALUES_INVALID"
    assert caught.value.diagnostics[0].details["source_row_ids"] == (3,)


def test_change_exclusion_segments_internal_missing_point_without_bridging() -> None:
    frame = pd.DataFrame(
        {
            "time": np.arange(7.0),
            "signal": [0.0, 1.0, 2.0, np.nan, 10.0, 11.0, 12.0],
        }
    )
    result = _run(
        frame,
        "robust_change_candidate",
        _change_params(threshold=100.0, min_segment_size=1, missing_policy="exclude"),
    ).results[0]
    assert result.source_row_ids == (1, 2, 3, 5, 6, 7)
    assert result.excluded_source_row_ids == (4,)
    assert result.records[0].details["contiguous_segment_source_rows"] == (
        (1, 2, 3),
        (5, 6, 7),
    )
    pairs = {
        (row["left_source_row_id"], row["right_source_row_id"]) for row in result.tables[0].rows
    }
    assert (3, 5) not in pairs


@pytest.mark.parametrize(
    ("frame", "operation", "parameters", "code"),
    [
        (
            pd.DataFrame({"time": np.arange(4.0), "signal": [1.0] * 4}),
            "robust_outlier",
            _outlier_params(),
            "CANDIDATE_OUTLIER_ZERO_MAD",
        ),
        (
            pd.DataFrame({"time": np.arange(4.0), "signal": [1.0] * 4}),
            "robust_change_candidate",
            _change_params(),
            "CANDIDATE_CHANGE_ZERO_MAD",
        ),
        (
            pd.DataFrame({"time": np.arange(3.0), "signal": [0.0, 1.0, 2.0]}),
            "robust_change_candidate",
            _change_params(),
            "CANDIDATE_CHANGE_TOO_SHORT",
        ),
        (
            pd.DataFrame({"time": [0.0, 1.0, 1.0, 2.0], "signal": [0.0, 1.0, 2.0, 3.0]}),
            "robust_change_candidate",
            _change_params(min_segment_size=1),
            "CANDIDATE_AXIS_DUPLICATE",
        ),
        (
            pd.DataFrame({"time": [0.0, 2.0, 1.0, 3.0], "signal": [0.0, 1.0, 2.0, 3.0]}),
            "robust_change_candidate",
            _change_params(min_segment_size=1),
            "CANDIDATE_AXIS_NONMONOTONIC",
        ),
    ],
)
def test_invalid_and_control_inputs_have_stable_diagnostics(
    frame: pd.DataFrame,
    operation: str,
    parameters: dict[str, object],
    code: str,
) -> None:
    with pytest.raises(AnalysisError) as caught:
        _run(frame, operation, parameters)
    assert caught.value.diagnostics[0].code == code


def test_all_missing_has_no_fabricated_score() -> None:
    frame = pd.DataFrame({"time": np.arange(4.0), "signal": [np.nan] * 4})
    with pytest.raises(AnalysisError) as caught:
        _run(frame, "robust_outlier", _outlier_params("exclude"))
    assert caught.value.diagnostics[0].code == "CANDIDATE_NO_VALID_VALUES"


def test_smooth_control_returns_no_candidate_with_info_diagnostic() -> None:
    frame = pd.DataFrame({"time": np.arange(12.0), "signal": np.arange(12.0)})
    result = _run(
        frame,
        "robust_change_candidate",
        _change_params(threshold=100.0, min_segment_size=3),
    ).results[0]
    assert result.records[0].value["candidate"] is False
    assert result.records[0].details["candidate_split"] is None
    assert result.diagnostic_codes == ("CHANGE_NO_CANDIDATE",)
    assert result.diagnostics[0].code == "CHANGE_NO_CANDIDATE"


def test_candidate_serialization_is_explicitly_nonconclusive() -> None:
    frame = pd.DataFrame({"time": np.arange(5.0), "signal": [0.0, 1.0, 2.0, 3.0, 100.0]})
    record = _run(frame, "robust_outlier", _outlier_params()).as_record()
    serialized = json.dumps(record)
    assert "candidate_not_conclusion" in serialized
    assert "physical_conclusion" not in serialized


def test_interleaved_groups_score_independently() -> None:
    frame = pd.DataFrame(
        {
            "time": [0.0, 0.0, 1.0, 1.0, 2.0, 2.0, 3.0, 3.0, 4.0, 4.0],
            "signal": [0.0, 10.0, 1.0, 11.0, 2.0, 12.0, 3.0, 13.0, 100.0, 14.0],
            "group": pd.Series(["A", "B"] * 5, dtype="string"),
        }
    )
    results = _run(frame, "robust_outlier", _outlier_params()).results
    assert results[0].records[0].details["candidate_source_row_ids"] == (9,)
    assert results[1].records[0].details["candidate_source_row_ids"] == ()
