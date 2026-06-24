from pathlib import Path

import pytest

from ics_sim.fleet import FleetSimulation
from ics_sim.scenario import load_hotel_scenario
from ics_vda.types import RobotIdentity


ROOT = Path(__file__).parents[2]


def _parts_order() -> dict:
    return {
        "orderId": "order-1",
        "orderUpdateId": 0,
        "nodes": [
            {
                "nodeId": "start",
                "sequenceId": 0,
                "released": True,
                "nodePosition": {
                    "x": 13.0,
                    "y": 1.0,
                    "theta": 0.0,
                    "mapId": "hotel_l1",
                },
                "actions": [],
            },
            {
                "nodeId": "goal",
                "sequenceId": 2,
                "released": True,
                "nodePosition": {
                    "x": 5.0,
                    "y": 2.0,
                    "theta": 0.0,
                    "mapId": "hotel_l1",
                },
                "actions": [],
            },
        ],
        "edges": [
            {
                "edgeId": "start-goal",
                "sequenceId": 1,
                "released": True,
                "actions": [],
            }
        ],
    }


def test_fleet_simulation_builds_one_robot_per_scenario_robot() -> None:
    scenario = load_hotel_scenario(ROOT / "sim" / "hotel")
    fleet = FleetSimulation(scenario)

    assert sorted(robot.identity.serial_number for robot in fleet.robots()) == [
        "cleaner-01",
        "parts-01",
        "parts-02",
        "passenger-01",
        "passenger-02",
    ]


def test_fleet_simulation_moves_selected_robot_toward_destination() -> None:
    scenario = load_hotel_scenario(ROOT / "sim" / "hotel")
    fleet = FleetSimulation(scenario)
    identity = RobotIdentity("ICS", "passenger-01")

    before = fleet.robot_state(identity)["mobileRobotPosition"]
    fleet.navigate(identity, "room-101")
    for _ in range(20):
        fleet.tick()
    after = fleet.robot_state(identity)["mobileRobotPosition"]

    assert after["x"] > before["x"]
    assert after["y"] >= before["y"]
    assert fleet.robot_state(identity)["serialNumber"] == "passenger-01"


def test_fleet_simulation_accepts_vda_order_for_matching_robot() -> None:
    scenario = load_hotel_scenario(ROOT / "sim" / "hotel")
    fleet = FleetSimulation(scenario)
    identity = RobotIdentity("ICS", "parts-01")

    fleet.accept_order(identity, _parts_order())
    fleet.tick()

    state = fleet.robot_state(identity)
    assert state["orderId"] == "order-1"
    assert state["serialNumber"] == "parts-01"


def test_fleet_simulation_adds_scenario_information_to_robot_state() -> None:
    scenario = load_hotel_scenario(ROOT / "sim" / "hotel")
    fleet = FleetSimulation(scenario)

    state = fleet.robot_state(RobotIdentity("ICS", "passenger-01"))

    assert state["information"] == [
        {
            "infoType": "robotType",
            "infoReferences": [
                {"referenceKey": "type", "referenceValue": "passenger"}
            ],
            "infoLevel": "INFO",
        },
        {
            "infoType": "robotColor",
            "infoReferences": [
                {"referenceKey": "color", "referenceValue": "#2563eb"}
            ],
            "infoLevel": "INFO",
        },
    ]


def test_fleet_simulation_states_returns_all_robot_states() -> None:
    scenario = load_hotel_scenario(ROOT / "sim" / "hotel")
    fleet = FleetSimulation(scenario)

    assert sorted(state["serialNumber"] for state in fleet.states()) == [
        "cleaner-01",
        "parts-01",
        "parts-02",
        "passenger-01",
        "passenger-02",
    ]


def test_fleet_simulation_start_patrols_moves_toward_first_patrol_node() -> None:
    scenario = load_hotel_scenario(ROOT / "sim" / "hotel")
    fleet = FleetSimulation(scenario)
    identity = RobotIdentity("ICS", "passenger-02")

    before = fleet.robot_state(identity)["mobileRobotPosition"]
    fleet.start_patrols()
    fleet.tick()
    after = fleet.robot_state(identity)["mobileRobotPosition"]

    assert after["x"] < before["x"]
    assert after["y"] == before["y"]


def test_fleet_simulation_completes_vda_order_when_target_is_reached() -> None:
    scenario = load_hotel_scenario(ROOT / "sim" / "hotel")
    fleet = FleetSimulation(scenario)
    identity = RobotIdentity("ICS", "parts-01")

    fleet.accept_order(identity, _parts_order())
    for _ in range(30):
        fleet.tick()

    state = fleet.robot_state(identity)
    assert state["orderId"] == "order-1"
    assert state["lastNodeId"] == "goal"
    assert state["nodeStates"] == []
    assert state["edgeStates"] == []


def test_fleet_simulation_rejects_navigation_while_order_is_active() -> None:
    scenario = load_hotel_scenario(ROOT / "sim" / "hotel")
    fleet = FleetSimulation(scenario)
    identity = RobotIdentity("ICS", "parts-01")

    fleet.accept_order(identity, _parts_order())

    with pytest.raises(ValueError, match="active order"):
        fleet.navigate(identity, "service")
    fleet.tick()

    state = fleet.robot_state(identity)
    assert state["orderId"] == "order-1"
    assert state["lastNodeId"] == ""
    assert state["nodeStates"] != []


def test_fleet_simulation_rejects_start_patrols_while_order_is_active() -> None:
    scenario = load_hotel_scenario(ROOT / "sim" / "hotel")
    fleet = FleetSimulation(scenario)
    identity = RobotIdentity("ICS", "parts-01")

    fleet.accept_order(identity, _parts_order())

    with pytest.raises(ValueError, match="active order"):
        fleet.start_patrols()
    fleet.tick()

    state = fleet.robot_state(identity)
    assert state["orderId"] == "order-1"
    assert state["lastNodeId"] == ""
    assert state["nodeStates"] != []


def test_fleet_simulation_rejects_unknown_robot_and_destination() -> None:
    scenario = load_hotel_scenario(ROOT / "sim" / "hotel")
    fleet = FleetSimulation(scenario)

    with pytest.raises(ValueError, match="unknown robot"):
        fleet.robot_state(RobotIdentity("ICS", "missing-01"))
    with pytest.raises(ValueError, match="unknown destination"):
        fleet.navigate(RobotIdentity("ICS", "passenger-01"), "missing-room")
