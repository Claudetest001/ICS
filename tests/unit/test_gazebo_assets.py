import json
from pathlib import Path
from xml.etree import ElementTree as ET


ROOT = Path(__file__).parents[2]
WORLD = ROOT / "sim" / "gazebo" / "worlds" / "ics_demo.sdf"
HOTEL_WORLD = ROOT / "sim" / "gazebo" / "worlds" / "ics_hotel.sdf"
HOTEL_SCENARIO = ROOT / "sim" / "hotel" / "hotel_scenario.json"


def _model_pose_xy_yaw(world: ET.Element, model_name: str) -> tuple[float, float, float]:
    model = next(
        model
        for model in world.findall(".//model")
        if model.attrib.get("name") == model_name
    )
    pose = model.find("pose")
    assert pose is not None
    assert pose.text is not None
    pose_values = [float(item) for item in pose.text.split()]
    assert len(pose_values) == 6
    return pose_values[0], pose_values[1], pose_values[5]


def test_gazebo_world_contains_named_passenger_robot() -> None:
    tree = ET.parse(WORLD)
    root = tree.getroot()

    assert root.tag == "sdf"
    assert root.attrib["version"] == "1.10"
    world = root.find("world")
    assert world is not None
    assert world.attrib["name"] == "ics_demo"

    model_names = {model.attrib["name"] for model in world.findall("model")}
    assert "passenger_01" in model_names
    assert "warehouse_floor" in model_names


def test_hotel_world_contains_five_robot_models() -> None:
    world = ET.parse(HOTEL_WORLD)
    model_names = {
        model.attrib["name"]
        for model in world.findall(".//model")
        if "name" in model.attrib
    }

    assert "ics_hotel" in {
        item.attrib["name"]
        for item in world.findall(".//world")
        if "name" in item.attrib
    }
    assert {
        "passenger-01",
        "passenger-02",
        "parts-01",
        "parts-02",
        "cleaner-01",
    }.issubset(model_names)
    assert "hotel_floor" in model_names
    assert "elevator_marker" in model_names


def test_hotel_world_robot_poses_match_canonical_scenario() -> None:
    scenario = json.loads(HOTEL_SCENARIO.read_text())
    world = ET.parse(HOTEL_WORLD).getroot()

    for robot in scenario["robots"]:
        initial_pose = robot["initialPose"]

        assert _model_pose_xy_yaw(world, robot["serialNumber"]) == (
            initial_pose["x"],
            initial_pose["y"],
            initial_pose["theta"],
        )
