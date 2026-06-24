"""In-memory robot state summaries for the hotel operations API."""

from __future__ import annotations

from copy import deepcopy
from threading import Lock
from typing import Any


class RobotStateStore:
    """Store latest VDA state snapshots and expose React-friendly summaries."""

    def __init__(self) -> None:
        self._states: dict[tuple[str, str], dict[str, Any]] = {}
        self._lock = Lock()

    def update(self, state: dict[str, Any]) -> None:
        """Record the latest state for one robot."""
        key = (state["manufacturer"], state["serialNumber"])
        with self._lock:
            self._states[key] = deepcopy(state)

    def robots(self) -> list[dict[str, Any]]:
        """Return all robot summaries sorted by VDA identity."""
        with self._lock:
            return [self._summary(self._states[key]) for key in sorted(self._states)]

    def robot(self, serial_number: str) -> dict[str, Any] | None:
        """Return one robot summary by serial number, if a state is known."""
        with self._lock:
            for manufacturer, serial in sorted(self._states):
                if serial == serial_number:
                    return self._summary(self._states[(manufacturer, serial)])
        return None

    def _summary(self, state: dict[str, Any]) -> dict[str, Any]:
        robot_type, color = _robot_style(state)
        manufacturer = state["manufacturer"]
        serial_number = state["serialNumber"]
        return {
            "identity": f"{manufacturer}/{serial_number}",
            "manufacturer": manufacturer,
            "serialNumber": serial_number,
            "type": robot_type,
            "color": color,
            "orderId": state.get("orderId", ""),
            "lastNodeId": state.get("lastNodeId", ""),
            "position": deepcopy(state.get("mobileRobotPosition", {})),
            "nodeStates": deepcopy(state.get("nodeStates", [])),
            "edgeStates": deepcopy(state.get("edgeStates", [])),
            "raw": deepcopy(state),
        }


def _robot_style(state: dict[str, Any]) -> tuple[str, str]:
    robot_type = "unknown"
    color = "#94a3b8"
    information = state.get("information", [])
    if not isinstance(information, list):
        return robot_type, color

    for item in information:
        if not isinstance(item, dict):
            continue
        references = item.get("infoReferences", [])
        if not isinstance(references, list):
            continue
        for reference in references:
            if not isinstance(reference, dict):
                continue
            key = reference.get("referenceKey")
            value = reference.get("referenceValue")
            if key == "type" and isinstance(value, str) and value:
                robot_type = value
            if key == "color" and isinstance(value, str) and value:
                color = value

    return robot_type, color
