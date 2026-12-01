"""Heuristics that flag behavior results which look like simulator stalls."""

from __future__ import annotations

import math

# Healthy runs achieve real_time_factor 0.33-0.48; stalled runs drop to 0.003-0.12.
SLOW_SIMULATION_RTF = 0.1
# Stalled runs exit early within 0.04-2.3 simulation seconds.
EARLY_EXIT_SIM_DURATION_S = 2.0
# Stalled runs move less than 0.4 m before aborting.
NO_MOVEMENT_PATH_LENGTH_M = 0.25


def _finite_number(value: object) -> float | None:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        number = float(value)
        if math.isfinite(number):
            return number
    return None


def suspect_reasons(result: dict | None, metrics: dict) -> list[str]:
    if result is None or result.get("status") == "completed":
        return []
    reasons: list[str] = []
    rtf = _finite_number(result.get("real_time_factor"))
    if rtf is not None and rtf < SLOW_SIMULATION_RTF:
        reasons.append("slow_simulation")
    sim_duration = _finite_number(result.get("sim_duration"))
    if sim_duration is not None and sim_duration < EARLY_EXIT_SIM_DURATION_S:
        reasons.append("early_exit")
    path_length = _finite_number(metrics.get("path_length_m"))
    if path_length is not None and path_length < NO_MOVEMENT_PATH_LENGTH_M:
        reasons.append("no_movement")
    return reasons
