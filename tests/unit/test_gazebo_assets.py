from pathlib import Path
from xml.etree import ElementTree as ET


WORLD = Path(__file__).parents[2] / "sim" / "gazebo" / "worlds" / "ics_demo.sdf"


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
    root = Path(__file__).parents[2]
    world = ET.parse(root / "sim" / "gazebo" / "worlds" / "ics_hotel.sdf")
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
