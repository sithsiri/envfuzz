"""Near-collision oracle detector for static scenario objects.

Only static ``scenario.objects`` are checked; timed object moves and actors are
ignored.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .maps import distance_to_obstacle
from .oracle_config import OracleConfig
from .results import EpisodeResult
from .scenario import Scenario
from .scoring import read_trace

ROBOT_RADIUS_M = 0.22
DEFAULT_NEAR_COLLISION_M = 0.05


def _event(
    sim_start: float,
    sim_end: float,
    min_clearance: float,
    object_id: str,
) -> dict[str, Any]:
    return {
        "tier": "T4",
        "kind": "near_collision",
        "sim_start": sim_start,
        "sim_end": sim_end,
        "measured_value": round(min_clearance, 4),
        "details": {"object": object_id},
    }


def near_collision(
    *,
    scenario: Scenario,
    bundle: Path,
    result: EpisodeResult,
    baseline: dict[str, Any],
    config: OracleConfig,
) -> list[dict[str, Any]]:
    """Flag maximal spans of ground-truth poses with robot clearance below threshold."""
    if not scenario.objects:
        return []
    truth, _ = read_trace(bundle / "telemetry.jsonl")
    if not truth:
        return []

    threshold = (baseline.get("thresholds") or {}).get(
        "near_collision_m", DEFAULT_NEAR_COLLISION_M
    )
    events: list[dict[str, Any]] = []
    span: tuple[float, float, float, str] | None = None

    for sample in truth:
        closest_id, min_distance = min(
            ((obj.id, distance_to_obstacle(sample.x, sample.y, obj)) for obj in scenario.objects),
            key=lambda item: item[1],
        )
        clearance = min_distance - ROBOT_RADIUS_M
        if clearance < threshold:
            if span is None:
                span = (sample.sim_time, sample.sim_time, clearance, closest_id)
            else:
                sim_start, _, best_clearance, best_id = span
                if clearance < best_clearance:
                    best_clearance, best_id = clearance, closest_id
                span = (sim_start, sample.sim_time, best_clearance, best_id)
        elif span is not None:
            events.append(_event(*span))
            span = None

    if span is not None:
        events.append(_event(*span))
    return events
