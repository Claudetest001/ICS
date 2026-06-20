"""MQTT transport ports for VDA5050 messages."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable


MessageHandler = Callable[[str, str], None]


class InMemoryMqtt:
    """Synchronous MQTT-like transport for deterministic tests."""

    def __init__(self) -> None:
        self._handlers: dict[str, list[MessageHandler]] = defaultdict(list)

    def subscribe(self, topic: str, handler: MessageHandler) -> None:
        self._handlers[topic].append(handler)

    def publish(self, topic: str, payload: str) -> None:
        for handler in list(self._handlers[topic]):
            handler(topic, payload)

