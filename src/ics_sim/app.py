"""Single virtual robot process for the VDA5050 PoC."""

from __future__ import annotations

import json
import logging
import os
from pathlib import Path
from threading import Event

from ics_sim.controller import RobotController
from ics_vda.mqtt import PahoMqtt
from ics_vda.schemas import SchemaRegistry, VdaValidationError
from ics_vda.topics import VdaTopic
from ics_vda.types import Pose2D, RobotIdentity


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger("ics_sim.app")
    identity = RobotIdentity(
        os.getenv("VDA_MANUFACTURER", "ICS"),
        os.getenv("VDA_SERIAL_NUMBER", "robot-1"),
    )
    schemas = SchemaRegistry(_default_schema_dir())
    controller = RobotController(identity, Pose2D(0.0, 0.0, 0.0))
    client = PahoMqtt(f"ics-sim-{identity.serial_number}")

    def on_order(_: str, body: str) -> None:
        try:
            order = json.loads(body)
            schemas.validate("order", order)
            controller.accept(order)
            controller.step()
            state = controller.state()
            schemas.validate("state", state)
            client.publish(VdaTopic(identity, "state").value, json.dumps(state))
        except (
            json.JSONDecodeError,
            OSError,
            RuntimeError,
            TypeError,
            ValueError,
            VdaValidationError,
        ):
            logger.exception("failed to process VDA order")

    client.connect(
        os.getenv("MQTT_HOST", "localhost"),
        int(os.getenv("MQTT_PORT", "1883")),
    )
    client.subscribe(VdaTopic(identity, "order").value, on_order)
    try:
        Event().wait()
    finally:
        client.disconnect()


def _default_schema_dir() -> Path:
    cwd_schema_dir = Path.cwd() / "schemas" / "vda5050" / "v3"
    if cwd_schema_dir.exists():
        return cwd_schema_dir
    return Path(__file__).parents[2] / "schemas" / "vda5050" / "v3"


if __name__ == "__main__":
    main()
