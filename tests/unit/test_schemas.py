from pathlib import Path
import json

import pytest
from jsonschema import Draft202012Validator

from ics_vda.schemas import SchemaRegistry, VdaValidationError


SCHEMA_DIR = Path(__file__).parents[2] / "schemas" / "vda5050" / "v3"
TOPICS = (
    "connection",
    "factsheet",
    "instantActions",
    "order",
    "state",
    "visualization",
)


def test_order_requires_identity_and_nodes(tmp_path: Path) -> None:
    schema = {
        "type": "object",
        "required": ["manufacturer", "serialNumber", "nodes", "edges"],
    }
    (tmp_path / "order.schema").write_text(json.dumps(schema))
    registry = SchemaRegistry(tmp_path)
    with pytest.raises(VdaValidationError):
        registry.validate("order", {"manufacturer": "ICS"})


def test_unknown_topic_is_rejected(tmp_path: Path) -> None:
    registry = SchemaRegistry(tmp_path)
    with pytest.raises(KeyError, match="unknown VDA schema"):
        registry.validate("unknown", {})


def test_topic_cannot_traverse_outside_schema_directory(tmp_path: Path) -> None:
    schema_dir = tmp_path / "schemas"
    schema_dir.mkdir()
    (tmp_path / "outside.schema").write_text("{}", encoding="utf-8")

    registry = SchemaRegistry(schema_dir)

    with pytest.raises(KeyError, match=r"unknown VDA schema: \.\./outside"):
        registry.validate("../outside", {})


def test_existing_unsupported_schema_is_rejected(tmp_path: Path) -> None:
    (tmp_path / "unsupported.schema").write_text("{}", encoding="utf-8")
    registry = SchemaRegistry(tmp_path)

    with pytest.raises(KeyError, match="unknown VDA schema: unsupported"):
        registry.validate("unsupported", {})


def test_validation_error_includes_topic_and_sorted_json_paths(tmp_path: Path) -> None:
    schema = {
        "type": "object",
        "properties": {
            "name": {"type": "string"},
            "items": {
                "type": "array",
                "items": {"type": "object", "required": ["id"]},
            },
        },
    }
    (tmp_path / "order.schema").write_text(json.dumps(schema), encoding="utf-8")
    registry = SchemaRegistry(tmp_path)

    with pytest.raises(VdaValidationError) as exc_info:
        registry.validate("order", {"name": 1, "items": [{}]})

    assert str(exc_info.value) == (
        "invalid order: $.items[0]: 'id' is a required property; "
        "$.name: 1 is not of type 'string'"
    )


@pytest.mark.parametrize("topic", TOPICS)
def test_committed_schema_is_valid_draft_2020_12(topic: str) -> None:
    registry = SchemaRegistry(SCHEMA_DIR)

    validator = registry._validator(topic)

    Draft202012Validator.check_schema(validator.schema)


def test_validator_is_cached_per_topic(tmp_path: Path) -> None:
    (tmp_path / "order.schema").write_text("{}", encoding="utf-8")
    registry = SchemaRegistry(tmp_path)

    registry.validate("order", {})
    first_validator = registry._validators["order"]
    registry.validate("order", {})

    assert registry._validators == {"order": first_validator}
    assert registry._validators["order"] is first_validator
