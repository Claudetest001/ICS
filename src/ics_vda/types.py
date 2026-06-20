"""Shared VDA5050 value types."""

from dataclasses import dataclass
from math import isfinite, pi
import re


_IDENTITY_PART = re.compile(r"[A-Za-z0-9_.:-]+")


@dataclass(frozen=True, slots=True)
class RobotIdentity:
    """Manufacturer and serial number used in VDA5050 topic paths."""

    manufacturer: str
    serial_number: str

    def __post_init__(self) -> None:
        for value in (self.manufacturer, self.serial_number):
            if _IDENTITY_PART.fullmatch(value) is None:
                raise ValueError(f"invalid VDA identity part: {value}")


@dataclass(frozen=True, slots=True)
class Pose2D:
    """A finite planar pose with an orientation in radians."""

    x: float
    y: float
    theta: float

    def __post_init__(self) -> None:
        for field_name in ("x", "y", "theta"):
            value = getattr(self, field_name)
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise TypeError(f"{field_name} must be numeric")
            if not isfinite(value):
                raise ValueError(f"{field_name} must be finite")

        if not -pi <= self.theta <= pi:
            raise ValueError("theta must be within [-pi, pi]")


@dataclass(frozen=True, slots=True)
class NavigationCommand:
    """An RMF navigation task translated into a VDA5050 order."""

    task_id: str
    fleet: str
    robot: str
    map_id: str
    start: Pose2D
    goal: Pose2D

    def __post_init__(self) -> None:
        for field_name in ("task_id", "fleet", "robot", "map_id"):
            value = getattr(self, field_name)
            if not isinstance(value, str):
                raise TypeError(f"{field_name} must be a string")
            if value == "":
                raise ValueError("command identifiers and map cannot be empty")

        for field_name in ("start", "goal"):
            if not isinstance(getattr(self, field_name), Pose2D):
                raise TypeError(f"{field_name} must be a Pose2D")
