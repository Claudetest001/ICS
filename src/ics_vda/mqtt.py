"""MQTT transport ports for VDA5050 messages."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass
from threading import Event, local

import paho.mqtt.client as mqtt


MessageHandler = Callable[[str, str], None]


@dataclass(slots=True)
class _SubscriptionAck:
    event: Event
    accepted: bool = False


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

    def __init__(
        self,
        client_id: str,
        publish_timeout: float = 5.0,
        subscribe_timeout: float = 5.0,
    ) -> None:
        self._client = mqtt.Client(
            mqtt.CallbackAPIVersion.VERSION2,
            client_id=client_id,
        )
        self._handlers: dict[str, list[MessageHandler]] = defaultdict(list)
        self._subscription_acks: dict[int, _SubscriptionAck] = {}
        self._callback_context = local()
        self._publish_timeout = publish_timeout
        self._subscribe_timeout = subscribe_timeout
        self._client.on_message = self._on_message
        self._client.on_subscribe = self._on_subscribe

    def connect(self, host: str, port: int) -> None:
        self._client.connect(host, port, keepalive=30)
        self._client.loop_start()

    def disconnect(self) -> None:
        self._client.disconnect()
        self._client.loop_stop()

    def subscribe(self, topic: str, handler: MessageHandler) -> None:
        self._handlers[topic].append(handler)
        result, mid = self._client.subscribe(topic, qos=_qos(topic))
        if result != mqtt.MQTT_ERR_SUCCESS or mid is None:
            self._handlers[topic].remove(handler)
            raise RuntimeError(f"MQTT subscribe failed with rc={result}")

        ack = _SubscriptionAck(Event())
        self._subscription_acks[mid] = ack
        if not ack.event.wait(timeout=self._subscribe_timeout):
            self._subscription_acks.pop(mid, None)
            self._handlers[topic].remove(handler)
            raise TimeoutError(f"MQTT subscribe timed out for {topic}")
        if not ack.accepted:
            self._handlers[topic].remove(handler)
            raise RuntimeError(f"MQTT subscribe rejected for {topic}")

    def publish(self, topic: str, payload: str) -> None:
        info = self._client.publish(topic, payload, qos=_qos(topic))
        if info.rc != mqtt.MQTT_ERR_SUCCESS:
            raise RuntimeError(f"MQTT publish failed with rc={info.rc}")
        if getattr(self._callback_context, "active", False):
            return
        info.wait_for_publish(timeout=self._publish_timeout)
        if not info.is_published():
            raise TimeoutError(f"MQTT publish timed out for {topic}")

    def _on_message(
        self,
        _client: mqtt.Client,
        _userdata: object,
        message: mqtt.MQTTMessage,
    ) -> None:
        payload = message.payload.decode("utf-8")
        self._callback_context.active = True
        try:
            for handler in list(self._handlers[message.topic]):
                handler(message.topic, payload)
        finally:
            self._callback_context.active = False

    def _on_subscribe(
        self,
        _client: mqtt.Client,
        _userdata: object,
        mid: int,
        reason_codes: object,
        _properties: object,
    ) -> None:
        ack = self._subscription_acks.pop(mid, None)
        if ack is not None:
            ack.accepted = _suback_accepted(reason_codes)
            ack.event.set()


def _qos(topic: str) -> int:
    return 1 if topic.endswith("/connection") else 0


def _suback_accepted(reason_codes: object) -> bool:
    if reason_codes is None:
        return True
    if not isinstance(reason_codes, (list, tuple)):
        reason_codes = [reason_codes]

    for reason_code in reason_codes:
        is_failure = getattr(reason_code, "is_failure", None)
        if isinstance(is_failure, bool):
            if is_failure:
                return False
            continue
        try:
            if int(reason_code) >= 128:
                return False
        except (TypeError, ValueError):
            if "error" in str(reason_code).lower():
                return False
    return True
