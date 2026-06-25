"""HTTP API service for the hotel operations React UI."""

from __future__ import annotations

import json
import logging
import os
from copy import deepcopy
from datetime import UTC, datetime
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Protocol
from urllib.parse import unquote, urlparse

from ics_sim.scenario import (
    ScenarioRobot,
    default_hotel_scenario_dir,
    load_hotel_scenario,
)
from ics_vda.bridge import VdaBridge
from ics_vda.mqtt import InMemoryMqtt, PahoMqtt
from ics_vda.topics import VdaTopic
from ics_vda.types import NavigationCommand, Pose2D, RobotIdentity
from ics_web.state import RobotStateStore


logger = logging.getLogger(__name__)

DEFAULT_API_PORT = 8000


class MqttTransport(Protocol):
    def subscribe(self, topic: str, handler: Any) -> None:
        ...

    def publish(self, topic: str, payload: str) -> None:
        ...


class ApiServer:
    """Container for scenario data, robot state, MQTT, and VDA bridge."""

    def __init__(
        self,
        scenario_dir: str | Path | None = None,
        mqtt_host: str = "localhost",
        mqtt_port: int = 1883,
        *,
        connect_mqtt: bool = True,
        mqtt: MqttTransport | None = None,
    ) -> None:
        self.scenario = load_hotel_scenario(
            scenario_dir or default_hotel_scenario_dir()
        )
        self.state = RobotStateStore()
        self.mqtt: MqttTransport = mqtt or PahoMqtt("ics-hotel-api")
        self.bridge = VdaBridge(self.mqtt)
        self._robots_by_serial = {
            robot.identity.serial_number: robot for robot in self.scenario.robots
        }
        self._connected = False

        if connect_mqtt:
            if not isinstance(self.mqtt, PahoMqtt):
                raise TypeError("connect_mqtt requires a PahoMqtt transport")
            self.mqtt.connect(mqtt_host, mqtt_port)
            self._connected = True

        self._subscribe_robot_states()

    @classmethod
    def for_test(cls, scenario_dir: str | Path) -> "ApiServer":
        """Build an API server without opening a network MQTT connection."""
        return cls(
            scenario_dir=scenario_dir,
            connect_mqtt=False,
            mqtt=InMemoryMqtt(),
        )

    def robot_config(self, serial_number: str) -> ScenarioRobot | None:
        return self._robots_by_serial.get(serial_number)

    def identity_for_serial(self, serial_number: str) -> RobotIdentity | None:
        robot = self.robot_config(serial_number)
        return robot.identity if robot is not None else None

    def close(self) -> None:
        if self._connected and isinstance(self.mqtt, PahoMqtt):
            self.mqtt.disconnect()
            self._connected = False

    def _subscribe_robot_states(self) -> None:
        for robot in self.scenario.robots:
            identity = robot.identity
            self.bridge.register(identity)
            self.mqtt.subscribe(VdaTopic(identity, "state").value, self._on_state)

    def _on_state(self, _: str, body: str) -> None:
        self.state.update(json.loads(body))


def handle_api_request(
    server: ApiServer,
    method: str,
    path: str,
    body: bytes,
) -> tuple[HTTPStatus, Any]:
    """Handle one API request and return an HTTP status plus JSON payload."""
    route = _path_parts(path)
    normalized_method = method.upper()

    if normalized_method == "GET" and route == ["api", "health"]:
        return HTTPStatus.OK, {"status": "ok", "robots": len(server.state.robots())}

    if normalized_method == "GET" and route == ["api", "map"]:
        return HTTPStatus.OK, _json_copy(dict(server.scenario.map_geometry))

    if normalized_method == "GET" and route == ["api", "robots"]:
        return HTTPStatus.OK, server.state.robots()

    if (
        normalized_method == "GET"
        and len(route) == 3
        and route[:2] == ["api", "robots"]
    ):
        robot = server.state.robot(route[2])
        if robot is None:
            return HTTPStatus.NOT_FOUND, {"error": "unknown robot"}
        return HTTPStatus.OK, robot

    if (
        normalized_method == "POST"
        and len(route) == 4
        and route[:2] == ["api", "robots"]
        and route[3] == "navigate"
    ):
        return _handle_navigate(server, route[2], body)

    if normalized_method == "POST" and route == ["api", "demo", "patrol"]:
        return _handle_demo_patrol(server)

    return HTTPStatus.NOT_FOUND, {"error": "not found"}


def build_navigation_command(
    server: ApiServer,
    serial_number: str,
    destination: str,
) -> NavigationCommand:
    """Create a navigation command for a scenario robot and destination."""
    robot = server.robot_config(serial_number)
    if robot is None:
        raise ValueError("unknown robot")
    if destination not in server.scenario.routes.destinations:
        raise ValueError("unknown destination")

    return _build_navigation_command_for_robot(server, robot, destination)


