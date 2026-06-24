import json
from types import SimpleNamespace

from ics_sim import multi_app
from ics_vda.mqtt import InMemoryMqtt
from ics_vda.topics import VdaTopic
from ics_vda.types import RobotIdentity


def test_subscribe_robot_orders_accepts_order_under_lock() -> None:
    identity = RobotIdentity("ICS", "parts-01")
    lock = RecordingLock()
    fleet = OrderFleet(identity, lock)
    client = InMemoryMqtt()
    schemas = RecordingSchemas()
    order = {"orderId": "order-1"}

    multi_app.subscribe_robot_orders(fleet, client, schemas, lock)
    client.publish(VdaTopic(identity, "order").value, json.dumps(order))

    assert schemas.validated == [("order", order)]
    assert fleet.accepted == [(identity, order, True)]
    assert lock.events == ["enter", "accept", "exit"]


def test_tick_and_snapshot_states_holds_lock_for_tick_and_states() -> None:
    lock = RecordingLock()
    fleet = SnapshotFleet(lock)

    states = multi_app.tick_and_snapshot_states(fleet, lock)

    assert states == [{"manufacturer": "ICS", "serialNumber": "parts-01"}]
    assert fleet.events == [("tick", True), ("states", True)]
    assert lock.events == ["enter", "exit"]


class RecordingLock:
    def __init__(self) -> None:
        self.events: list[str] = []
        self.active = False

    def __enter__(self) -> None:
        self.events.append("enter")
        self.active = True

    def __exit__(self, *_: object) -> None:
        self.events.append("exit")
        self.active = False


class RecordingSchemas:
    def __init__(self) -> None:
        self.validated: list[tuple[str, dict]] = []

    def validate(self, topic: str, message: dict) -> None:
        self.validated.append((topic, message))


class OrderFleet:
    def __init__(self, identity: RobotIdentity, lock: RecordingLock) -> None:
        self._identity = identity
        self._lock = lock
        self.accepted: list[tuple[RobotIdentity, dict, bool]] = []

    def robots(self) -> list[SimpleNamespace]:
        return [SimpleNamespace(identity=self._identity)]

    def accept_order(self, identity: RobotIdentity, order: dict) -> None:
        self._lock.events.append("accept")
        self.accepted.append((identity, order, self._lock.active))


class SnapshotFleet:
    def __init__(self, lock: RecordingLock) -> None:
        self._lock = lock
        self.events: list[tuple[str, bool]] = []
        self._states = [{"manufacturer": "ICS", "serialNumber": "parts-01"}]

    def tick(self) -> None:
        self.events.append(("tick", self._lock.active))

    def states(self) -> list[dict]:
        self.events.append(("states", self._lock.active))
        return self._states
