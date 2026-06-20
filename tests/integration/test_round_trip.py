import json

import pytest

from ics_sim.controller import RobotController
from ics_vda.bridge import VdaBridge
from ics_vda.mqtt import InMemoryMqtt
from ics_vda.topics import VdaTopic
from ics_vda.types import NavigationCommand, Pose2D, RobotIdentity


def test_command_reaches_robot_and_state_returns() -> None:
    mqtt = InMemoryMqtt()
    identity = RobotIdentity("ICS", "robot-1")
    controller = RobotController(identity, Pose2D(0.0, 0.0, 0.0))
    bridge = VdaBridge(mqtt)

    bridge.register(identity)
    mqtt.subscribe(
        VdaTopic(identity, "order").value,
        lambda _, body: controller.accept(json.loads(body)),
    )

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
    controller.step()
    mqtt.publish(VdaTopic(identity, "state").value, json.dumps(controller.state()))

    state = bridge.latest_state(identity)
    assert state["lastNodeId"] == "goal"
    assert state["nodeStates"] == []
    assert state["edgeStates"] == []


def test_failed_publish_does_not_advance_order_update_id() -> None:
    mqtt = InMemoryMqtt()
    identity = RobotIdentity("ICS", "robot-1")
    bridge = VdaBridge(mqtt)
    published: list[dict] = []

    def fail_once(topic: str, payload: str) -> None:
        published.append(json.loads(payload))
        if len(published) == 1:
            raise RuntimeError("publish failed")

    mqtt.subscribe(VdaTopic(identity, "order").value, fail_once)
    command = NavigationCommand(
        "task-1",
        "fleet-1",
        "robot-1",
        "L1",
        Pose2D(0.0, 0.0, 0.0),
        Pose2D(2.0, 1.0, 0.0),
    )

    with pytest.raises(RuntimeError, match="publish failed"):
        bridge.navigate(identity, command)

    bridge.navigate(identity, command)

    assert [order["orderUpdateId"] for order in published] == [0, 0]
    assert published[0]["orderId"] == published[1]["orderId"]


def test_rejects_state_payload_for_different_robot_identity() -> None:
    mqtt = InMemoryMqtt()
    identity = RobotIdentity("ICS", "robot-1")
    bridge = VdaBridge(mqtt)
    bridge.register(identity)
    state = RobotController(
        RobotIdentity("ICS", "robot-2"), Pose2D(0.0, 0.0, 0.0)
    ).state()

    with pytest.raises(ValueError, match="state identity"):
        mqtt.publish(VdaTopic(identity, "state").value, json.dumps(state))

    with pytest.raises(KeyError):
        bridge.latest_state(identity)


def test_latest_state_is_defensive() -> None:
    mqtt = InMemoryMqtt()
    identity = RobotIdentity("ICS", "robot-1")
    controller = RobotController(identity, Pose2D(0.0, 0.0, 0.0))
    bridge = VdaBridge(mqtt)
    bridge.register(identity)

    mqtt.publish(VdaTopic(identity, "state").value, json.dumps(controller.state()))
    first = bridge.latest_state(identity)
    first["mobileRobotPosition"]["x"] = 99.0
    first["safetyState"]["fieldViolation"] = True

    second = bridge.latest_state(identity)
    assert second["mobileRobotPosition"]["x"] == 0.0
    assert second["safetyState"]["fieldViolation"] is False
