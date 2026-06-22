from pathlib import Path
from xml.etree import ElementTree


WORLD = Path(__file__).parents[2] / "sim" / "gazebo" / "worlds" / "ics_demo.sdf"


def test_gazebo_world_contains_named_passenger_robot() -> None:
    tree = ElementTree.parse(WORLD)
    root = tree.getroot()

    assert root.tag == "sdf"
    assert root.attrib["version"] == "1.10"
    world = root.find("world")
    assert world is not None
    assert world.attrib["name"] == "ics_demo"

    model_names = {model.attrib["name"] for model in world.findall("model")}
    assert "passenger_01" in model_names
    assert "warehouse_floor" in model_names

