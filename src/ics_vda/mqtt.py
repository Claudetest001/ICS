"""MQTT transport ports for VDA5050 messages."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable

import paho.mqtt.client as mqtt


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


class PahoMqtt:
    """Paho MQTT transport implementation for a real broker."""

    def __init__(self, client_id: str) -> None:
        self._client = mqtt.Client(
            mqtt.CallbackAPIVersion.VERSION2,
            client_id=client_id,
        )
        self._handlers: dict[str, list[MessageHandler]] = defaultdict(list)
        self._client.on_message = self._on_message

    def connect(self, host: str, port: int) -> None:
        self._client.connect(host, port, keepalive=30)
        self._client.loop_start()

    def disconnect(self) -> None:
        self._client.loop_stop()
        self._client.disconnect()

    def subscribe(self, topic: str, handler: MessageHandler) -> None:
        self._handlers[topic].append(handler)
        self._client.subscribe(topic, qos=_qos(topic))

    def publish(self, topic: str, payload: str) -> None:
        info = self._client.publish(topic, payload, qos=_qos(topic))
        info.wait_for_publish(timeout=5)
        if info.rc != mqtt.MQTT_ERR_SUCCESS:
            raise RuntimeError(f"MQTT publish failed with rc={info.rc}")

    def _on_message(
        self,
        _client: mqtt.Client,
        _userdata: object,
        message: mqtt.MQTTMessage,
    ) -> None:
        payload = message.payload.decode("utf-8")
        for handler in list(self._handlers[message.topic]):
            handler(message.topic, payload)


def _qos(topic: str) -> int:
    return 1 if topic.endswith("/connection") else 0
