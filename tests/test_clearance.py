"""Unit tests for the near-collision clearance oracle detector."""

from __future__ import annotations

import json
import math
from pathlib import Path

import pytest

from envfuzz.clearance import near_collision
from envfuzz.oracle_config import OracleConfig
from envfuzz.results import EpisodeResult
from envfuzz.scenario import Pose, Scenario, ScenarioObject, Size


def _write_telemetry(bundle: Path, poses: list[tuple[float, float, float]]) -> Path:
    bundle.mkdir(parents=True, exist_ok=True)
    rows = [
        {"ground_truth": {"sim_time": sim_time, "x": x, "y": y, "yaw": 0.0}, "estimated": None}
        for sim_time, x, y in poses
    ]
    (bundle / "telemetry.jsonl").write_text(
        "".join(json.dumps(row) + "\n" for row in rows),
        encoding="utf-8",
    )
    return bundle


def _call(
    scenario: Scenario,
    bundle: Path,
    baseline: dict | None = None,
) -> list[dict]:
    return near_collision(
        scenario=scenario,
        bundle=bundle,
        result=EpisodeResult(status="completed", classification="behavior"),
        baseline={} if baseline is None else baseline,
        config=OracleConfig(),
    )


def test_near_collision_returns_empty_for_no_objects_or_empty_trace(tmp_path: Path) -> None:
    bundle = _write_telemetry(tmp_path / "empty_obj", [(0.0, 0.0, 0.0)])
    assert _call(Scenario(), bundle) == []

    box = ScenarioObject(
        id="box-1",
        shape="box",
        pose=Pose(x=1.0, y=0.0),
        size=Size(x=0.5, y=0.5),
    )
    empty_bundle = _write_telemetry(tmp_path / "empty_trace", [])
    assert _call(Scenario(objects=[box]), empty_bundle) == []


def test_near_collision_far_from_box_returns_empty(tmp_path: Path) -> None:
    box = ScenarioObject(
        id="crate",
        shape="box",
        pose=Pose(x=2.0, y=0.0),
        size=Size(x=1.0, y=1.0),
    )
    bundle = _write_telemetry(tmp_path / "far", [(0.0, 0.0, 0.0), (1.0, 1.0, 0.0)])
    assert _call(Scenario(objects=[box]), bundle) == []


def test_near_collision_rotated_box_span_and_min_clearance(tmp_path: Path) -> None:
    yaw = math.pi / 4
    box = ScenarioObject(
        id="angled-wall",
        shape="box",
        pose=Pose(x=0.0, y=0.0, yaw=yaw),
        size=Size(x=2.0, y=1.0),
    )
    # Normal along local +y of the rotated box: (-sin(yaw), cos(yaw)).
    nx, ny = -math.sin(yaw), math.cos(yaw)
    poses = [
        (0.0, (0.5 + 0.30) * nx, (0.5 + 0.30) * ny),  # clearance 0.08 (outside)
        (0.5, (0.5 + 0.25) * nx, (0.5 + 0.25) * ny),  # clearance 0.03
        (1.0, (0.5 + 0.23) * nx, (0.5 + 0.23) * ny),  # clearance 0.01 (min)
        (1.5, (0.5 + 0.26) * nx, (0.5 + 0.26) * ny),  # clearance 0.04
        (2.0, (0.5 + 0.30) * nx, (0.5 + 0.30) * ny),  # clearance 0.08 (outside)
    ]
    bundle = _write_telemetry(tmp_path / "rotated", poses)

    events = _call(Scenario(objects=[box]), bundle)

    assert len(events) == 1
    assert events[0] == {
        "tier": "T4",
        "kind": "near_collision",
        "sim_start": 0.5,
        "sim_end": 1.5,
        "measured_value": pytest.approx(0.01),
        "details": {"object": "angled-wall"},
    }


def test_near_collision_cylinder_case(tmp_path: Path) -> None:
    pillar = ScenarioObject(
        id="pillar",
        shape="cylinder",
        pose=Pose(x=1.0, y=0.0),
        radius=0.3,
    )
    # Robot radius 0.22 + pillar radius 0.30 = 0.52 center distance at 0 clearance.
    poses = [
        (0.0, 0.30, 0.0),  # distance 0.70 -> obj dist 0.40 -> clearance 0.18
        (1.0, 0.45, 0.0),  # distance 0.55 -> obj dist 0.25 -> clearance 0.03
        (2.0, 0.465, 0.0),  # distance 0.535 -> obj dist 0.235 -> clearance 0.015
    ]
    bundle = _write_telemetry(tmp_path / "cyl", poses)

    events = _call(Scenario(objects=[pillar]), bundle)

    assert events == [
        {
            "tier": "T4",
            "kind": "near_collision",
            "sim_start": 1.0,
            "sim_end": 2.0,
            "measured_value": pytest.approx(0.015),
            "details": {"object": "pillar"},
        }
    ]


def test_near_collision_uses_custom_baseline_threshold(tmp_path: Path) -> None:
    box = ScenarioObject(
        id="crate",
        shape="box",
        pose=Pose(x=1.0, y=0.0),
        size=Size(x=0.4, y=0.4),
    )
    # Box left edge is at x=0.80. Robot at x=0.48 has clearance 0.32 - 0.22 = 0.10.
    bundle = _write_telemetry(tmp_path / "threshold", [(0.2, 0.48, 0.0)])
    scenario = Scenario(objects=[box])

    assert _call(scenario, bundle) == []
    events = _call(scenario, bundle, baseline={"thresholds": {"near_collision_m": 0.12}})
    assert len(events) == 1
    assert events[0]["sim_start"] == 0.2
    assert events[0]["sim_end"] == 0.2
    assert events[0]["measured_value"] == pytest.approx(0.1)


def test_near_collision_two_separate_spans(tmp_path: Path) -> None:
    left = ScenarioObject(
        id="left-post",
        shape="cylinder",
        pose=Pose(x=0.0, y=1.0),
        radius=0.25,
    )
    right = ScenarioObject(
        id="right-post",
        shape="cylinder",
        pose=Pose(x=3.0, y=1.0),
        radius=0.25,
    )
    # Touch threshold: radius 0.25 + robot 0.22 = 0.47 center distance.
    poses = [
        (0.0, 0.0, 0.50),  # distance to left = 0.50 -> clearance 0.03
        (0.5, 0.0, 0.49),  # distance to left = 0.51 -> clearance 0.04
        (1.0, 1.5, 0.00),  # far from both
        (1.5, 3.0, 0.49),  # distance to right = 0.51 -> clearance 0.04
        (2.0, 3.0, 0.52),  # distance to right = 0.48 -> clearance 0.01
    ]
    bundle = _write_telemetry(tmp_path / "two_spans", poses)

    events = _call(Scenario(objects=[left, right]), bundle)

    assert events == [
        {
            "tier": "T4",
            "kind": "near_collision",
            "sim_start": 0.0,
            "sim_end": 0.5,
            "measured_value": pytest.approx(0.03),
            "details": {"object": "left-post"},
        },
        {
            "tier": "T4",
            "kind": "near_collision",
            "sim_start": 1.5,
            "sim_end": 2.0,
            "measured_value": pytest.approx(0.01),
            "details": {"object": "right-post"},
        },
    ]
