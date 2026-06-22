"""Bridge orchestration between RMF-shaped commands and VDA5050 MQTT."""

from __future__ import annotations

import json
from collections.abc import Callable
from copy import deepcopy
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Protocol

from ics_vda.correlation import CorrelationRepository
from ics_vda.orders import OrderFactory
from ics_vda.schemas import SchemaRegistry
from ics_vda.topics import VdaTopic
from ics_vda.types import NavigationCommand, RobotIdentity


class MqttClient(Protocol):
    def subscribe(self, topic: str, handler: Callable[[str, str], None]) -> None:
        ...

    def publish(self, topic: str, payload: str) -> None:
        ...


class VdaBridge:
    """Publish valid VDA orders and retain validated robot state snapshots."""

    def __init__(
        self,
        mqtt: MqttClient,
        schema_dir: Path | None = None,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self._mqtt = mqtt
        self._schemas = SchemaRegistry(schema_dir or _default_schema_dir())
        self._orders = OrderFactory(
            CorrelationRepository(), clock or (lambda: datetime.now(UTC))
        )
        self._states: dict[RobotIdentity, dict[str, Any]] = {}

    def register(self, identity: RobotIdentity) -> None:
        """Subscribe to a robot's VDA state topic."""
        topic = VdaTopic(identity, "state").value

        def receive(_: str, body: str) -> None:
            state = json.loads(body)
            self._schemas.validate("state", state)
            if (
                state["manufacturer"],
                state["serialNumber"],
            ) != (identity.manufacturer, identity.serial_number):
                raise ValueError("state identity does not match subscription")
            self._states[identity] = deepcopy(state)

        self._mqtt.subscribe(topic, receive)

    def navigate(self, identity: RobotIdentity, command: NavigationCommand) -> None:
        """Translate and publish a navigation command as a VDA order."""
        order = self._orders.build(identity, command)
        self._schemas.validate("order", order)
        self._mqtt.publish(VdaTopic(identity, "order").value, json.dumps(order))
        self._orders.mark_published(command.task_id)

    def latest_state(self, identity: RobotIdentity) -> dict[str, Any]:
        return deepcopy(self._states[identity])


def _default_schema_dir() -> Path:
    cwd_schema_dir = Path.cwd() / "schemas" / "vda5050" / "v3"
    if cwd_schema_dir.exists():
        return cwd_schema_dir
    return Path(__file__).parents[2] / "schemas" / "vda5050" / "v3"
