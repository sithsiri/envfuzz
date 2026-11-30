import json
import math
import os
from pathlib import Path
import subprocess
import sys
from xml.etree import ElementTree as ET

import pytest
import yaml
from typer.testing import CliRunner

from envfuzz.cli import app
from envfuzz.gazebo import _prepare_review_gui_config, run_gazebo
from envfuzz.map_bounds import MapBounds
from envfuzz.report import render_report
from envfuzz.scenario import Pose, Scenario, load_scenario


def test_review_gui_camera_frames_the_scenario_bounds(tmp_path):
    scenario = Scenario(world={"min_x": -8, "max_x": 12, "min_y": 2, "max_y": 6})
    source = tmp_path / "default.config"
    source.write_text(
        '<?xml version="1.0"?>\n<plugin name="3D View">'
        "<camera_pose>-4 0 4 0 0.5 0</camera_pose></plugin>",
        encoding="utf-8",
    )
    output = tmp_path / "bundle"
    output.mkdir()
    environment = {"ENVFUZZ_GUI_CONFIG": str(source)}

    generated = _prepare_review_gui_config(scenario, output, environment)

    assert generated == output / "gui.config"
    parsed = ET.fromstring(f"<root>{generated.read_text().split('?>', 1)[1]}</root>")
    assert parsed.findtext("./plugin[@name='3D View']/camera_pose") == "2.0 4.0 23.0 0 1.35 0"
    assert environment["ENVFUZZ_GUI_CONFIG"] == str(generated)


def test_missing_ros_writes_a_failure_bundle(tmp_path, monkeypatch):
    monkeypatch.setattr("envfuzz.gazebo.shutil.which", lambda _: None)
    output = tmp_path / "run"
    result = run_gazebo(Scenario(), output, timeout=10, watchdog=20)
    assert result.status == "launch_failed"
    assert json.loads((output / "result.json").read_text())["classification"] == "infrastructure"
    assert (output / "world.sdf").is_file()


def test_cli_run_and_replay_save_results_and_reuse_config(tmp_path, monkeypatch):
    real_popen = subprocess.Popen
    calls = []

    def start_worker(command, **kwargs):
        directory = Path(command[-2])
        calls.append((directory, float(command[-1]), kwargs["env"]))
        return real_popen([sys.executable, "-c", """
import json
from pathlib import Path
import sys

directory = Path(sys.argv[1])
assert (directory / 'world.sdf').is_file()
assert (directory / 'nav2.yaml').read_text() == 'nav2: {}'
(directory / 'mission.json').write_text(json.dumps({
    'status': 'completed', 'classification': 'behavior', 'sim_duration': 2.5
}))
(directory / 'telemetry.jsonl').write_text(json.dumps({
    'ground_truth': {'sim_time': 1.0, 'x': 0.0, 'y': 0.0}, 'estimated': None
}))
print('worker log')
""", str(directory)], **kwargs)

    monkeypatch.setattr("envfuzz.gazebo.shutil.which", lambda name: "/opt/ros/ros2" if name == "ros2" else None)
    monkeypatch.setattr("envfuzz.gazebo.importlib.util.find_spec", lambda _: True)
    monkeypatch.setattr("envfuzz.gazebo.subprocess.Popen", start_worker)
    scenario = Path(__file__).resolve().parents[1] / "examples" / "scenario.yaml"
    params = tmp_path / "params.yaml"
    params.write_text("nav2: {}", encoding="utf-8")
    cli = CliRunner()
    original = tmp_path / "original"
    replay = tmp_path / "replay"
    run = cli.invoke(app, ["run", str(scenario), "--output", str(original), "--timeout", "12",
                           "--params-file", str(params)])
    assert run.exit_code == 0, run.output
    repeated = cli.invoke(app, ["replay", str(original), "--output", str(replay)])
    assert repeated.exit_code == 0, repeated.output
    assert [call[1] for call in calls] == [12, 12]
    assert calls[0][2]["GZ_PARTITION"] != calls[1][2]["GZ_PARTITION"]
    for bundle in (original, replay):
        assert json.loads((bundle / "result.json").read_text())["sim_duration"] == 2.5
        assert (bundle / "logs.txt").read_text() == "worker log\n"


@pytest.mark.integration
@pytest.mark.skipif(os.environ.get("ENVFUZZ_GAZEBO_TEST") != "1", reason="requires ROS 2 and Gazebo")
def test_headless_example_mission(tmp_path):
    scenario = load_scenario(Path(__file__).resolve().parents[1] / "examples" / "scenario.yaml")
    output = tmp_path / "run"
    result = run_gazebo(scenario, output, timeout=120, watchdog=300)
    assert result.status == "completed", (output / "logs.txt").read_text()
    assert result.sim_duration > 0
    metrics = json.loads((output / "metrics.json").read_text())
    assert metrics["goals_reached"] == 1
    assert metrics["path_length_m"] > 1.0
    assert metrics["paired_pose_samples"] > 0
    render_report(output, output / "trajectory.svg")
    assert ET.parse(output / "trajectory.svg").getroot().tag.endswith("svg")


