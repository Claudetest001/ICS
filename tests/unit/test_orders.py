from dataclasses import FrozenInstanceError
from datetime import UTC, datetime, timedelta, timezone
from math import inf, nan, pi
from pathlib import Path

import pytest

from ics_vda.correlation import CorrelationRepository
from ics_vda.orders import OrderFactory
from ics_vda.schemas import SchemaRegistry
from ics_vda.types import NavigationCommand, Pose2D, RobotIdentity


SCHEMA_DIR = Path(__file__).parents[2] / "schemas" / "vda5050" / "v3"


def _command(task_id: str = "task-1") -> NavigationCommand:
    return NavigationCommand(
        task_id=task_id,
        fleet="fleet-1",
        robot="robot-1",
        map_id="L1",
        start=Pose2D(1.0, 2.0, 0.25),
        goal=Pose2D(3.0, 4.0, -0.5),
    )


def test_build_translates_navigation_command_to_exact_order() -> None:
    repository = CorrelationRepository(uuid_factory=lambda: "order-1")
    factory = OrderFactory(
        repository,
        clock=lambda: datetime(2026, 6, 20, 1, 2, 3, 456000, tzinfo=UTC),
    )

    order = factory.build(RobotIdentity("ICS", "robot-1"), _command())

    assert order == {
        "headerId": 0,
        "timestamp": "2026-06-20T01:02:03.456000Z",
        "version": "3.0.0",
        "manufacturer": "ICS",
        "serialNumber": "robot-1",
        "orderId": "order-1",
        "orderUpdateId": 0,
        "nodes": [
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
                "actions": [],
            },
            {
                "nodeId": "goal",
                "sequenceId": 2,
                "released": True,
                "nodePosition": {
                    "x": 3.0,
                    "y": 4.0,
                    "theta": -0.5,
                    "mapId": "L1",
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


def test_built_order_validates_against_official_schema_without_trajectory() -> None:
    factory = OrderFactory(
        CorrelationRepository(uuid_factory=lambda: "order-1"),
        clock=lambda: datetime(2026, 6, 20, tzinfo=UTC),
    )

    order = factory.build(RobotIdentity("ICS", "robot-1"), _command())

    SchemaRegistry(SCHEMA_DIR).validate("order", order)
    assert "trajectory" not in order["edges"][0]


def test_repeat_task_reuses_order_and_increments_header_and_update_ids() -> None:
    factory = OrderFactory(
        CorrelationRepository(uuid_factory=lambda: "order-1"),
        clock=lambda: datetime(2026, 6, 20, tzinfo=UTC),
    )
    identity = RobotIdentity("ICS", "robot-1")

    first = factory.build(identity, _command())
    factory.mark_published("task-1")
    second = factory.build(identity, _command())

    assert (first["headerId"], first["orderId"], first["orderUpdateId"]) == (
        0,
        "order-1",
        0,
    )
    assert (second["headerId"], second["orderId"], second["orderUpdateId"]) == (
        1,
        "order-1",
        1,
    )


def test_retry_before_mark_reuses_order_update_with_new_header() -> None:
    factory = OrderFactory(
        CorrelationRepository(uuid_factory=lambda: "order-1"),
        clock=lambda: datetime(2026, 6, 20, tzinfo=UTC),
    )
    identity = RobotIdentity("ICS", "robot-1")

    first = factory.build(identity, _command())
    retry = factory.build(identity, _command())

    assert (first["headerId"], first["orderId"], first["orderUpdateId"]) == (
        0,
        "order-1",
        0,
    )
    assert (retry["headerId"], retry["orderId"], retry["orderUpdateId"]) == (
        1,
        "order-1",
        0,
    )


def test_mark_published_rejects_task_without_built_order() -> None:
    factory = OrderFactory(
        CorrelationRepository(),
        clock=lambda: datetime(2026, 6, 20, tzinfo=UTC),
    )

    with pytest.raises(ValueError, match="pending"):
        factory.mark_published("task-1")


def test_header_ids_increment_per_robot_identity() -> None:
    order_ids = iter(("order-a", "order-b"))
    factory = OrderFactory(
        CorrelationRepository(uuid_factory=lambda: next(order_ids)),
        clock=lambda: datetime(2026, 6, 20, tzinfo=UTC),
    )
    identity_a = RobotIdentity("ICS", "robot-a")
    identity_b = RobotIdentity("ICS", "robot-b")

    a_first = factory.build(
        identity_a,
        NavigationCommand(
            "task-a", "fleet-1", "robot-a", "L1", Pose2D(0, 0, 0), Pose2D(1, 1, 0)
        ),
    )
    b_first = factory.build(
        identity_b,
        NavigationCommand(
            "task-b", "fleet-1", "robot-b", "L1", Pose2D(0, 0, 0), Pose2D(1, 1, 0)
        ),
    )
    a_retry = factory.build(
        identity_a,
        NavigationCommand(
            "task-a", "fleet-1", "robot-a", "L1", Pose2D(0, 0, 0), Pose2D(1, 1, 0)
        ),
    )

    assert [a_first["headerId"], b_first["headerId"], a_retry["headerId"]] == [
        0,
        0,
        1,
    ]


def test_new_factory_starts_header_ids_at_zero() -> None:
    clock = lambda: datetime(2026, 6, 20, tzinfo=UTC)

    first = OrderFactory(
        CorrelationRepository(uuid_factory=lambda: "order-1"), clock
    )
    second = OrderFactory(
        CorrelationRepository(uuid_factory=lambda: "order-2"), clock
    )

    assert first.build(RobotIdentity("ICS", "robot-1"), _command())["headerId"] == 0
    assert second.build(RobotIdentity("ICS", "robot-1"), _command())["headerId"] == 0


def test_timestamp_is_normalized_to_utc() -> None:
    factory = OrderFactory(
        CorrelationRepository(uuid_factory=lambda: "order-1"),
        clock=lambda: datetime(
            2026, 6, 20, 10, 2, 3, tzinfo=timezone(timedelta(hours=9))
        ),
    )

    order = factory.build(RobotIdentity("ICS", "robot-1"), _command())

    assert order["timestamp"] == "2026-06-20T01:02:03Z"


def test_naive_clock_result_is_rejected_without_consuming_ids() -> None:
    times = iter(
        (
            datetime(2026, 6, 20),
            datetime(2026, 6, 20, tzinfo=UTC),
        )
    )
    factory = OrderFactory(
        CorrelationRepository(uuid_factory=lambda: "order-1"),
        clock=lambda: next(times),
    )
    identity = RobotIdentity("ICS", "robot-1")

    with pytest.raises(ValueError, match="timezone-aware"):
        factory.build(identity, _command())

    order = factory.build(identity, _command())
    assert (order["headerId"], order["orderUpdateId"]) == (0, 0)


def test_command_robot_must_match_identity_serial_number() -> None:
    factory = OrderFactory(
        CorrelationRepository(uuid_factory=lambda: "order-1"),
        clock=lambda: datetime(2026, 6, 20, tzinfo=UTC),
    )

    with pytest.raises(ValueError, match="robot-2.*robot-1"):
        factory.build(RobotIdentity("ICS", "robot-2"), _command())


def test_pose_and_command_are_frozen_and_slotted() -> None:
    pose = Pose2D(1.0, 2.0, 0.0)
    command = _command()

    with pytest.raises(FrozenInstanceError):
        pose.x = 2.0
    with pytest.raises(FrozenInstanceError):
        command.task_id = "task-2"

    assert not hasattr(pose, "__dict__")
    assert not hasattr(command, "__dict__")


@pytest.mark.parametrize("field", ["x", "y", "theta"])
@pytest.mark.parametrize("value", [nan, inf, -inf])
def test_pose_rejects_non_finite_values(field: str, value: float) -> None:
    values = {"x": 1.0, "y": 2.0, "theta": 0.0}
    values[field] = value

    with pytest.raises(ValueError, match="finite"):
        Pose2D(**values)


@pytest.mark.parametrize("theta", [-pi, pi])
def test_pose_accepts_theta_boundaries(theta: float) -> None:
    assert Pose2D(1.0, 2.0, theta).theta == theta


@pytest.mark.parametrize("theta", [-pi - 0.001, pi + 0.001])
def test_pose_rejects_theta_outside_boundaries(theta: float) -> None:
    with pytest.raises(ValueError, match="theta"):
        Pose2D(1.0, 2.0, theta)


@pytest.mark.parametrize("field", ["x", "y", "theta"])
@pytest.mark.parametrize("value", ["1", None, True])
def test_pose_rejects_non_numeric_values(field: str, value: object) -> None:
    values: dict[str, object] = {"x": 1.0, "y": 2.0, "theta": 0.0}
    values[field] = value

    with pytest.raises(TypeError, match=field):
        Pose2D(**values)


@pytest.mark.parametrize("field", ["task_id", "fleet", "robot", "map_id"])
def test_command_rejects_empty_identifiers(field: str) -> None:
    values = {
        "task_id": "task-1",
        "fleet": "fleet-1",
        "robot": "robot-1",
        "map_id": "L1",
        "start": Pose2D(1.0, 2.0, 0.0),
        "goal": Pose2D(3.0, 4.0, 0.0),
    }
    values[field] = ""

    with pytest.raises(ValueError, match="empty"):
        NavigationCommand(**values)


@pytest.mark.parametrize("field", ["start", "goal"])
def test_command_requires_pose_instances(field: str) -> None:
    values = {
        "task_id": "task-1",
        "fleet": "fleet-1",
        "robot": "robot-1",
        "map_id": "L1",
        "start": Pose2D(1.0, 2.0, 0.0),
        "goal": Pose2D(3.0, 4.0, 0.0),
    }
    values[field] = (1.0, 2.0, 0.0)

    with pytest.raises(TypeError, match=field):
        NavigationCommand(**values)
