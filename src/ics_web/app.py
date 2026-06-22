"""Small HTTP dashboard for the VDA5050 simulation PoC."""

from __future__ import annotations

import json
import logging
import os
from copy import deepcopy
from datetime import UTC, datetime
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from ics_vda.bridge import VdaBridge
from ics_vda.mqtt import PahoMqtt
from ics_vda.topics import VdaTopic
from ics_vda.types import NavigationCommand, Pose2D, RobotIdentity


class DashboardState:
    """Thread-light in-memory view of latest robot states."""

    def __init__(self) -> None:
        self._states: dict[str, dict[str, Any]] = {}

    def update(self, state: dict[str, Any]) -> None:
        key = f"{state['manufacturer']}/{state['serialNumber']}"
        self._states[key] = deepcopy(state)

    def robots(self) -> list[dict[str, Any]]:
        result = []
        for identity, state in sorted(self._states.items()):
            result.append(
                {
                    "identity": identity,
                    "manufacturer": state["manufacturer"],
                    "serialNumber": state["serialNumber"],
                    "orderId": state["orderId"],
                    "lastNodeId": state["lastNodeId"],
                    "position": deepcopy(state["mobileRobotPosition"]),
                    "nodeStates": deepcopy(state["nodeStates"]),
                    "edgeStates": deepcopy(state["edgeStates"]),
                }
            )
        return result


def render_index() -> str:
    return """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>ICS AMR Dashboard</title>
  <style>
    body { margin: 0; font-family: Segoe UI, Arial, sans-serif; background: #0f172a; color: #e2e8f0; }
    header { padding: 18px 24px; background: #111827; border-bottom: 1px solid #334155; }
    main { display: grid; grid-template-columns: 1.4fr 1fr; gap: 18px; padding: 18px; }
    .card { background: #172033; border: 1px solid #334155; border-radius: 14px; padding: 16px; box-shadow: 0 12px 36px #0004; }
    button { background: #38bdf8; border: 0; border-radius: 10px; padding: 10px 14px; font-weight: 700; cursor: pointer; }
    svg { width: 100%; height: 520px; background: #0b1120; border-radius: 12px; border: 1px solid #334155; }
    .grid { stroke: #1e293b; stroke-width: 1; }
    .robot-marker { fill: #22c55e; stroke: white; stroke-width: 2; }
    .robot-label { fill: #e2e8f0; font-size: 14px; }
    pre { white-space: pre-wrap; background: #0b1120; padding: 12px; border-radius: 10px; overflow: auto; }
    .muted { color: #94a3b8; }
  </style>
</head>
<body>
  <header>
    <h1>ICS Heterogeneous AMR Control</h1>
    <div class="muted">VDA5050 MQTT state dashboard + Gazebo PoC companion</div>
  </header>
  <main>
    <section class="card">
      <h2>Warehouse Map</h2>
      <svg id="map" viewBox="-60 -60 620 520" role="img" aria-label="robot map">
        <g id="grid"></g>
        <rect x="0" y="0" width="500" height="400" fill="none" stroke="#64748b" stroke-width="4" />
        <g id="robots"></g>
      </svg>
    </section>
    <section class="card">
      <h2>Controls</h2>
      <p class="muted">Send a demo VDA order to the passenger robot and watch state return through MQTT.</p>
      <button onclick="sendDemoOrder()">Send Demo Navigation</button>
      <h2>Latest Robot State</h2>
      <pre id="state">Waiting for MQTT state...</pre>
    </section>
  </main>
  <script>
    const grid = document.getElementById('grid');
    for (let x = 0; x <= 500; x += 50) {
      grid.innerHTML += `<line class="grid" x1="${x}" y1="0" x2="${x}" y2="400" />`;
    }
    for (let y = 0; y <= 400; y += 50) {
      grid.innerHTML += `<line class="grid" x1="0" y1="${y}" x2="500" y2="${y}" />`;
    }

    function mapX(x) { return x * 80 + 60; }
    function mapY(y) { return 340 - y * 80; }

    async function refresh() {
      const robots = await fetch('/api/robots').then(r => r.json());
      document.getElementById('state').textContent = JSON.stringify(robots, null, 2);
      const layer = document.getElementById('robots');
      layer.innerHTML = '';
      for (const robot of robots) {
        const p = robot.position;
        const x = mapX(p.x);
        const y = mapY(p.y);
        layer.innerHTML += `
          <g transform="translate(${x} ${y}) rotate(${p.theta * 57.2958})">
            <circle class="robot-marker" r="18"></circle>
            <path d="M 0 -22 L 8 -6 L -8 -6 Z" fill="#fbbf24"></path>
          </g>
          <text class="robot-label" x="${x + 24}" y="${y + 5}">${robot.identity} / ${robot.lastNodeId || 'idle'}</text>`;
      }
    }

    async function sendDemoOrder() {
      await fetch('/api/demo/navigate', {method: 'POST'});
      setTimeout(refresh, 300);
    }

    setInterval(refresh, 1000);
    refresh();
  </script>
</body>
</html>
"""


