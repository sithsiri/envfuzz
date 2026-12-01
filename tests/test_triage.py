import math

import pytest

from envfuzz.triage import suspect_reasons


def test_completed_or_none_returns_empty():
    assert suspect_reasons(None, {"path_length_m": 0.0}) == []
    completed = {"status": "completed", "real_time_factor": 0.01, "sim_duration": 0.5}
    assert suspect_reasons(completed, {"path_length_m": 0.0}) == []


@pytest.mark.parametrize(
    ("result", "metrics", "expected"),
    [
        (
            {"status": "timeout", "real_time_factor": 0.05, "sim_duration": 10.0},
            {"path_length_m": 1.5},
            ["slow_simulation"],
        ),
        (
            {"status": "mission_failed", "real_time_factor": 0.4, "sim_duration": 1.2},
            {"path_length_m": 1.5},
            ["early_exit"],
        ),
        (
            {"status": "timeout", "real_time_factor": 0.4, "sim_duration": 10.0},
            {"path_length_m": 0.1},
            ["no_movement"],
        ),
        (
            {"status": "timeout", "real_time_factor": 0.1, "sim_duration": 2.0},
            {"path_length_m": 0.25},
            [],
        ),
    ],
)
def test_each_reason_alone_and_thresholds(result, metrics, expected):
    assert suspect_reasons(result, metrics) == expected


def test_all_reasons_in_fixed_order():
    result = {"status": "timeout", "real_time_factor": 0.01, "sim_duration": 0.5}
    assert suspect_reasons(result, {"path_length_m": 0.0}) == [
        "slow_simulation",
        "early_exit",
        "no_movement",
    ]


def test_missing_or_non_numeric_fields_do_not_trigger():
    assert suspect_reasons({"status": "timeout"}, {}) == []
    result = {
        "status": "timeout",
        "real_time_factor": False,
        "sim_duration": math.nan,
    }
    assert suspect_reasons(result, {"path_length_m": "0.0"}) == []
    assert suspect_reasons(
        {"status": "timeout", "real_time_factor": -math.inf, "sim_duration": math.inf},
        {"path_length_m": None},
    ) == []
