"""VDA5050 MQTT topic construction and parsing."""

from dataclasses import dataclass

from ics_vda.types import RobotIdentity


SUPPORTED_TOPICS = frozenset(
    {
        "connection",
        "factsheet",
        "instantActions",
        "order",
        "state",
        "visualization",
    }
)


@dataclass(frozen=True, slots=True)
class VdaTopic:
    """A validated VDA5050 version 3 MQTT topic."""

    identity: RobotIdentity
    subtopic: str

    def __post_init__(self) -> None:
        if self.subtopic not in SUPPORTED_TOPICS:
            raise ValueError(f"unsupported VDA topic: {self.subtopic}")

    @property
    def value(self) -> str:
        return (
            f"vda5050/v3/{self.identity.manufacturer}/"
            f"{self.identity.serial_number}/{self.subtopic}"
        )


def parse_topic(value: str) -> VdaTopic:
    """Parse a VDA5050 version 3 MQTT topic."""

    segments = value.split("/")
    if len(segments) != 5:
        raise ValueError("VDA topic must contain exactly five segments")

    root, version, manufacturer, serial_number, subtopic = segments
    if root != "vda5050" or version != "v3":
        raise ValueError("VDA topic must start with vda5050/v3")

    return VdaTopic(RobotIdentity(manufacturer, serial_number), subtopic)
