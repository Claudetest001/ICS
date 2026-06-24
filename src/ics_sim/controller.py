"""Deterministic virtual robot behavior for VDA5050 simulation."""

from __future__ import annotations

from collections.abc import Callable
from copy import deepcopy
from datetime import UTC, datetime
from math import isfinite
from typing import Any

from ics_vda.types import Pose2D, RobotIdentity


class OrderRejected(ValueError):
    """Raised when an order cannot be safely accepted by the controller."""


class RobotController:
    """A minimal Phase 1 controller that completes an order in one step."""

    __slots__ = (
        "_identity",
        "_pose",
        "_map_id",
        "_clock",
        "_next_header_id",
        "_order_id",
        "_order_update_id",
        "_nodes",
        "_edges",
        "_last_node_id",
        "_last_node_sequence_id",
    )

    def __init__(
        self,
        identity: RobotIdentity,
        pose: Pose2D,
        map_id: str = "L1",
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        if not isinstance(identity, RobotIdentity):
            raise TypeError("identity must be a RobotIdentity")
        if not isinstance(pose, Pose2D):
            raise TypeError("pose must be a Pose2D")
        if not isinstance(map_id, str) or map_id == "":
            raise ValueError("map_id must be a non-empty string")
        if clock is not None and not callable(clock):
            raise TypeError("clock must be callable")

        self._identity = identity
        self._pose = pose
        self._map_id = map_id
        self._clock = clock or (lambda: datetime.now(UTC))
        self._next_header_id = 0
        self._order_id = ""
        self._order_update_id = 0
        self._nodes: list[dict[str, Any]] = []
        self._edges: list[dict[str, Any]] = []
        self._last_node_id = ""
        self._last_node_sequence_id = 0

    @property
    def identity(self) -> RobotIdentity:
        return self._identity

    @property
    def pose(self) -> Pose2D:
        return self._pose

    @property
    def map_id(self) -> str:
        return self._map_id

    def move_to(self, pose: Pose2D, map_id: str) -> None:
        """Update the robot pose while preserving order state."""
        if not isinstance(pose, Pose2D):
            raise TypeError("pose must be a Pose2D")
        if not isinstance(map_id, str) or map_id == "":
            raise ValueError("map_id must be a non-empty string")

        self._pose = pose
        self._map_id = map_id

    def accept(self, order: dict[str, Any]) -> None:
        """Validate and defensively retain the order data needed for traversal."""
        if self._nodes or self._edges:
            raise OrderRejected("cannot accept an order while an active order remains")

        if not isinstance(order, dict):
            raise OrderRejected("order must be an object")

        order_id = _required_string(order, "orderId", "order")
        order_update_id = _required_integer(order, "orderUpdateId", "order")
        if order_update_id < 0:
            raise OrderRejected("orderUpdateId must be non-negative")
        if "manufacturer" in order or "serialNumber" in order:
            manufacturer = _required_string(order, "manufacturer", "order")
            serial_number = _required_string(order, "serialNumber", "order")
            if (
                manufacturer,
                serial_number,
            ) != (self._identity.manufacturer, self._identity.serial_number):
                raise OrderRejected("order identity does not match robot")

        raw_nodes = order.get("nodes")
        raw_edges = order.get("edges")
        if not isinstance(raw_nodes, list) or not raw_nodes:
            raise OrderRejected("nodes must be a non-empty array")
        if not isinstance(raw_edges, list):
            raise OrderRejected("edges must be an array")

        nodes = [_normalize_node(node, index) for index, node in enumerate(raw_nodes)]
        edges = [_normalize_edge(edge, index) for index, edge in enumerate(raw_edges)]

        self._order_id = order_id
        self._order_update_id = order_update_id
        self._nodes = nodes
        self._edges = edges

    def step(self) -> None:
        """Complete the active order by moving directly to its final node."""
        if not self._nodes:
            return

        final_node = self._nodes[-1]
        position = final_node["nodePosition"]
        theta = position.get("theta", self._pose.theta)
        self._pose = Pose2D(position["x"], position["y"], theta)
        self._map_id = position["mapId"]
        self._last_node_id = final_node["nodeId"]
        self._last_node_sequence_id = final_node["sequenceId"]
        self._nodes = []
        self._edges = []

    def state(self) -> dict[str, Any]:
        """Return a fresh VDA5050 3.0 state snapshot."""
        timestamp = self._clock()
        if not isinstance(timestamp, datetime):
            raise TypeError("clock must return a datetime")
        if timestamp.tzinfo is None or timestamp.utcoffset() is None:
            raise ValueError("clock must return a timezone-aware datetime")

        header_id = self._next_header_id
        self._next_header_id += 1
        return {
            "headerId": header_id,
            "timestamp": timestamp.astimezone(UTC).isoformat().replace("+00:00", "Z"),
            "version": "3.0.0",
            "manufacturer": self._identity.manufacturer,
            "serialNumber": self._identity.serial_number,
            "orderId": self._order_id,
            "orderUpdateId": self._order_update_id,
            "lastNodeId": self._last_node_id,
            "lastNodeSequenceId": self._last_node_sequence_id,
            "nodeStates": deepcopy(self._nodes),
            "edgeStates": deepcopy(self._edges),
            "mobileRobotPosition": {
                "x": self._pose.x,
                "y": self._pose.y,
                "theta": self._pose.theta,
                "mapId": self._map_id,
                "localized": True,
            },
            "velocity": {"vx": 0.0, "vy": 0.0, "omega": 0.0},
            "driving": False,
            "paused": False,
            "actionStates": [],
            "instantActionStates": [],
            "powerSupply": {"stateOfCharge": 100.0, "charging": False},
            "operatingMode": "AUTOMATIC",
            "errors": [],
            "information": [],
            "safetyState": {
                "activeEmergencyStop": "NONE",
                "fieldViolation": False,
            },
        }


def _normalize_node(value: Any, index: int) -> dict[str, Any]:
    context = f"nodes[{index}]"
    if not isinstance(value, dict):
        raise OrderRejected(f"{context} must be an object")

    node = {
        "nodeId": _required_string(value, "nodeId", context),
        "sequenceId": _required_integer(value, "sequenceId", context),
        "released": _required_boolean(value, "released", context),
    }
    if "nodeDescriptor" in value:
        node["nodeDescriptor"] = _required_string(value, "nodeDescriptor", context)
    node["nodePosition"] = _normalize_position(value.get("nodePosition"), context)
    return node


def _normalize_position(value: Any, context: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise OrderRejected(f"{context}.nodePosition must be an object")

    x = _required_number(value, "x", f"{context}.nodePosition")
    y = _required_number(value, "y", f"{context}.nodePosition")
    map_id = _required_string(value, "mapId", f"{context}.nodePosition")
    position: dict[str, Any] = {"x": x, "y": y, "mapId": map_id}
    if "theta" in value:
        theta = _required_number(value, "theta", f"{context}.nodePosition")
        try:
            Pose2D(x, y, theta)
        except (TypeError, ValueError) as error:
            raise OrderRejected(f"{context}.nodePosition: {error}") from error
        position["theta"] = theta
    return position


def _normalize_edge(value: Any, index: int) -> dict[str, Any]:
    context = f"edges[{index}]"
    if not isinstance(value, dict):
        raise OrderRejected(f"{context} must be an object")

    edge = {
        "edgeId": _required_string(value, "edgeId", context),
        "sequenceId": _required_integer(value, "sequenceId", context),
        "released": _required_boolean(value, "released", context),
    }
    if "edgeDescriptor" in value:
        edge["edgeDescriptor"] = _required_string(value, "edgeDescriptor", context)
    return edge


def _required_string(value: dict[str, Any], key: str, context: str) -> str:
    result = value.get(key)
    if not isinstance(result, str) or result == "":
        raise OrderRejected(f"{context}.{key} must be a non-empty string")
    return result


def _required_integer(value: dict[str, Any], key: str, context: str) -> int:
    result = value.get(key)
    if isinstance(result, bool) or not isinstance(result, int):
        raise OrderRejected(f"{context}.{key} must be an integer")
    return result


def _required_boolean(value: dict[str, Any], key: str, context: str) -> bool:
    result = value.get(key)
    if not isinstance(result, bool):
        raise OrderRejected(f"{context}.{key} must be a boolean")
    return result


def _required_number(value: dict[str, Any], key: str, context: str) -> int | float:
    result = value.get(key)
    if (
        isinstance(result, bool)
        or not isinstance(result, (int, float))
        or not isfinite(result)
    ):
        raise OrderRejected(f"{context}.{key} must be a finite number")
    return result
