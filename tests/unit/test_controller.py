from dataclasses import FrozenInstanceError
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

import pytest

from ics_sim.controller import OrderRejected, RobotController
from ics_vda.schemas import SchemaRegistry
from ics_vda.types import Pose2D, RobotIdentity


SCHEMA_DIR = Path(__file__).parents[2] / "schemas" / "vda5050" / "v3"


def _order(order_id: str = "order-1", update_id: int = 0) -> dict:
    return {
        "orderId": order_id,
        "orderUpdateId": update_id,
        "nodes": [
            {
                "nodeId": "start",
                "sequenceId": 0,
                "released": True,
                "nodePosition": {"x": 1.0, "y": 2.0, "theta": 0.25, "mapId": "L1"},
                "actions": [{"actionId": "ignored-node-action"}],
                "custom": "ignored",
            },
            {
                "nodeId": "goal",
                "sequenceId": 2,
                "released": True,
                "nodeDescriptor": "Goal",
                "nodePosition": {"x": 3.0, "y": 4.0, "mapId": "L2"},
                "actions": [],
            },
        ],
        "edges": [
            {
                "edgeId": "start-goal",
                "sequenceId": 1,
                "released": True,
                "edgeDescriptor": "Route",
                "actions": [{"actionId": "ignored-edge-action"}],
                "custom": "ignored",
            }
        ],
    }


def _controller(
    clock=lambda: datetime(2026, 6, 20, 1, 2, 3, 456000, tzinfo=UTC),
) -> RobotController:
    return RobotController(
        RobotIdentity("ICS", "robot-1"),
        Pose2D(0.0, 0.0, -0.5),
        clock=clock,
    )


def test_accept_exposes_schema_valid_pending_state_without_order_extras() -> None:
    controller = _controller()
    controller.accept(_order())

    state = controller.state()

    SchemaRegistry(SCHEMA_DIR).validate("state", state)
    assert state["orderId"] == "order-1"
    assert state["orderUpdateId"] == 0
    assert state["nodeStates"] == [
        {
            "nodeId": "start",
            "sequenceId": 0,
            "released": True,
            "nodePosition": {
                "x": 1.0,
                "y": 2.0,
                "theta": 0.25,
                "mapId": "L1",
            },
        },
        {
            "nodeId": "goal",
            "sequenceId": 2,
            "released": True,
            "nodeDescriptor": "Goal",
            "nodePosition": {"x": 3.0, "y": 4.0, "mapId": "L2"},
        },
    ]
    assert state["edgeStates"] == [
        {
            "edgeId": "start-goal",
            "sequenceId": 1,
            "released": True,
            "edgeDescriptor": "Route",
        }
    ]
    assert state["actionStates"] == []
    assert state["instantActionStates"] == []


def test_step_moves_to_final_node_and_clears_pending_state() -> None:
    controller = _controller()
    controller.accept(_order())

    controller.step()
    state = controller.state()

    assert controller.pose == Pose2D(3.0, 4.0, -0.5)
    assert controller.map_id == "L2"
    assert state["lastNodeId"] == "goal"
    assert state["lastNodeSequenceId"] == 2
    assert state["nodeStates"] == []
    assert state["edgeStates"] == []
    assert state["mobileRobotPosition"] == {
        "x": 3.0,
        "y": 4.0,
        "theta": -0.5,
        "mapId": "L2",
        "localized": True,
    }
    SchemaRegistry(SCHEMA_DIR).validate("state", state)


def test_move_to_updates_position_and_map() -> None:
    controller = _controller()

    controller.move_to(Pose2D(4.0, 5.0, 0.75), "L2")

    state = controller.state()
    assert controller.pose == Pose2D(4.0, 5.0, 0.75)
    assert controller.map_id == "L2"
    assert state["mobileRobotPosition"] == {
        "x": 4.0,
        "y": 5.0,
        "theta": 0.75,
        "mapId": "L2",
        "localized": True,
    }


def test_state_header_and_timestamp_are_per_controller_and_utc() -> None:
    local_time = datetime(
        2026, 6, 20, 10, 2, 3, tzinfo=timezone(timedelta(hours=9))
    )
    first = _controller(clock=lambda: local_time)
    second = _controller(clock=lambda: local_time)

    assert first.state()["headerId"] == 0
    assert first.state()["headerId"] == 1
    second_state = second.state()
    assert second_state["headerId"] == 0
    assert second_state["timestamp"] == "2026-06-20T01:02:03Z"


