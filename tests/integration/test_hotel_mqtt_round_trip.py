import json
import socket
import time
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import pytest

from ics_sim.fleet import FleetSimulation
from ics_sim.multi_app import publish_all_states, subscribe_robot_orders
from ics_sim.scenario import load_hotel_scenario
from ics_vda.correlation import CorrelationRepository
from ics_vda.mqtt import PahoMqtt
from ics_vda.orders import OrderFactory
from ics_vda.schemas import SchemaRegistry
from ics_vda.topics import VdaTopic
from ics_vda.types import NavigationCommand, Pose2D, RobotIdentity


ROOT = Path(__file__).parents[2]
SCHEMA_DIR = ROOT / "schemas" / "vda5050" / "v3"


def _broker_available(host: str = "localhost", port: int = 1883) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as client:
        client.settimeout(0.2)
        return client.connect_ex((host, port)) == 0


@pytest.mark.mqtt
def test_hotel_fleet_publishes_five_robot_states_through_mqtt() -> None:
    if not _broker_available():
        pytest.skip("MQTT broker is not running on localhost:1883")

    scenario = load_hotel_scenario(ROOT / "sim" / "hotel")
    fleet = FleetSimulation(scenario)
    suffix = uuid4().hex
    publisher = PahoMqtt(f"hotel-fleet-test-publisher-{suffix}")
    observer = PahoMqtt(f"hotel-fleet-test-observer-{suffix}")
    received: dict[str, dict] = {}

    observer.connect("localhost", 1883)
    for robot in scenario.robots:
        observer.subscribe(
            VdaTopic(robot.identity, "state").value,
            lambda topic, body: received.__setitem__(topic, json.loads(body)),
        )
    publisher.connect("localhost", 1883)

    try:
        publish_all_states(fleet, publisher)
        deadline = time.monotonic() + 5
        while len(received) < 5 and time.monotonic() < deadline:
            time.sleep(0.05)
    finally:
        publisher.disconnect()
        observer.disconnect()

    assert len(received) == 5
    assert {state["serialNumber"] for state in received.values()} == {
        "passenger-01",
        "passenger-02",
        "parts-01",
        "parts-02",
        "cleaner-01",
    }


@pytest.mark.mqtt
def test_hotel_fleet_accepts_robot_order_through_mqtt() -> None:
    if not _broker_available():
        pytest.skip("MQTT broker is not running on localhost:1883")

    scenario = load_hotel_scenario(ROOT / "sim" / "hotel")
    fleet = FleetSimulation(scenario)
    identity = RobotIdentity("ICS", "parts-01")
    suffix = uuid4().hex
    orders = PahoMqtt(f"hotel-fleet-test-orders-{suffix}")
    publisher = PahoMqtt(f"hotel-fleet-test-order-publisher-{suffix}")

    orders.connect("localhost", 1883)
    subscribe_robot_orders(fleet, orders, SchemaRegistry(SCHEMA_DIR))
    publisher.connect("localhost", 1883)

    try:
        publisher.publish(
            VdaTopic(identity, "order").value,
            json.dumps(_order(identity)),
        )
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            state = fleet.robot_state(identity)
            if state["orderId"] == "order-1" and state["nodeStates"]:
                break
            time.sleep(0.05)
    finally:
        publisher.disconnect()
        orders.disconnect()

    state = fleet.robot_state(identity)
    assert state["orderId"] == "order-1"
    assert state["nodeStates"][-1]["nodeId"] == "goal"


def _order(identity: RobotIdentity) -> dict:
    factory = OrderFactory(
        CorrelationRepository(uuid_factory=lambda: "order-1"),
        clock=lambda: datetime(2026, 6, 24, tzinfo=UTC),
    )
    return factory.build(
        identity,
        NavigationCommand(
            "task-1",
            "hotel-fleet",
            identity.serial_number,
            "hotel_l1",
            Pose2D(13.0, 1.0, 0.0),
            Pose2D(5.0, 2.0, 0.0),
        ),
    )
