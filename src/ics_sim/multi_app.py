"""Multi-robot hotel fleet process for the VDA5050 PoC."""

from __future__ import annotations

import json
import logging
import os
from pathlib import Path
import time
from typing import Any, cast

from ics_sim.fleet import FleetSimulation
from ics_sim.scenario import default_hotel_scenario_dir, load_hotel_scenario
from ics_vda.mqtt import PahoMqtt
from ics_vda.schemas import SchemaRegistry, VdaValidationError
from ics_vda.topics import VdaTopic
from ics_vda.types import RobotIdentity


logger = logging.getLogger(__name__)


def publish_all_states(fleet: FleetSimulation, client: PahoMqtt) -> None:
    """Publish the current VDA state for every robot in the fleet."""
    for state in fleet.states():
        identity = RobotIdentity(state["manufacturer"], state["serialNumber"])
        client.publish(VdaTopic(identity, "state").value, json.dumps(state))


def subscribe_robot_orders(
    fleet: FleetSimulation,
    client: PahoMqtt,
    schemas: SchemaRegistry,
) -> None:
    """Subscribe each hotel robot to its VDA order topic."""
    for robot in fleet.robots():
        identity = robot.identity

        def on_order(
            _: str,
            body: str,
            robot_identity: RobotIdentity = identity,
        ) -> None:
            try:
                order = json.loads(body)
                schemas.validate("order", order)
                fleet.accept_order(robot_identity, cast(dict[str, Any], order))
            except (
                json.JSONDecodeError,
                OSError,
                RuntimeError,
                TypeError,
                ValueError,
                VdaValidationError,
            ):
                logger.exception(
                    "failed to process VDA order for %s/%s",
                    robot_identity.manufacturer,
                    robot_identity.serial_number,
                )

        client.subscribe(VdaTopic(identity, "order").value, on_order)


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    scenario_dir = os.getenv("ICS_HOTEL_SCENARIO_DIR")
    scenario = load_hotel_scenario(scenario_dir or default_hotel_scenario_dir())
    fleet = FleetSimulation(scenario)
    schemas = SchemaRegistry(_default_schema_dir())
    client = PahoMqtt("ics-hotel-fleet-sim")
    tick_seconds = float(os.getenv("ICS_SIM_TICK_SECONDS", "0.5"))

    client.connect(
        os.getenv("MQTT_HOST", "localhost"),
        int(os.getenv("MQTT_PORT", "1883")),
    )
    try:
        subscribe_robot_orders(fleet, client, schemas)
        while True:
            fleet.tick()
            publish_all_states(fleet, client)
            time.sleep(tick_seconds)
    finally:
        client.disconnect()


def _default_schema_dir() -> Path:
    cwd_schema_dir = Path.cwd() / "schemas" / "vda5050" / "v3"
    if cwd_schema_dir.exists():
        return cwd_schema_dir
    return Path(__file__).parents[2] / "schemas" / "vda5050" / "v3"


if __name__ == "__main__":
    main()