def test_idle_state_is_schema_valid_and_step_is_noop() -> None:
    controller = RobotController(
        RobotIdentity("ICS", "robot-1"),
        Pose2D(1.0, 2.0, 0.25),
        map_id="warehouse",
        clock=lambda: datetime(2026, 6, 20, tzinfo=UTC),
    )

    controller.step()
    state = controller.state()

    assert (state["orderId"], state["orderUpdateId"]) == ("", 0)
    assert (state["lastNodeId"], state["lastNodeSequenceId"]) == ("", 0)
    assert state["nodeStates"] == []
    assert state["edgeStates"] == []
    assert state["velocity"] == {"vx": 0.0, "vy": 0.0, "omega": 0.0}
    assert state["driving"] is False
    assert state["paused"] is False
    assert state["operatingMode"] == "AUTOMATIC"
    assert state["powerSupply"] == {"stateOfCharge": 100.0, "charging": False}
    assert state["errors"] == []
    assert state["information"] == []
    assert state["safetyState"] == {
        "activeEmergencyStop": "NONE",
        "fieldViolation": False,
    }
    SchemaRegistry(SCHEMA_DIR).validate("state", state)


def test_rejects_concurrent_order_but_accepts_next_after_completion() -> None:
    controller = _controller()
    controller.accept(_order())

    with pytest.raises(OrderRejected, match="active order"):
        controller.accept(_order("order-2"))

    controller.step()
    controller.accept(_order("order-2"))
    assert controller.state()["orderId"] == "order-2"


def test_rejects_same_order_replay_without_replacing_pending_route() -> None:
    controller = _controller()
    controller.accept(_order())
    replacement = _order()
    replacement["nodes"][-1]["nodePosition"] = {
        "x": 99.0,
        "y": 100.0,
        "theta": 0.75,
        "mapId": "replacement",
    }

    with pytest.raises(OrderRejected, match="active order"):
        controller.accept(replacement)

    assert controller.state()["nodeStates"][-1]["nodePosition"]["x"] == 3.0
    controller.step()
    assert controller.pose == Pose2D(3.0, 4.0, -0.5)
    assert controller.map_id == "L2"


def test_rejects_order_for_different_robot_identity() -> None:
    controller = _controller()
    order = _order()
    order["manufacturer"] = "ICS"
    order["serialNumber"] = "robot-2"

    with pytest.raises(OrderRejected, match="order identity"):
        controller.accept(order)

    state = controller.state()
    assert state["orderId"] == ""
    assert state["nodeStates"] == []
    assert controller.pose == Pose2D(0.0, 0.0, -0.5)


def test_accepts_order_for_matching_robot_identity() -> None:
    controller = _controller()
    order = _order()
    order["manufacturer"] = "ICS"
    order["serialNumber"] = "robot-1"

    controller.accept(order)

    assert controller.state()["orderId"] == "order-1"


def test_accept_defensively_copies_order_data() -> None:
    controller = _controller()
    order = _order()
    controller.accept(order)

    order["orderId"] = "changed"
    order["nodes"][-1]["nodeId"] = "changed"
    order["nodes"][-1]["nodePosition"]["x"] = 999.0
    order["edges"][0]["edgeId"] = "changed"

    pending = controller.state()
    controller.step()

    assert pending["orderId"] == "order-1"
    assert pending["nodeStates"][-1]["nodeId"] == "goal"
    assert pending["edgeStates"][0]["edgeId"] == "start-goal"
    assert controller.pose.x == 3.0


@pytest.mark.parametrize(
    ("order", "message"),
    [
        ({}, "orderId"),
        ({"orderId": "x", "orderUpdateId": 0, "nodes": [], "edges": []}, "nodes"),
        (
            {
                "orderId": "x",
                "orderUpdateId": 0,
                "nodes": [{"nodeId": "goal", "sequenceId": 0, "released": True}],
                "edges": [],
            },
            "nodePosition",
        ),
        (
            {
                "orderId": "x",
                "orderUpdateId": 0,
                "nodes": [
                    {
                        "nodeId": "goal",
                        "sequenceId": 0,
                        "released": True,
                        "nodePosition": {"x": "bad", "y": 0, "mapId": "L1"},
                    }
                ],
                "edges": [],
            },
            "nodePosition",
        ),
    ],
)
def test_rejects_malformed_orders(order: dict, message: str) -> None:
    with pytest.raises(OrderRejected, match=message):
        _controller().accept(order)


def test_state_result_is_defensive() -> None:
    controller = _controller()
    controller.accept(_order())
    first = controller.state()

    first["nodeStates"].clear()
    first["mobileRobotPosition"]["x"] = 999.0
    first["safetyState"]["fieldViolation"] = True
    second = controller.state()

    assert len(second["nodeStates"]) == 2
    assert second["mobileRobotPosition"]["x"] == 0.0
    assert second["safetyState"]["fieldViolation"] is False


@pytest.mark.parametrize(
    "clock",
    [
        lambda: datetime(2026, 6, 20),
        lambda: "2026-06-20T00:00:00Z",
    ],
)
def test_state_rejects_invalid_clock_without_consuming_header(clock) -> None:
    controller = _controller(clock=clock)

    with pytest.raises((TypeError, ValueError), match="clock"):
        controller.state()


def test_controller_uses_frozen_identity_and_pose_types() -> None:
    controller = _controller()

    with pytest.raises(FrozenInstanceError):
        controller.identity.serial_number = "changed"
    with pytest.raises(FrozenInstanceError):
        controller.pose.x = 3.0
