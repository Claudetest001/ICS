import re

import pytest

from ics_vda.schemas import SUPPORTED_TOPICS as SCHEMA_TOPICS
from ics_vda.topics import SUPPORTED_TOPICS, VdaTopic, parse_topic
from ics_vda.types import RobotIdentity


EXPECTED_TOPICS = frozenset(
    {
        "connection",
        "factsheet",
        "instantActions",
        "order",
        "state",
        "visualization",
    }
)


def test_supported_topics_have_one_canonical_definition() -> None:
    assert SUPPORTED_TOPICS == EXPECTED_TOPICS
    assert SCHEMA_TOPICS is SUPPORTED_TOPICS


def test_topic_round_trip() -> None:
    topic = VdaTopic(RobotIdentity("ICS", "robot-01:A"), "order")

    assert topic.value == "vda5050/v3/ICS/robot-01:A/order"
    assert parse_topic(topic.value) == topic


@pytest.mark.parametrize(
    "value",
    ["bad/name", "robot#1", "robot+1", "robot$1", "", " ", "robot 1", "roboté"],
)
@pytest.mark.parametrize("field", ["manufacturer", "serial_number"])
def test_identity_rejects_invalid_parts(field: str, value: str) -> None:
    values = {"manufacturer": "ICS", "serial_number": "robot-01"}
    values[field] = value

    with pytest.raises(
        ValueError, match=f"^invalid VDA identity part: {re.escape(value)}$"
    ):
        RobotIdentity(**values)


@pytest.mark.parametrize(
    "topic",
    [
        "mqtt/v3/ICS/robot-01/order",
        "vda5050/v2/ICS/robot-01/order",
        "vda5050/v3/ICS/robot-01/unknown",
        "vda5050/v3/bad+name/robot-01/order",
    ],
)
def test_parse_topic_rejects_invalid_content(topic: str) -> None:
    with pytest.raises(ValueError):
        parse_topic(topic)


@pytest.mark.parametrize(
    "topic",
    [
        "",
        "vda5050/v3/ICS/robot-01",
        "vda5050/v3/ICS/robot-01/order/extra",
    ],
)
def test_parse_topic_rejects_invalid_segment_count_with_useful_error(topic: str) -> None:
    with pytest.raises(ValueError, match="five segments"):
        parse_topic(topic)


def test_topic_rejects_unsupported_subtopic() -> None:
    with pytest.raises(ValueError, match="unsupported VDA topic: unknown"):
        VdaTopic(RobotIdentity("ICS", "robot-01"), "unknown")