class DashboardServer:
    def __init__(
        self,
        mqtt_host: str,
        mqtt_port: int,
        identity: RobotIdentity,
    ) -> None:
        self.state = DashboardState()
        self.identity = identity
        self.mqtt = PahoMqtt("ics-web-dashboard")
        self.bridge = VdaBridge(self.mqtt)
        self.mqtt.connect(mqtt_host, mqtt_port)
        self.bridge.register(identity)
        self.mqtt.subscribe(VdaTopic(identity, "state").value, self._on_state)

    def _on_state(self, _: str, body: str) -> None:
        self.state.update(json.loads(body))

    def navigate_demo(self) -> None:
        self.bridge.navigate(
            self.identity,
            NavigationCommand(
                task_id=f"web-demo-{int(datetime.now(UTC).timestamp())}",
                fleet="passenger",
                robot=self.identity.serial_number,
                map_id="L1",
                start=Pose2D(0.0, 0.0, 0.0),
                goal=Pose2D(2.0, 1.0, 0.0),
            ),
        )

    def close(self) -> None:
        self.mqtt.disconnect()


def handler_factory(server: DashboardServer):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            if self.path == "/" or self.path == "/index.html":
                self._send(HTTPStatus.OK, render_index(), "text/html; charset=utf-8")
                return
            if self.path == "/api/robots":
                self._send_json(HTTPStatus.OK, server.state.robots())
                return
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "not found"})

        def do_POST(self) -> None:
            if self.path == "/api/demo/navigate":
                server.navigate_demo()
                self._send_json(HTTPStatus.ACCEPTED, {"status": "sent"})
                return
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "not found"})

        def log_message(self, format: str, *args: object) -> None:
            logging.getLogger("ics_web.app").info(format, *args)

        def _send_json(self, status: HTTPStatus, payload: object) -> None:
            self._send(status, json.dumps(payload).encode("utf-8"), "application/json")

        def _send(self, status: HTTPStatus, body: str | bytes, content_type: str) -> None:
            data = body.encode("utf-8") if isinstance(body, str) else body
            self.send_response(status)
            self.send_header("content-type", content_type)
            self.send_header("content-length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    return Handler


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    identity = RobotIdentity(
        os.getenv("VDA_MANUFACTURER", "ICS"),
        os.getenv("VDA_SERIAL_NUMBER", "robot-1"),
    )
    dashboard = DashboardServer(
        os.getenv("MQTT_HOST", "localhost"),
        int(os.getenv("MQTT_PORT", "1883")),
        identity,
    )
    httpd = ThreadingHTTPServer(
        ("0.0.0.0", int(os.getenv("ICS_WEB_PORT", "8000"))),
        handler_factory(dashboard),
    )
    try:
        httpd.serve_forever()
    finally:
        dashboard.close()


if __name__ == "__main__":
    main()

