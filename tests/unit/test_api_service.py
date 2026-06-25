import json
from http import HTTPStatus
from pathlib import Path
from typing import Any

from ics_sim.fleet import FleetSimulation
from ics_vda.topics import VdaTopic
from ics_vda.types import NavigationCommand, Pose2D
from ics_web.api import (
    DEFAULT_API_PORT,
    ApiServer,
    build_navigation_command,
    handle_api_request,
)
from ics_web.state import RobotStateStore


ROOT = Path(__file__).parents[2]


def test_default_api_port_matches_react_ui_default() -> None:
    assert DEFAULT_API_PORT == 8000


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


def test_handle_api_request_returns_single_robot() -> None:
    server = ApiServer.for_test(ROOT / "sim" / "hotel")
    server.state.update(_state("passenger-01"))

    status, payload = handle_api_request(
        server, "GET", "/api/robots/passenger-01", b""
    )

    assert status == HTTPStatus.OK
    assert payload["serialNumber"] == "passenger-01"
    assert payload["identity"] == "ICS/passenger-01"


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


def test_navigate_request_publishes_navigation_command() -> None:
    server = ApiServer.for_test(ROOT / "sim" / "hotel")
    server.bridge = RecordingBridge()

    status, payload = handle_api_request(
        server,
        "POST",
        "/api/robots/passenger-01/navigate",
        json.dumps({"destination": "front-desk"}).encode("utf-8"),
    )

    assert status == HTTPStatus.ACCEPTED
    assert payload["status"] == "accepted"
    assert server.bridge.commands[0][0].serial_number == "passenger-01"
    assert server.bridge.commands[0][1].goal == Pose2D(5.0, 2.0, 0.0)


def test_navigate_request_rejects_invalid_json() -> None:
    server = ApiServer.for_test(ROOT / "sim" / "hotel")

    status, payload = handle_api_request(
        server, "POST", "/api/robots/passenger-01/navigate", b"{"
    )

    assert status == HTTPStatus.BAD_REQUEST
    assert payload["error"] == "invalid json"


def test_navigate_request_rejects_missing_destination() -> None:
    server = ApiServer.for_test(ROOT / "sim" / "hotel")

    status, payload = handle_api_request(
        server,
        "POST",
        "/api/robots/passenger-01/navigate",
        json.dumps({}).encode("utf-8"),
    )

    assert status == HTTPStatus.BAD_REQUEST
    assert payload["error"] == "missing destination"


def test_navigate_request_rejects_unknown_robot() -> None:
    server = ApiServer.for_test(ROOT / "sim" / "hotel")

    status, payload = handle_api_request(
        server,
        "POST",
        "/api/robots/missing/navigate",
        json.dumps({"destination": "front-desk"}).encode("utf-8"),
    )

    assert status == HTTPStatus.NOT_FOUND
    assert payload["error"] == "unknown robot"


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


def test_navigate_request_returns_service_unavailable_when_publish_fails() -> None:
    server = ApiServer.for_test(ROOT / "sim" / "hotel")
    server.bridge = FailingBridge()

    status, payload = handle_api_request(
        server,
        "POST",
        "/api/robots/passenger-01/navigate",
        json.dumps({"destination": "front-desk"}).encode("utf-8"),
    )

    assert status == HTTPStatus.SERVICE_UNAVAILABLE
    assert payload["error"] == "navigation publish failed"


def test_demo_patrol_publishes_one_command_per_configured_robot() -> None:
    server = ApiServer.for_test(ROOT / "sim" / "hotel")
    server.bridge = RecordingBridge()

    status, payload = handle_api_request(server, "POST", "/api/demo/patrol", b"")

    assert status == HTTPStatus.ACCEPTED
    assert payload == {"status": "accepted", "commands": 5, "robots": 5}
    assert [identity.serial_number for identity, _ in server.bridge.commands] == [
        "passenger-01",
        "passenger-02",
        "parts-01",
        "parts-02",
        "cleaner-01",
    ]
    assert [command.goal for _, command in server.bridge.commands] == [
        Pose2D(2.0, 2.0, 0.0),
        Pose2D(2.0, 2.0, 0.0),
        Pose2D(13.0, 1.0, 0.0),
        Pose2D(13.0, 1.0, 0.0),
        Pose2D(8.0, 6.0, 3.14),
    ]


def test_demo_patrol_returns_service_unavailable_when_publish_fails() -> None:
    server = ApiServer.for_test(ROOT / "sim" / "hotel")
    server.bridge = FailingBridge()

    status, payload = handle_api_request(server, "POST", "/api/demo/patrol", b"")

    assert status == HTTPStatus.SERVICE_UNAVAILABLE
    assert payload["error"] == "patrol publish failed"


def test_demo_patrol_reports_partial_publish_failures() -> None:
    server = ApiServer.for_test(ROOT / "sim" / "hotel")
    server.bridge = FailsSecondPublishBridge()

    status, payload = handle_api_request(server, "POST", "/api/demo/patrol", b"")

    assert status == HTTPStatus.SERVICE_UNAVAILABLE
    assert payload["error"] == "patrol publish failed"
    assert payload["published"] == [
        "passenger-01",
        "parts-01",
        "parts-02",
        "cleaner-01",
    ]
    assert payload["failed"] == [
        {
            "serialNumber": "passenger-02",
            "error": "publish failed for passenger-02",
        }
    ]


def test_api_server_subscribes_state_updates_into_store() -> None:
    server = ApiServer.for_test(ROOT / "sim" / "hotel")
    identity = server.scenario.robots[0].identity
    state = FleetSimulation(server.scenario).robot_state(identity)

    server.mqtt.publish(
        VdaTopic(identity, "state").value,
        json.dumps(state),
    )

    robot = server.state.robot("passenger-01")
    assert robot is not None
    assert robot["serialNumber"] == "passenger-01"


class RecordingBridge:
    def __init__(self) -> None:
        self.commands: list[tuple[Any, NavigationCommand]] = []

    def navigate(self, identity: Any, command: NavigationCommand) -> None:
        self.commands.append((identity, command))


class FailingBridge:
    def navigate(self, identity: Any, command: NavigationCommand) -> None:
        raise RuntimeError("mqtt broker unavailable")


class FailsSecondPublishBridge:
    def __init__(self) -> None:
        self.commands: list[tuple[Any, NavigationCommand]] = []

    def navigate(self, identity: Any, command: NavigationCommand) -> None:
        if identity.serial_number == "passenger-02":
            raise RuntimeError(f"publish failed for {identity.serial_number}")
        self.commands.append((identity, command))
