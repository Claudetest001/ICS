from pathlib import Path
import json

import pytest

from ics_vda.schemas import SchemaRegistry, VdaValidationError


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
