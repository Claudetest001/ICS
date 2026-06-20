import json
import socket
import time
from uuid import uuid4

import pytest

from ics_sim.controller import RobotController
from ics_vda.bridge import VdaBridge
from ics_vda.mqtt import PahoMqtt
from ics_vda.topics import VdaTopic
from ics_vda.types import NavigationCommand, Pose2D, RobotIdentity


def _broker_available(host: str = "localhost", port: int = 1883) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as client:
        client.settimeout(0.2)
        return client.connect_ex((host, port)) == 0


@pytest.mark.mqtt
def test_mosquitto_round_trip() -> None:
    if not _broker_available():
        pytest.skip("MQTT broker is not running on localhost:1883")

    identity = RobotIdentity("ICS", "robot-1")
    suffix = uuid4().hex
    bridge_mqtt = PahoMqtt(f"test-bridge-{suffix}")
    robot_mqtt = PahoMqtt(f"test-robot-{suffix}")
    bridge = VdaBridge(bridge_mqtt)
    robot = RobotController(identity, Pose2D(0.0, 0.0, 0.0))

    bridge_mqtt.connect("localhost", 1883)
    robot_mqtt.connect("localhost", 1883)
    try:
        bridge.register(identity)

        def on_order(_: str, body: str) -> None:
            robot.accept(json.loads(body))
            robot.step()
            robot_mqtt.publish(
                VdaTopic(identity, "state").value, json.dumps(robot.state())
            )

        robot_mqtt.subscribe(VdaTopic(identity, "order").value, on_order)
        bridge.navigate(
            identity,
            NavigationCommand(
                "task-1",
                "fleet-1",
                "robot-1",
                "L1",
                Pose2D(0.0, 0.0, 0.0),
                Pose2D(2.0, 1.0, 0.0),
            ),
        )

        deadline = time.monotonic() + 5.0
        state = None
        while time.monotonic() < deadline:
            try:
                state = bridge.latest_state(identity)
            except KeyError:
                time.sleep(0.05)
                continue
            if state["lastNodeId"] == "goal":
                break

        assert state is not None
        assert state["lastNodeId"] == "goal"
    finally:
        robot_mqtt.disconnect()
        bridge_mqtt.disconnect()
