from threading import Timer

import pytest

from ics_vda import mqtt as mqtt_module
from ics_vda.mqtt import PahoMqtt


class _FakeInfo:
    def __init__(self, rc: int, published: bool = True) -> None:
        self.rc = rc
        self.published = published
        self.waits = 0

    def wait_for_publish(self, timeout: float | None = None) -> None:
        self.waits += 1

    def is_published(self) -> bool:
        return self.published


class _FakeMessage:
    def __init__(self, topic: str, payload: bytes) -> None:
        self.topic = topic
        self.payload = payload


class _FakeClient:
    def __init__(
        self,
        publish_info: _FakeInfo | None = None,
        subscribe_rc: int | None = None,
        suback_reason_codes: list[int] | None = None,
    ) -> None:
        self.publish_info = publish_info or _FakeInfo(mqtt_module.mqtt.MQTT_ERR_SUCCESS)
        self.subscribe_rc = (
            mqtt_module.mqtt.MQTT_ERR_SUCCESS
            if subscribe_rc is None
            else subscribe_rc
        )
        self.on_message = None
        self.on_subscribe = None
        self.suback_reason_codes = suback_reason_codes or [0]
        self.subscriptions: list[tuple[str, int]] = []
        self.disconnects = 0
        self.loop_stops = 0

    def connect(self, host: str, port: int, keepalive: int) -> int:
        return mqtt_module.mqtt.MQTT_ERR_SUCCESS

    def loop_start(self) -> None:
        pass

    def disconnect(self) -> None:
        self.disconnects += 1

    def loop_stop(self) -> None:
        self.loop_stops += 1

    def subscribe(self, topic: str, qos: int = 0):
        self.subscriptions.append((topic, qos))
        mid = len(self.subscriptions)
        if self.subscribe_rc == mqtt_module.mqtt.MQTT_ERR_SUCCESS:
            Timer(
                0.001,
                lambda: self.on_subscribe(
                    self, None, mid, self.suback_reason_codes, None
                ),
            ).start()
        return self.subscribe_rc, mid

    def publish(self, topic: str, payload: str, qos: int = 0) -> _FakeInfo:
        return self.publish_info


def _transport(monkeypatch, fake_client: _FakeClient) -> PahoMqtt:
    monkeypatch.setattr(
        mqtt_module.mqtt,
        "Client",
        lambda *_args, **_kwargs: fake_client,
    )
    return PahoMqtt("test-client", publish_timeout=0.01, subscribe_timeout=0.1)


def test_publish_outside_callback_raises_when_publish_times_out(monkeypatch) -> None:
    info = _FakeInfo(mqtt_module.mqtt.MQTT_ERR_SUCCESS, published=False)
    transport = _transport(monkeypatch, _FakeClient(publish_info=info))

    with pytest.raises(TimeoutError, match="timed out"):
        transport.publish("vda5050/v3/ICS/robot-1/state", "{}")

    assert info.waits == 1


def test_publish_inside_callback_does_not_wait_on_network_loop(monkeypatch) -> None:
    info = _FakeInfo(mqtt_module.mqtt.MQTT_ERR_SUCCESS, published=False)
    transport = _transport(monkeypatch, _FakeClient(publish_info=info))
    transport._handlers["inbound"].append(
        lambda _topic, _body: transport.publish(
            "vda5050/v3/ICS/robot-1/state", "{}"
        )
    )

    transport._on_message(None, None, _FakeMessage("inbound", b"{}"))

    assert info.waits == 0


def test_subscribe_raises_and_rolls_back_handler_on_immediate_failure(
    monkeypatch,
) -> None:
    transport = _transport(
        monkeypatch,
        _FakeClient(subscribe_rc=mqtt_module.mqtt.MQTT_ERR_NO_CONN),
    )

    with pytest.raises(RuntimeError, match="subscribe failed"):
        transport.subscribe("vda5050/v3/ICS/robot-1/state", lambda *_: None)

    assert transport._handlers["vda5050/v3/ICS/robot-1/state"] == []


def test_subscribe_raises_and_rolls_back_handler_on_suback_rejection(
    monkeypatch,
) -> None:
    topic = "vda5050/v3/ICS/robot-1/state"
    transport = _transport(
        monkeypatch,
        _FakeClient(suback_reason_codes=[128]),
    )

    with pytest.raises(RuntimeError, match="rejected"):
        transport.subscribe(topic, lambda *_: None)

    assert transport._handlers[topic] == []


def test_disconnect_requests_disconnect_before_stopping_loop(monkeypatch) -> None:
    fake_client = _FakeClient()
    transport = _transport(monkeypatch, fake_client)

    transport.disconnect()

    assert (fake_client.disconnects, fake_client.loop_stops) == (1, 1)
