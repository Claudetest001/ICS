import json
from http import HTTPStatus
from pathlib import Path

from ics_vda.types import NavigationCommand, Pose2D
from ics_web.api import ApiServer, build_navigation_command, handle_api_request
from ics_web.state import RobotStateStore


ROOT = Path(__file__).parents[2]


def _state(serial: str) -> dict:
    return {
        "manufacturer": "ICS",
        "serialNumber": serial,
        "orderId": "",
        "lastNodeId": "lobby",
        "nodeStates": [],
        "edgeStates": [],
        "mobileRobotPosition": {
            "x": 2.0,
            "y": 2.0,
            "theta": 0.0,
            "mapId": "hotel_l1",
            "localized": True,
        },
        "information": [
            {
                "infoType": "robotType",
                "infoLevel": "INFO",
                "infoReferences": [
                    {"referenceKey": "type", "referenceValue": "passenger"},
                    {"referenceKey": "color", "referenceValue": "#2563eb"},
                ],
                "description": "passenger robot",
            }
        ],
    }


def test_robot_state_store_summarizes_multiple_robot_types() -> None:
    store = RobotStateStore()
    store.update(_state("passenger-01"))
    store.update(_state("parts-01"))

    robots = store.robots()

    assert [robot["serialNumber"] for robot in robots] == ["parts-01", "passenger-01"]
    assert robots[1]["type"] == "passenger"
    assert robots[1]["color"] == "#2563eb"
    assert robots[1]["identity"] == "ICS/passenger-01"


def test_robot_state_store_returns_defensive_copies() -> None:
    store = RobotStateStore()
    store.update(_state("passenger-01"))

    robot = store.robot("passenger-01")
    assert robot is not None
    robot["position"]["x"] = 99.0
    robot["raw"]["mobileRobotPosition"]["x"] = 99.0

    fresh = store.robot("passenger-01")
    assert fresh is not None
    assert fresh["position"]["x"] == 2.0
    assert fresh["raw"]["mobileRobotPosition"]["x"] == 2.0


def test_handle_api_request_returns_map_and_robots() -> None:
    server = ApiServer.for_test(ROOT / "sim" / "hotel")
    server.state.update(_state("passenger-01"))

    map_status, map_payload = handle_api_request(server, "GET", "/api/map", b"")
    robots_status, robots_payload = handle_api_request(
        server, "GET", "/api/robots", b""
    )

    assert map_status == HTTPStatus.OK
    assert map_payload["mapId"] == "hotel_l1"
    assert robots_status == HTTPStatus.OK
    assert robots_payload[0]["serialNumber"] == "passenger-01"


def test_build_navigation_command_uses_latest_robot_state() -> None:
    server = ApiServer.for_test(ROOT / "sim" / "hotel")
    server.state.update(_state("passenger-01"))

    command = build_navigation_command(server, "passenger-01", "front-desk")

    assert isinstance(command, NavigationCommand)
    assert command.fleet == "passenger"
    assert command.robot == "passenger-01"
    assert command.map_id == "hotel_l1"
    assert command.start == Pose2D(2.0, 2.0, 0.0)
    assert command.goal == Pose2D(5.0, 2.0, 0.0)


def test_build_navigation_command_rejects_unknown_destination() -> None:
    server = ApiServer.for_test(ROOT / "sim" / "hotel")
    status, payload = handle_api_request(
        server,
        "POST",
        "/api/robots/passenger-01/navigate",
        json.dumps({"destination": "missing"}).encode("utf-8"),
    )

    assert status == HTTPStatus.BAD_REQUEST
    assert payload["error"] == "unknown destination"
