"""VDA5050 JSON schema loading and validation."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator


class VdaValidationError(ValueError):
    """Raised when a VDA5050 message does not match its topic schema."""


class SchemaRegistry:
    """Load and cache validators for VDA5050 topic schemas."""

    def __init__(self, schema_dir: Path) -> None:
        self._schema_dir = Path(schema_dir)
        self._validators: dict[str, Draft202012Validator] = {}

    def validate(self, topic: str, message: Any) -> None:
        validator = self._validator(topic)
        errors = sorted(
            validator.iter_errors(message),
            key=lambda error: (list(error.absolute_path), error.message),
        )
        if errors:
            details = "; ".join(error.message for error in errors)
            raise VdaValidationError(details)

    def _validator(self, topic: str) -> Draft202012Validator:
        if topic in self._validators:
            return self._validators[topic]

        schema_path = self._schema_dir / f"{topic}.schema"
        if not schema_path.is_file():
            raise KeyError(f"unknown VDA schema: {topic}")

        schema = json.loads(schema_path.read_text(encoding="utf-8"))
        validator = Draft202012Validator(schema)
        self._validators[topic] = validator
        return validator
