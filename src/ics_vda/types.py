"""Shared VDA5050 value types."""

from dataclasses import dataclass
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
