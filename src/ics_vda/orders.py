"""Translation of RMF navigation commands into VDA5050 orders."""

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from ics_vda.correlation import CorrelationRepository
from ics_vda.types import NavigationCommand, Pose2D, RobotIdentity


class OrderFactory:
    """Build VDA5050 3.0 orders while maintaining header sequence state."""

    def __init__(
        self,
        correlations: CorrelationRepository,
        clock: Callable[[], datetime],
    ) -> None:
        self._correlations = correlations
        self._clock = clock
        self._next_header_ids: dict[RobotIdentity, int] = {}

    def build(
        self, identity: RobotIdentity, command: NavigationCommand
    ) -> dict[str, Any]:
        """Translate a navigation command into an official VDA5050 order."""
        if command.robot != identity.serial_number:
            raise ValueError(
                f"identity robot {identity.serial_number} does not match "
                f"command robot {command.robot}"
            )

        timestamp = self._clock()
        if not isinstance(timestamp, datetime):
            raise TypeError("clock must return a datetime")
        if timestamp.tzinfo is None or timestamp.utcoffset() is None:
            raise ValueError("clock must return a timezone-aware datetime")

        correlation = self._correlations.reserve(
            command.task_id, command.fleet, command.robot
        )
        header_id = self._next_header_ids.get(identity, 0)
        self._next_header_ids[identity] = header_id + 1

        return {
            "headerId": header_id,
            "timestamp": timestamp.astimezone(UTC).isoformat().replace("+00:00", "Z"),
            "version": "3.0.0",
            "manufacturer": identity.manufacturer,
            "serialNumber": identity.serial_number,
            "orderId": correlation.order_id,
            "orderUpdateId": correlation.order_update_id,
            "nodes": [
                _node("start", 0, command.map_id, command.start),
                _node("goal", 2, command.map_id, command.goal),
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

    def mark_published(self, task_id: str) -> None:
        """Confirm that the pending order for a task was published."""
        self._correlations.commit(task_id)


def _node(
    node_id: str, sequence_id: int, map_id: str, pose: Pose2D
) -> dict[str, Any]:
    return {
        "nodeId": node_id,
        "sequenceId": sequence_id,
        "released": True,
        "nodePosition": {
            "x": pose.x,
            "y": pose.y,
            "theta": pose.theta,
            "mapId": map_id,
        },
        "actions": [],
    }