@pytest.mark.integration
@pytest.mark.skipif(os.environ.get("ENVFUZZ_GAZEBO_TEST") != "1", reason="requires ROS 2 and Gazebo")
def test_valid_goal_beyond_initial_slam_extent_uses_padded_navigation_map(tmp_path):
    scenario = Scenario(
        goals=[Pose(x=11.5, y=0.0)],
        world={"min_x": -5.0, "max_x": 12.0, "min_y": -2.0, "max_y": 2.0},
    )

    output = tmp_path / "out-of-map"
    result = run_gazebo(scenario, output, timeout=30, watchdog=90)

    assert result.status in {"completed", "mission_failed", "timeout"}
    assert not (output / "map-bounds-failure.json").exists()
    metadata = json.loads((output / "navigation-map.json").read_text())
    raw = json.loads((output / "slam-map.json").read_text())
    assert metadata["navigation"]["origin_x"] < metadata["source"]["origin_x"]
    assert metadata["navigation"]["width"] > metadata["source"]["width"]
    assert (raw["width"], raw["height"]) == (metadata["source"]["width"], metadata["source"]["height"])


@pytest.mark.integration
@pytest.mark.skipif(os.environ.get("ENVFUZZ_GAZEBO_TEST") != "1", reason="requires ROS 2 and Gazebo")
def test_oversized_navigation_map_stops_before_goal_dispatch(tmp_path, monkeypatch):
    monkeypatch.setenv("ENVFUZZ_NAVIGATION_MAP_MAX_CELLS", "10")
    scenario = Scenario()
    output = tmp_path / "oversized-map"

    result = run_gazebo(scenario, output, timeout=30, watchdog=90)

    assert result.status == "simulator_failed"
    assert result.reason.startswith("navigation_map_size_limit_exceeded:")
    failure = json.loads((output / "map-size-failure.json").read_text())
    assert failure["reason_code"] == "navigation_map_size_limit_exceeded"
    assert "cells; limit is 10" in failure["detail"]
    assert json.loads((output / "metrics.json").read_text())["goals_reached"] == 0


@pytest.mark.integration
@pytest.mark.skipif(os.environ.get("ENVFUZZ_GAZEBO_TEST") != "1", reason="requires ROS 2 and Gazebo")
def test_in_bounds_multi_goal_mission_dispatches_all_goals(tmp_path):
    scenario = Scenario(goals=[Pose(x=1.0, y=0.0), Pose(x=2.0, y=0.0)])
    output = tmp_path / "multi-goal"

    result = run_gazebo(scenario, output, timeout=60, watchdog=120)

    assert result.status == "completed", (output / "logs.txt").read_text()
    metrics = json.loads((output / "metrics.json").read_text())
    assert metrics["goals_reached"] == 2


@pytest.mark.integration
@pytest.mark.skipif(os.environ.get("ENVFUZZ_GAZEBO_TEST") != "1", reason="requires ROS 2 and Gazebo")
def test_case_378_goal_is_covered_by_scenario_sized_navigation_map(tmp_path):
    fixture = Path(__file__).parent / "fixtures" / "case-000378.json"
    scenario = Scenario.model_validate_json(fixture.read_text(encoding="utf-8"))
    output = tmp_path / "case-000378"

    result = run_gazebo(scenario, output, timeout=120, watchdog=300)

    assert result.status != "simulator_failed", (output / "logs.txt").read_text()
    assert not (output / "map-bounds-failure.json").exists()
    metadata = json.loads((output / "navigation-map.json").read_text(encoding="utf-8"))
    bounds = MapBounds(
        width=metadata["navigation"]["width"], height=metadata["navigation"]["height"],
        resolution=metadata["navigation"]["resolution"],
        origin_x=metadata["navigation"]["origin_x"], origin_y=metadata["navigation"]["origin_y"],
        origin_yaw=metadata["navigation"]["origin_yaw"],
    )
    alignment = json.loads((output / "map-alignment.json").read_text(encoding="utf-8"))
    map_anchor = alignment["map_anchor"]
    world_anchor = alignment["world_anchor"]
    goal = scenario.goals[0]
    dx, dy = goal.x - world_anchor["x"], goal.y - world_anchor["y"]
    cosine, sine = math.cos(map_anchor["yaw_offset"]), math.sin(map_anchor["yaw_offset"])
    map_goal = (
        map_anchor["x"] + dx * cosine - dy * sine,
        map_anchor["y"] + dx * sine + dy * cosine,
    )
    assert bounds.contains(*map_goal)

    params = yaml.safe_load((output / "nav2.yaml").read_text(encoding="utf-8"))
    global_settings = params["global_costmap"]["global_costmap"]["ros__parameters"]
    local_settings = params["local_costmap"]["local_costmap"]["ros__parameters"]
    assert global_settings["static_layer"]["map_topic"] == "/envfuzz/navigation_map"
    assert global_settings["inflation_layer"]["inflation_radius"] == 0.4
    assert local_settings["inflation_layer"]["inflation_radius"] == 0.4
    assert global_settings["robot_radius"] == 0.22
    assert metadata["navigation"]["width"] * metadata["navigation"]["height"] == metadata["cell_count"]
    assert metadata["padding_value"] == -1
    assert metadata["padding_cell_count"] > 0
    raw_map = json.loads((output / "slam-map.json").read_text(encoding="utf-8"))
    assert (raw_map["width"], raw_map["height"]) == (
        metadata["source"]["width"], metadata["source"]["height"],
    )