def handler_factory(server: ApiServer):
    class Handler(BaseHTTPRequestHandler):
        def do_OPTIONS(self) -> None:
            self._send_json(HTTPStatus.NO_CONTENT, {})

        def do_GET(self) -> None:
            self._handle()

        def do_POST(self) -> None:
            self._handle()

        def log_message(self, format: str, *args: object) -> None:
            logger.info(format, *args)

        def _handle(self) -> None:
            body = self.rfile.read(_content_length(self))
            status, payload = handle_api_request(server, self.command, self.path, body)
            self._send_json(status, payload)

        def _send_json(self, status: HTTPStatus, payload: object) -> None:
            data = (
                b""
                if status == HTTPStatus.NO_CONTENT
                else json.dumps(payload).encode("utf-8")
            )
            self.send_response(status)
            self.send_header("access-control-allow-origin", "*")
            self.send_header("access-control-allow-methods", "GET, POST, OPTIONS")
            self.send_header("access-control-allow-headers", "content-type")
            self.send_header("content-type", "application/json")
            self.send_header("content-length", str(len(data)))
            self.end_headers()
            if data:
                self.wfile.write(data)

    return Handler


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    server = ApiServer(
        os.getenv("ICS_HOTEL_SCENARIO_DIR") or None,
        mqtt_host=os.getenv("MQTT_HOST", "localhost"),
        mqtt_port=int(os.getenv("MQTT_PORT", "1883")),
    )
    httpd = ThreadingHTTPServer(
        ("0.0.0.0", int(os.getenv("ICS_API_PORT", str(DEFAULT_API_PORT)))),
        handler_factory(server),
    )
    try:
        httpd.serve_forever()
    finally:
        server.close()


def _handle_navigate(
    server: ApiServer,
    serial_number: str,
    body: bytes,
) -> tuple[HTTPStatus, dict[str, Any]]:
    try:
        payload = json.loads(body.decode("utf-8") if body else "{}")
    except (UnicodeDecodeError, json.JSONDecodeError):
        return HTTPStatus.BAD_REQUEST, {"error": "invalid json"}

    destination = payload.get("destination") if isinstance(payload, dict) else None
    if not isinstance(destination, str) or destination == "":
        return HTTPStatus.BAD_REQUEST, {"error": "missing destination"}

    robot = server.robot_config(serial_number)
    if robot is None:
        return HTTPStatus.NOT_FOUND, {"error": "unknown robot"}
    if destination not in server.scenario.routes.destinations:
        return HTTPStatus.BAD_REQUEST, {"error": "unknown destination"}

    command = _build_navigation_command_for_robot(server, robot, destination)
    try:
        server.bridge.navigate(robot.identity, command)
    except _PUBLISH_ERRORS:
        logger.exception(
            "failed to publish navigation command for %s/%s",
            robot.identity.manufacturer,
            robot.identity.serial_number,
        )
        return HTTPStatus.SERVICE_UNAVAILABLE, {
            "error": "navigation publish failed"
        }

    return (
        HTTPStatus.ACCEPTED,
        {
            "status": "accepted",
            "serialNumber": serial_number,
            "destination": destination,
            "taskId": command.task_id,
        },
    )


def _handle_demo_patrol(server: ApiServer) -> tuple[HTTPStatus, dict[str, Any]]:
    commands: list[tuple[RobotIdentity, NavigationCommand]] = []
    for robot in server.scenario.robots:
        route = server.scenario.routes.routes[robot.patrol_route]
        command = _build_navigation_command_for_robot(server, robot, route[0])
        commands.append((robot.identity, command))

    published: list[str] = []
    failed: list[dict[str, str]] = []
    for identity, command in commands:
        try:
            server.bridge.navigate(identity, command)
            published.append(identity.serial_number)
        except _PUBLISH_ERRORS as error:
            logger.exception(
                "failed to publish demo patrol command for %s/%s",
                identity.manufacturer,
                identity.serial_number,
            )
            failed.append(
                {
                    "serialNumber": identity.serial_number,
                    "error": str(error),
                }
            )

    if failed:
        return (
            HTTPStatus.SERVICE_UNAVAILABLE,
            {
                "error": "patrol publish failed",
                "published": published,
                "failed": failed,
            },
        )

    return (
        HTTPStatus.ACCEPTED,
        {
            "status": "accepted",
            "commands": len(commands),
            "robots": len(server.scenario.robots),
        },
    )


def _build_navigation_command_for_robot(
    server: ApiServer,
    robot: ScenarioRobot,
    destination: str,
) -> NavigationCommand:
    start = _latest_pose(server, robot.identity.serial_number) or robot.initial_pose
    goal = server.scenario.routes.nodes[destination]
    return NavigationCommand(
        task_id=_task_id(robot.identity.serial_number, destination),
        fleet=robot.robot_type,
        robot=robot.identity.serial_number,
        map_id=server.scenario.map_id,
        start=start,
        goal=goal,
    )


def _latest_pose(server: ApiServer, serial_number: str) -> Pose2D | None:
    robot = server.state.robot(serial_number)
    if robot is None:
        return None
    position = robot["position"]
    try:
        return Pose2D(
            float(position["x"]),
            float(position["y"]),
            float(position["theta"]),
        )
    except (KeyError, TypeError, ValueError):
        return None


def _task_id(serial_number: str, destination: str) -> str:
    timestamp = int(datetime.now(UTC).timestamp() * 1000)
    return f"api-{serial_number}-{destination}-{timestamp}"


def _path_parts(path: str) -> list[str]:
    parsed = urlparse(path)
    return [unquote(part) for part in parsed.path.split("/") if part]


def _content_length(handler: BaseHTTPRequestHandler) -> int:
    try:
        return int(handler.headers.get("content-length", "0"))
    except ValueError:
        return 0


def _json_copy(value: Any) -> Any:
    return deepcopy(json.loads(json.dumps(value)))


_PUBLISH_ERRORS = (OSError, RuntimeError, TimeoutError)


if __name__ == "__main__":
    main()
