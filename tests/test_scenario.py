import json
import math
from xml.etree import ElementTree as ET

import pytest
from pydantic import ValidationError

from envfuzz.scenario import (
    Pose, Scenario, ScenarioObject, Size, compile_sdf, validate_generated_scenario,
    validate_scenario,
)


def test_hash_and_compilation_are_stable():
    scenario = Scenario(objects=[ScenarioObject(id="box", shape="box", pose=Pose(x=2, y=2),
                                                size=Size(x=1, y=1, z=1))])
    assert scenario.content_hash() == Scenario.model_validate_json(scenario.model_dump_json()).content_hash()
    assert compile_sdf(scenario) == compile_sdf(scenario)


def test_scene_broadcaster_is_only_added_for_graphical_replay():
    scenario = Scenario(
        goals=[Pose(x=3, y=3)],
        objects=[ScenarioObject(
            id="box", shape="box", pose=Pose(x=2, y=2), size=Size(x=1, y=1, z=1),
        )],
    )
    headless = ET.fromstring(compile_sdf(scenario))
    graphical = ET.fromstring(compile_sdf(scenario, include_scene_broadcaster=True))

    assert headless.find(".//plugin[@name='gz::sim::systems::SceneBroadcaster']") is None
    assert graphical.find(".//plugin[@name='gz::sim::systems::SceneBroadcaster']") is not None
    assert graphical.find(".//light[@name='envfuzz_review_sun']") is not None
    assert headless.find(".//light[@name='envfuzz_review_sun']") is None
    assert graphical.find(".//model[@name='floor']/link/visual/material/diffuse") is not None
    assert headless.find(".//model[@name='floor']/link/visual/material") is None
    assert graphical.find(".//model[@name='envfuzz_start_marker']") is not None
    assert graphical.find(".//model[@name='envfuzz_goal_marker_01']") is not None
    for marker in graphical.findall(".//model[@name='envfuzz_start_marker']") + graphical.findall(".//model[@name='envfuzz_goal_marker_01']"):
        assert float(marker.findtext("pose").split()[2]) == 0.0
        assert marker.find(".//collision") is None
        visual = marker.find(".//visual")
        assert visual.get("name") == "floor_circle"
        assert float(visual.findtext("pose").split()[2]) == pytest.approx(0.006)
        assert float(visual.findtext(".//cylinder/length")) == pytest.approx(0.01)
        assert visual.findtext("visibility_flags") == "2"
    assert headless.find(".//model[@name='envfuzz_start_marker']") is None
    assert headless.find(".//model[@name='envfuzz_goal_marker_01']") is None


def test_invalid_overlap_is_specific():
    scenario = Scenario(objects=[
        ScenarioObject(id="a", shape="cylinder", pose=Pose(x=2, y=2), radius=1),
        ScenarioObject(id="b", shape="cylinder", pose=Pose(x=2.5, y=2), radius=1),
    ])
    assert any("a/b" in violation for violation in validate_scenario(scenario))


def test_canonical_json_is_sorted():
    scenario = Scenario()
    assert json.loads(scenario.canonical_json()) == scenario.canonical_dict()


def test_world_includes_solid_room_and_visible_obstacles():
    scenario = Scenario(
        world={"min_x": -3, "max_x": 4, "min_y": -2, "max_y": 5},
        objects=[
            ScenarioObject(id="floor", shape="box", pose=Pose(x=3, y=3, yaw=1),
                           size=Size(x=0.5, y=1, z=0.8)),
            ScenarioObject(id="stool", shape="cylinder", pose=Pose(x=0, y=3),
                           radius=0.2, height=0.6),
        ],
    )
    world = ET.fromstring(compile_sdf(scenario)).find("world")
    assert world is not None
    assert {plugin.get("filename") for plugin in world.findall("plugin")} == {
        "gz-sim-physics-system", "gz-sim-user-commands-system",
        "gz-sim-sensors-system", "gz-sim-imu-system",
    }
    models = {model.get("name"): model for model in world.findall("model")}
    assert models.keys() == {
        "floor", "wall_west", "wall_east", "wall_south", "wall_north",
        "obstacle_floor", "obstacle_stool",
    }
    assert models["floor"].findtext("pose") == "0.5 1.5 -0.05 0 0 0"
    assert models["obstacle_floor"].findtext("pose") == "3.0 3.0 0.4 0 0 1.0"
    assert models["obstacle_stool"].findtext("pose") == "0.0 3.0 0.3 0 0 0.0"
    for model in models.values():
        collision = model.find("link/collision/geometry")
        visual = model.find("link/visual/geometry")
        assert collision is not None and visual is not None
        assert ET.tostring(collision).strip() == ET.tostring(visual).strip()


def test_rotated_box_crossing_a_wall_is_rejected():
    obstacle = ScenarioObject(id="bench", shape="box", pose=Pose(x=3, y=4.5, yaw=math.pi / 2),
                              size=Size(x=2, y=0.2))
    assert validate_scenario(Scenario(objects=[obstacle])) == ["bench: object exceeds world bounds"]


@pytest.mark.parametrize("shape, field", [("box", "size"), ("cylinder", "radius")])
def test_missing_shape_dimensions_are_rejected(shape, field):
    with pytest.raises(ValidationError, match=f"{field} is required"):
        ScenarioObject(id="obstacle", shape=shape, pose=Pose(x=3, y=3))


def test_generated_preflight_identifies_goal_blocker_with_effective_clearance():
    scenario = Scenario(
        start=Pose(x=-2.0, y=0.0), goals=[Pose(x=2.0, y=0.0)],
        objects=[ScenarioObject(
            id="crate", shape="box", pose=Pose(x=2.55, y=0.0),
            size=Size(x=0.4, y=0.4, z=0.6),
        )],
    )

    assert validate_generated_scenario(scenario) == [
        "goal 1: within 0.40 m clearance of crate",
    ]


def test_generated_preflight_identifies_wall_clearance():
    scenario = Scenario(start=Pose(x=4.7, y=0.0))

    assert validate_generated_scenario(scenario) == [
        "start: within 0.40 m clearance of east wall",
    ]


def test_generated_preflight_opt_out_keeps_authored_adversarial_route():
    scenario = Scenario(
        world={"min_x": -3.0, "max_x": 3.0, "min_y": -0.6, "max_y": 0.6},
        start=Pose(x=-2.0, y=0.0), goals=[Pose(x=2.0, y=0.0)],
        objects=[ScenarioObject(
            id="partition", shape="box", pose=Pose(x=0.0, y=0.0),
            size=Size(x=0.2, y=1.1, z=2.0),
        )],
        challenge={"allow_unreachable": True, "require_reachable": True},
    )

    assert validate_generated_scenario(scenario) == []

