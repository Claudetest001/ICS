# Hotel Simulation React UI Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a Docker-runnable hotel-style simulation with five VDA5050 robots, Gazebo hotel world assets, a Python API, and a React operations UI.

**Architecture:** Keep the current VDA5050/MQTT core as the protocol boundary. Add a scenario loader and multi-robot fleet simulator that publish live state, an API service that aggregates MQTT state and emits navigation orders, a React UI that polls the API, and Docker Compose services for `mqtt`, `fleet-sim`, `api`, `web`, `gazebo`, and `gazebo-gui`.

**Tech Stack:** Python 3.12, stdlib HTTP server, Paho MQTT, JSON schema validation, Mosquitto, React, TypeScript, Vite, Nginx, Docker Compose, Gazebo Harmonic.

---

## File Structure

Create or modify these files:

- Create `sim/hotel/hotel_scenario.json`: five robot identities, types, initial poses, speeds, colors, charger nodes, and patrol route names.
- Create `sim/hotel/routes.json`: named nodes, route sequences, and allowed destination node IDs for `hotel_l1`.
- Create `sim/hotel/map.json`: UI geometry for rooms, corridors, chargers, service area, elevator visual marker, and semantic zones.
- Create `src/ics_sim/scenario.py`: load and validate the hotel scenario, route graph, and map geometry.
- Create `src/ics_sim/fleet.py`: deterministic multi-robot kinematic simulation.
- Create `src/ics_sim/multi_app.py`: MQTT process for five simulated robots.
- Create `src/ics_web/state.py`: shared in-memory robot state store.
- Create `src/ics_web/api.py`: REST API for health, map, robot summaries, and navigation.
- Create `tests/unit/test_hotel_scenario.py`: scenario loader tests.
- Create `tests/unit/test_fleet_simulation.py`: multi-robot motion/state tests.
- Create `tests/unit/test_api_service.py`: API route and validation tests.
- Modify `tests/unit/test_gazebo_assets.py`: add hotel SDF checks.
- Create `tests/integration/test_hotel_mqtt_round_trip.py`: five-robot MQTT smoke test.
- Create `sim/gazebo/worlds/ics_hotel.sdf`: hotel-style Gazebo world with five robot models.
- Create `web/package.json`: React/Vite project metadata.
- Create `web/package-lock.json`: generated lockfile from `npm install`.
- Create `web/index.html`: React entry HTML.
- Create `web/vite.config.ts`: Vite build config.
- Create `web/tsconfig.json`: TypeScript config.
- Create `web/src/App.tsx`: main operations UI.
- Create `web/src/api.ts`: API client.
- Create `web/src/types.ts`: shared UI types.
- Create `web/src/components/HotelMap.tsx`: SVG map and robot markers.
- Create `web/src/components/RobotPanel.tsx`: selected robot details.
- Create `web/src/components/TaskControls.tsx`: navigation/patrol controls.
- Create `web/src/styles.css`: UI styling.
- Create `docker/react/Dockerfile`: build React and serve via Nginx.
- Modify `docker/python/Dockerfile`: copy `sim/hotel` and keep package install working.
- Modify `docker/gazebo/Dockerfile`: ensure `sim/gazebo/worlds/ics_hotel.sdf` is copied.
- Modify `docker-compose.yml`: add `fleet-sim`, `api`, `web`, and switch Gazebo services to the hotel world.
- Modify `README.md`: add hotel PoC architecture and WSL2 run commands.

---

### Task 1: Hotel Scenario Assets and Loader

**Files:**
- Create: `sim/hotel/hotel_scenario.json`
- Create: `sim/hotel/routes.json`
- Create: `sim/hotel/map.json`
- Create: `src/ics_sim/scenario.py`
- Test: `tests/unit/test_hotel_scenario.py`

- [ ] **Step 1: Write the failing scenario loader tests**

Create `tests/unit/test_hotel_scenario.py`:

```python
from pathlib import Path

import pytest

from ics_sim.scenario import ScenarioError, load_hotel_scenario


ROOT = Path(__file__).parents[2]


def test_load_hotel_scenario_returns_five_unique_robots() -> None:
    scenario = load_hotel_scenario(ROOT / "sim" / "hotel")

    serials = [robot.identity.serial_number for robot in scenario.robots]

    assert serials == [
        "passenger-01",
        "passenger-02",
        "parts-01",
        "parts-02",
        "cleaner-01",
    ]
    assert len(set(serials)) == 5
    assert {robot.robot_type for robot in scenario.robots} == {
        "passenger",
        "parts",
        "cleaner",
    }
    assert scenario.map_id == "hotel_l1"
    assert "lobby" in scenario.routes.nodes
    assert "front-desk" in scenario.routes.nodes
    assert "chargers" in scenario.map_geometry["zones"]


def test_load_hotel_scenario_rejects_duplicate_serials(tmp_path: Path) -> None:
    scenario_dir = tmp_path
    (scenario_dir / "hotel_scenario.json").write_text(
        """
        {
          "mapId": "hotel_l1",
          "robots": [
            {
              "manufacturer": "ICS",
              "serialNumber": "dup-01",
              "type": "passenger",
              "initialPose": {"x": 1.0, "y": 1.0, "theta": 0.0},
              "speed": 0.5,
              "color": "#2563eb",
              "charger": "charger-a",
              "patrolRoute": "passenger-loop"
            },
            {
              "manufacturer": "ICS",
              "serialNumber": "dup-01",
              "type": "parts",
              "initialPose": {"x": 2.0, "y": 1.0, "theta": 0.0},
              "speed": 0.4,
              "color": "#f59e0b",
              "charger": "charger-b",
              "patrolRoute": "parts-loop"
            }
          ]
        }
        """,
        encoding="utf-8",
    )
    (scenario_dir / "routes.json").write_text(
        '{"nodes": {}, "routes": {}, "destinations": []}',
        encoding="utf-8",
    )
    (scenario_dir / "map.json").write_text(
        '{"width": 1, "height": 1, "zones": {}}',
        encoding="utf-8",
    )

    with pytest.raises(ScenarioError, match="duplicate robot serialNumber"):
        load_hotel_scenario(scenario_dir)
```

- [ ] **Step 2: Run the tests and verify they fail because the loader does not exist**

Run:

```bash
python -m pytest tests/unit/test_hotel_scenario.py -q
```

Expected: FAIL with `ModuleNotFoundError: No module named 'ics_sim.scenario'`.

- [ ] **Step 3: Add hotel scenario JSON assets**

Create `sim/hotel/routes.json`:

```json
{
  "nodes": {
    "lobby": {"x": 2.0, "y": 2.0, "theta": 0.0},
    "front-desk": {"x": 5.0, "y": 2.0, "theta": 0.0},
    "east-corridor": {"x": 8.0, "y": 2.0, "theta": 0.0},
    "room-101": {"x": 10.0, "y": 4.0, "theta": 1.57},
    "room-102": {"x": 13.0, "y": 4.0, "theta": 1.57},
    "service": {"x": 13.0, "y": 1.0, "theta": 0.0},
    "elevator": {"x": 5.0, "y": 6.0, "theta": 1.57},
    "clean-zone": {"x": 8.0, "y": 6.0, "theta": 3.14},
    "charger-a": {"x": 1.0, "y": 1.0, "theta": 0.0},
    "charger-b": {"x": 1.0, "y": 1.8, "theta": 0.0},
    "charger-c": {"x": 1.0, "y": 2.6, "theta": 0.0}
  },
  "routes": {
    "passenger-loop": ["lobby", "front-desk", "elevator", "room-101", "lobby"],
    "parts-loop": ["service", "front-desk", "room-102", "service"],
    "cleaner-loop": ["clean-zone", "east-corridor", "lobby", "clean-zone"]
  },
  "destinations": [
    "lobby",
    "front-desk",
    "east-corridor",
    "room-101",
    "room-102",
    "service",
    "elevator",
    "clean-zone"
  ]
}
```

Create `sim/hotel/hotel_scenario.json`:

```json
{
  "mapId": "hotel_l1",
  "robots": [
    {
      "manufacturer": "ICS",
      "serialNumber": "passenger-01",
      "type": "passenger",
      "initialPose": {"x": 2.0, "y": 2.0, "theta": 0.0},
      "speed": 0.6,
      "color": "#2563eb",
      "charger": "charger-a",
      "patrolRoute": "passenger-loop"
    },
    {
      "manufacturer": "ICS",
      "serialNumber": "passenger-02",
      "type": "passenger",
      "initialPose": {"x": 5.0, "y": 2.0, "theta": 0.0},
      "speed": 0.6,
      "color": "#60a5fa",
      "charger": "charger-b",
      "patrolRoute": "passenger-loop"
    },
    {
      "manufacturer": "ICS",
      "serialNumber": "parts-01",
      "type": "parts",
      "initialPose": {"x": 13.0, "y": 1.0, "theta": 0.0},
      "speed": 0.45,
      "color": "#f59e0b",
      "charger": "charger-c",
      "patrolRoute": "parts-loop"
    },
    {
      "manufacturer": "ICS",
      "serialNumber": "parts-02",
      "type": "parts",
      "initialPose": {"x": 8.0, "y": 2.0, "theta": 0.0},
      "speed": 0.45,
      "color": "#fbbf24",
      "charger": "charger-c",
      "patrolRoute": "parts-loop"
    },
    {
      "manufacturer": "ICS",
      "serialNumber": "cleaner-01",
      "type": "cleaner",
      "initialPose": {"x": 8.0, "y": 6.0, "theta": 3.14},
      "speed": 0.35,
      "color": "#22c55e",
      "charger": "charger-b",
      "patrolRoute": "cleaner-loop"
    }
  ]
}
```

Create `sim/hotel/map.json`:

```json
{
  "mapId": "hotel_l1",
  "width": 15,
  "height": 8,
  "zones": {
    "lobby": {"x": 1, "y": 1, "width": 5, "height": 3, "label": "Lobby"},
    "corridor": {"x": 5, "y": 1, "width": 9, "height": 2, "label": "Main Corridor"},
    "rooms": {"x": 9, "y": 3, "width": 5, "height": 4, "label": "Guest Rooms"},
    "service": {"x": 12, "y": 0.5, "width": 2, "height": 1.5, "label": "Service"},
    "elevator": {"x": 4.5, "y": 5.2, "width": 1.2, "height": 1.2, "label": "Elevator"},
    "chargers": {"x": 0.5, "y": 0.6, "width": 1.0, "height": 2.8, "label": "Chargers"}
  }
}
```

- [ ] **Step 4: Implement the minimal scenario loader**

Create `src/ics_sim/scenario.py`:

```python
"""Hotel scenario loading for the multi-robot simulation."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ics_vda.types import Pose2D, RobotIdentity


class ScenarioError(ValueError):
    """Raised when the hotel scenario assets are invalid."""


@dataclass(frozen=True)
class ScenarioRobot:
    identity: RobotIdentity
    robot_type: str
    initial_pose: Pose2D
    speed: float
    color: str
    charger: str
    patrol_route: str


@dataclass(frozen=True)
class RouteGraph:
    nodes: dict[str, Pose2D]
    routes: dict[str, list[str]]
    destinations: list[str]


@dataclass(frozen=True)
class HotelScenario:
    map_id: str
    robots: list[ScenarioRobot]
    routes: RouteGraph
    map_geometry: dict[str, Any]


def load_hotel_scenario(base_dir: Path | str) -> HotelScenario:
    root = Path(base_dir)
    scenario = _read_json(root / "hotel_scenario.json")
    routes = _read_json(root / "routes.json")
    map_geometry = _read_json(root / "map.json")

    map_id = _required_string(scenario, "mapId", "hotel_scenario")
    robots = [_load_robot(item, index) for index, item in enumerate(_required_list(scenario, "robots", "hotel_scenario"))]
    serials = [robot.identity.serial_number for robot in robots]
    if len(serials) != len(set(serials)):
        raise ScenarioError("duplicate robot serialNumber")

    route_graph = RouteGraph(
        nodes={
            name: _pose(value, f"routes.nodes.{name}")
            for name, value in _required_dict(routes, "nodes", "routes").items()
        },
        routes={
            name: [_as_string(node, f"routes.routes.{name}") for node in value]
            for name, value in _required_dict(routes, "routes", "routes").items()
        },
        destinations=[
            _as_string(value, "routes.destinations")
            for value in _required_list(routes, "destinations", "routes")
        ],
    )
    for robot in robots:
        if robot.patrol_route not in route_graph.routes:
            raise ScenarioError(f"unknown patrolRoute {robot.patrol_route}")
    for destination in route_graph.destinations:
        if destination not in route_graph.nodes:
            raise ScenarioError(f"unknown destination node {destination}")

    return HotelScenario(map_id, robots, route_graph, map_geometry)


def default_hotel_scenario_dir() -> Path:
    cwd_dir = Path.cwd() / "sim" / "hotel"
    if cwd_dir.exists():
        return cwd_dir
    return Path(__file__).parents[2] / "sim" / "hotel"


def _load_robot(value: Any, index: int) -> ScenarioRobot:
    context = f"robots[{index}]"
    if not isinstance(value, dict):
        raise ScenarioError(f"{context} must be an object")
    return ScenarioRobot(
        identity=RobotIdentity(
            _required_string(value, "manufacturer", context),
            _required_string(value, "serialNumber", context),
        ),
        robot_type=_required_string(value, "type", context),
        initial_pose=_pose(_required_dict(value, "initialPose", context), f"{context}.initialPose"),
        speed=float(_required_number(value, "speed", context)),
        color=_required_string(value, "color", context),
        charger=_required_string(value, "charger", context),
        patrol_route=_required_string(value, "patrolRoute", context),
    )


def _read_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as error:
        raise ScenarioError(f"missing scenario file {path}") from error
    except json.JSONDecodeError as error:
        raise ScenarioError(f"invalid JSON in {path}") from error
    if not isinstance(value, dict):
        raise ScenarioError(f"{path} must contain a JSON object")
    return value


def _pose(value: dict[str, Any], context: str) -> Pose2D:
    return Pose2D(
        _required_number(value, "x", context),
        _required_number(value, "y", context),
        _required_number(value, "theta", context),
    )


def _required_dict(value: dict[str, Any], key: str, context: str) -> dict[str, Any]:
    result = value.get(key)
    if not isinstance(result, dict):
        raise ScenarioError(f"{context}.{key} must be an object")
    return result


def _required_list(value: dict[str, Any], key: str, context: str) -> list[Any]:
    result = value.get(key)
    if not isinstance(result, list):
        raise ScenarioError(f"{context}.{key} must be an array")
    return result


def _required_string(value: dict[str, Any], key: str, context: str) -> str:
    result = value.get(key)
    return _as_string(result, f"{context}.{key}")


def _as_string(value: Any, context: str) -> str:
    if not isinstance(value, str) or value == "":
        raise ScenarioError(f"{context} must be a non-empty string")
    return value


def _required_number(value: dict[str, Any], key: str, context: str) -> float:
    result = value.get(key)
    if isinstance(result, bool) or not isinstance(result, (int, float)):
        raise ScenarioError(f"{context}.{key} must be a number")
    return float(result)
```

- [ ] **Step 5: Run the scenario tests and commit**

Run:

```bash
python -m pytest tests/unit/test_hotel_scenario.py -q
```

Expected: PASS.

Commit:

```bash
git add sim/hotel src/ics_sim/scenario.py tests/unit/test_hotel_scenario.py
git commit -m "feat: add hotel scenario assets"
```

---

### Task 2: Deterministic Multi-Robot Fleet Simulation

**Files:**
- Create: `src/ics_sim/fleet.py`
- Test: `tests/unit/test_fleet_simulation.py`

- [ ] **Step 1: Write failing fleet simulation tests**

Create `tests/unit/test_fleet_simulation.py`:

```python
from pathlib import Path

from ics_sim.fleet import FleetSimulation
from ics_sim.scenario import load_hotel_scenario
from ics_vda.types import Pose2D, RobotIdentity


ROOT = Path(__file__).parents[2]


def test_fleet_simulation_builds_one_robot_per_scenario_robot() -> None:
    scenario = load_hotel_scenario(ROOT / "sim" / "hotel")
    fleet = FleetSimulation(scenario)

    assert sorted(robot.identity.serial_number for robot in fleet.robots()) == [
        "cleaner-01",
        "parts-01",
        "parts-02",
        "passenger-01",
        "passenger-02",
    ]


def test_fleet_simulation_moves_selected_robot_toward_destination() -> None:
    scenario = load_hotel_scenario(ROOT / "sim" / "hotel")
    fleet = FleetSimulation(scenario)
    identity = RobotIdentity("ICS", "passenger-01")

    before = fleet.robot_state(identity)["mobileRobotPosition"]
    fleet.navigate(identity, "room-101")
    for _ in range(20):
        fleet.tick()
    after = fleet.robot_state(identity)["mobileRobotPosition"]

    assert after["x"] > before["x"]
    assert after["y"] >= before["y"]
    assert fleet.robot_state(identity)["serialNumber"] == "passenger-01"


def test_fleet_simulation_accepts_vda_order_for_matching_robot() -> None:
    scenario = load_hotel_scenario(ROOT / "sim" / "hotel")
    fleet = FleetSimulation(scenario)
    identity = RobotIdentity("ICS", "parts-01")

    fleet.accept_order(
        identity,
        {
            "orderId": "order-1",
            "orderUpdateId": 0,
            "nodes": [
                {
                    "nodeId": "start",
                    "sequenceId": 0,
                    "released": True,
                    "nodePosition": {
                        "x": 13.0,
                        "y": 1.0,
                        "theta": 0.0,
                        "mapId": "hotel_l1",
                    },
                    "actions": [],
                },
                {
                    "nodeId": "goal",
                    "sequenceId": 2,
                    "released": True,
                    "nodePosition": {
                        "x": 5.0,
                        "y": 2.0,
                        "theta": 0.0,
                        "mapId": "hotel_l1",
                    },
                    "actions": [],
                },
            ],
            "edges": [
                {
                    "edgeId": "start-goal",
                    "sequenceId": 1,
                    "released": True,
                    "actions": [],
                }
            ],
        },
    )
    fleet.tick()

    state = fleet.robot_state(identity)
    assert state["orderId"] == "order-1"
    assert state["serialNumber"] == "parts-01"
```

- [ ] **Step 2: Run the tests and verify they fail because `ics_sim.fleet` does not exist**

Run:

```bash
python -m pytest tests/unit/test_fleet_simulation.py -q
```

Expected: FAIL with `ModuleNotFoundError: No module named 'ics_sim.fleet'`.

- [ ] **Step 3: Implement minimal deterministic fleet simulation**

Create `src/ics_sim/fleet.py`:

```python
"""Deterministic multi-robot simulation for the hotel PoC."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from math import atan2, cos, hypot, sin
from typing import Any

from ics_sim.controller import RobotController
from ics_sim.scenario import HotelScenario, ScenarioRobot
from ics_vda.types import Pose2D, RobotIdentity


@dataclass
class SimulatedRobot:
    config: ScenarioRobot
    controller: RobotController
    target: Pose2D | None = None
    target_node_id: str = ""
    active_order_id: str = ""
    active_order_update_id: int = 0

    @property
    def identity(self) -> RobotIdentity:
        return self.config.identity


class FleetSimulation:
    """Small kinematic simulation of all hotel robots."""

    def __init__(self, scenario: HotelScenario) -> None:
        self._scenario = scenario
        self._robots = {
            robot.identity: SimulatedRobot(
                config=robot,
                controller=RobotController(
                    robot.identity,
                    robot.initial_pose,
                    map_id=scenario.map_id,
                ),
            )
            for robot in scenario.robots
        }

    def robots(self) -> list[SimulatedRobot]:
        return list(self._robots.values())

    def robot_state(self, identity: RobotIdentity) -> dict[str, Any]:
        robot = self._robot(identity)
        state = robot.controller.state()
        state["information"].append(
            {
                "infoType": "robotType",
                "infoLevel": "INFO",
                "infoReferences": [
                    {"referenceKey": "type", "referenceValue": robot.config.robot_type},
                    {"referenceKey": "color", "referenceValue": robot.config.color},
                ],
                "description": f"{robot.config.robot_type} robot",
            }
        )
        return state

    def states(self) -> list[dict[str, Any]]:
        return [self.robot_state(robot.identity) for robot in self.robots()]

    def navigate(self, identity: RobotIdentity, destination: str) -> None:
        if destination not in self._scenario.routes.nodes:
            raise ValueError(f"unknown destination {destination}")
        robot = self._robot(identity)
        robot.target = self._scenario.routes.nodes[destination]
        robot.target_node_id = destination
        robot.active_order_id = f"manual-{identity.serial_number}-{destination}"
        robot.active_order_update_id = 0

    def accept_order(self, identity: RobotIdentity, order: dict[str, Any]) -> None:
        robot = self._robot(identity)
        nodes = order.get("nodes", [])
        if not nodes:
            raise ValueError("order has no nodes")
        position = nodes[-1]["nodePosition"]
        robot.target = Pose2D(position["x"], position["y"], position.get("theta", 0.0))
        robot.target_node_id = nodes[-1]["nodeId"]
        robot.active_order_id = str(order["orderId"])
        robot.active_order_update_id = int(order["orderUpdateId"])

    def start_patrols(self) -> None:
        for robot in self.robots():
            route = self._scenario.routes.routes[robot.config.patrol_route]
            if route:
                self.navigate(robot.identity, route[0])

    def tick(self) -> None:
        for robot in self.robots():
            self._tick_robot(robot)

    def _tick_robot(self, robot: SimulatedRobot) -> None:
        if robot.target is None:
            return
        pose = robot.controller.pose
        dx = robot.target.x - pose.x
        dy = robot.target.y - pose.y
        distance = hypot(dx, dy)
        if distance <= robot.config.speed:
            robot.controller._pose = robot.target
            robot.controller._last_node_id = robot.target_node_id
            robot.controller._order_id = robot.active_order_id
            robot.controller._order_update_id = robot.active_order_update_id
            robot.target = None
            return
        heading = atan2(dy, dx)
        robot.controller._pose = Pose2D(
            pose.x + cos(heading) * robot.config.speed,
            pose.y + sin(heading) * robot.config.speed,
            heading,
        )
        robot.controller._order_id = robot.active_order_id
        robot.controller._order_update_id = robot.active_order_update_id

    def _robot(self, identity: RobotIdentity) -> SimulatedRobot:
        try:
            return self._robots[identity]
        except KeyError as error:
            raise ValueError(f"unknown robot {identity.manufacturer}/{identity.serial_number}") from error
```

This implementation intentionally stays small and covered by the tests above.
If the direct controller field writes become painful during implementation,
extract explicit controller methods in the same task and keep the same tests
green before committing.

- [ ] **Step 4: Run the fleet simulation tests and commit**

Run:

```bash
python -m pytest tests/unit/test_fleet_simulation.py tests/unit/test_controller.py -q
```

Expected: PASS.

Commit:

```bash
git add src/ics_sim/fleet.py tests/unit/test_fleet_simulation.py
git commit -m "feat: add hotel fleet simulation"
```

---

### Task 3: MQTT Multi-Robot Process

**Files:**
- Create: `src/ics_sim/multi_app.py`
- Test: `tests/integration/test_hotel_mqtt_round_trip.py`

- [ ] **Step 1: Write failing five-robot MQTT integration test**

Create `tests/integration/test_hotel_mqtt_round_trip.py`:

```python
import json
import time
from pathlib import Path

import pytest

from ics_sim.fleet import FleetSimulation
from ics_sim.multi_app import publish_all_states, subscribe_robot_orders
from ics_sim.scenario import load_hotel_scenario
from ics_vda.mqtt import PahoMqtt
from ics_vda.orders import OrderFactory
from ics_vda.correlation import CorrelationRepository
from ics_vda.topics import VdaTopic
from ics_vda.types import NavigationCommand, Pose2D, RobotIdentity


ROOT = Path(__file__).parents[2]


@pytest.mark.mqtt
def test_hotel_fleet_publishes_five_robot_states_through_mqtt(mqtt_broker) -> None:
    scenario = load_hotel_scenario(ROOT / "sim" / "hotel")
    fleet = FleetSimulation(scenario)
    publisher = PahoMqtt("hotel-fleet-test-publisher")
    observer = PahoMqtt("hotel-fleet-test-observer")
    received: dict[str, dict] = {}

    observer.connect("localhost", 1883)
    for robot in scenario.robots:
        identity = robot.identity
        observer.subscribe(
            VdaTopic(identity, "state").value,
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
```

- [ ] **Step 2: Run the integration test and verify it fails because `multi_app` does not exist**

Start Mosquitto if needed:

```bash
docker compose up -d --wait mqtt
```

Run:

```bash
python -m pytest tests/integration/test_hotel_mqtt_round_trip.py -q
```

Expected: FAIL with `ModuleNotFoundError: No module named 'ics_sim.multi_app'`.

- [ ] **Step 3: Implement the multi-robot MQTT helpers and process**

Create `src/ics_sim/multi_app.py`:

```python
"""MQTT process for the hotel multi-robot simulation."""

from __future__ import annotations

import json
import logging
import os
import time
from pathlib import Path

from ics_sim.fleet import FleetSimulation
from ics_sim.scenario import default_hotel_scenario_dir, load_hotel_scenario
from ics_vda.mqtt import PahoMqtt
from ics_vda.schemas import SchemaRegistry
from ics_vda.topics import VdaTopic
from ics_vda.types import RobotIdentity


def publish_all_states(fleet: FleetSimulation, client: PahoMqtt) -> None:
    for state in fleet.states():
        identity = RobotIdentity(state["manufacturer"], state["serialNumber"])
        client.publish(VdaTopic(identity, "state").value, json.dumps(state))


def subscribe_robot_orders(
    fleet: FleetSimulation,
    client: PahoMqtt,
    schemas: SchemaRegistry,
) -> None:
    for robot in fleet.robots():
        identity = robot.identity

        def on_order(_: str, body: str, robot_identity: RobotIdentity = identity) -> None:
            order = json.loads(body)
            schemas.validate("order", order)
            fleet.accept_order(robot_identity, order)

        client.subscribe(VdaTopic(identity, "order").value, on_order)


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger("ics_sim.multi_app")
    scenario_dir = Path(os.getenv("ICS_HOTEL_SCENARIO_DIR", default_hotel_scenario_dir()))
    scenario = load_hotel_scenario(scenario_dir)
    fleet = FleetSimulation(scenario)
    schemas = SchemaRegistry(_default_schema_dir())
    client = PahoMqtt("ics-hotel-fleet-sim")
    client.connect(
        os.getenv("MQTT_HOST", "localhost"),
        int(os.getenv("MQTT_PORT", "1883")),
    )
    subscribe_robot_orders(fleet, client, schemas)
    logger.info("started hotel fleet simulator with %s robots", len(fleet.robots()))
    try:
        while True:
            fleet.tick()
            publish_all_states(fleet, client)
            time.sleep(float(os.getenv("ICS_SIM_TICK_SECONDS", "0.5")))
    finally:
        client.disconnect()


def _default_schema_dir() -> Path:
    cwd_schema_dir = Path.cwd() / "schemas" / "vda5050" / "v3"
    if cwd_schema_dir.exists():
        return cwd_schema_dir
    return Path(__file__).parents[2] / "schemas" / "vda5050" / "v3"


if __name__ == "__main__":
    main()
```

- [ ] **Step 4: Run the MQTT integration test and commit**

Run:

```bash
docker compose up -d --wait mqtt
python -m pytest tests/integration/test_hotel_mqtt_round_trip.py -q
```

Expected: PASS.

Commit:

```bash
git add src/ics_sim/multi_app.py tests/integration/test_hotel_mqtt_round_trip.py
git commit -m "feat: publish hotel fleet states over MQTT"
```

---

### Task 4: API Service for React

**Files:**
- Create: `src/ics_web/state.py`
- Create: `src/ics_web/api.py`
- Test: `tests/unit/test_api_service.py`

- [ ] **Step 1: Write failing API unit tests**

Create `tests/unit/test_api_service.py`:

```python
import json
from http import HTTPStatus
from pathlib import Path

from ics_web.api import ApiServer, build_navigation_command, handle_api_request
from ics_web.state import RobotStateStore


ROOT = Path(__file__).parents[2]


def _state(serial: str) -> dict:
    return {
        "manufacturer": "ICS",
        "serialNumber": serial,
        "orderId": "",
        "lastNodeId": "lobby",
        "nodeStates": [],
        "edgeStates": [],
        "mobileRobotPosition": {
            "x": 2.0,
            "y": 2.0,
            "theta": 0.0,
            "mapId": "hotel_l1",
            "localized": True,
        },
        "information": [
            {
                "infoType": "robotType",
                "infoLevel": "INFO",
                "infoReferences": [
                    {"referenceKey": "type", "referenceValue": "passenger"},
                    {"referenceKey": "color", "referenceValue": "#2563eb"},
                ],
                "description": "passenger robot",
            }
        ],
    }


def test_robot_state_store_summarizes_multiple_robot_types() -> None:
    store = RobotStateStore()
    store.update(_state("passenger-01"))
    store.update(_state("parts-01"))

    robots = store.robots()

    assert [robot["serialNumber"] for robot in robots] == ["parts-01", "passenger-01"]
    assert robots[1]["type"] == "passenger"
    assert robots[1]["color"] == "#2563eb"


def test_handle_api_request_returns_map_and_robots() -> None:
    server = ApiServer.for_test(ROOT / "sim" / "hotel")
    server.state.update(_state("passenger-01"))

    map_status, map_payload = handle_api_request(server, "GET", "/api/map", b"")
    robots_status, robots_payload = handle_api_request(server, "GET", "/api/robots", b"")

    assert map_status == HTTPStatus.OK
    assert map_payload["mapId"] == "hotel_l1"
    assert robots_status == HTTPStatus.OK
    assert robots_payload[0]["serialNumber"] == "passenger-01"


def test_build_navigation_command_rejects_unknown_destination() -> None:
    server = ApiServer.for_test(ROOT / "sim" / "hotel")
    status, payload = handle_api_request(
        server,
        "POST",
        "/api/robots/passenger-01/navigate",
        json.dumps({"destination": "missing"}).encode("utf-8"),
    )

    assert status == HTTPStatus.BAD_REQUEST
    assert payload["error"] == "unknown destination"
```

- [ ] **Step 2: Run the tests and verify they fail because API modules do not exist**

Run:

```bash
python -m pytest tests/unit/test_api_service.py -q
```

Expected: FAIL with `ModuleNotFoundError: No module named 'ics_web.api'`.

- [ ] **Step 3: Implement state store**

Create `src/ics_web/state.py`:

```python
"""Shared robot state aggregation for the web API."""

from __future__ import annotations

from copy import deepcopy
from typing import Any


class RobotStateStore:
    def __init__(self) -> None:
        self._states: dict[str, dict[str, Any]] = {}

    def update(self, state: dict[str, Any]) -> None:
        key = f"{state['manufacturer']}/{state['serialNumber']}"
        self._states[key] = deepcopy(state)

    def robots(self) -> list[dict[str, Any]]:
        return [self._summary(state) for _, state in sorted(self._states.items())]

    def robot(self, serial_number: str) -> dict[str, Any] | None:
        for state in self._states.values():
            if state["serialNumber"] == serial_number:
                return self._summary(state)
        return None

    def _summary(self, state: dict[str, Any]) -> dict[str, Any]:
        robot_type = "unknown"
        color = "#94a3b8"
        for info in state.get("information", []):
            for reference in info.get("infoReferences", []):
                if reference.get("referenceKey") == "type":
                    robot_type = reference.get("referenceValue", robot_type)
                if reference.get("referenceKey") == "color":
                    color = reference.get("referenceValue", color)
        return {
            "identity": f"{state['manufacturer']}/{state['serialNumber']}",
            "manufacturer": state["manufacturer"],
            "serialNumber": state["serialNumber"],
            "type": robot_type,
            "color": color,
            "orderId": state.get("orderId", ""),
            "lastNodeId": state.get("lastNodeId", ""),
            "position": deepcopy(state["mobileRobotPosition"]),
            "nodeStates": deepcopy(state.get("nodeStates", [])),
            "edgeStates": deepcopy(state.get("edgeStates", [])),
            "raw": deepcopy(state),
        }
```

- [ ] **Step 4: Implement API request handling and server**

Create `src/ics_web/api.py`:

```python
"""REST API for the React hotel operations UI."""

from __future__ import annotations

import json
import logging
import os
from datetime import UTC, datetime
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from ics_sim.scenario import default_hotel_scenario_dir, load_hotel_scenario
from ics_vda.bridge import VdaBridge
from ics_vda.mqtt import PahoMqtt
from ics_vda.topics import VdaTopic
from ics_vda.types import NavigationCommand, Pose2D, RobotIdentity
from ics_web.state import RobotStateStore


class ApiServer:
    def __init__(
        self,
        scenario_dir: Path,
        mqtt_host: str,
        mqtt_port: int,
        connect_mqtt: bool = True,
    ) -> None:
        self.scenario = load_hotel_scenario(scenario_dir)
        self.state = RobotStateStore()
        self.mqtt = PahoMqtt("ics-hotel-api")
        self.bridge = VdaBridge(self.mqtt)
        if connect_mqtt:
            self.mqtt.connect(mqtt_host, mqtt_port)
            for robot in self.scenario.robots:
                self.bridge.register(robot.identity)
                self.mqtt.subscribe(VdaTopic(robot.identity, "state").value, self._on_state)

    @classmethod
    def for_test(cls, scenario_dir: Path) -> "ApiServer":
        return cls(scenario_dir, "localhost", 1883, connect_mqtt=False)

    def close(self) -> None:
        self.mqtt.disconnect()

    def _on_state(self, _: str, body: str) -> None:
        self.state.update(json.loads(body))


def handle_api_request(
    server: ApiServer,
    method: str,
    path: str,
    body: bytes,
) -> tuple[HTTPStatus, Any]:
    parsed = urlparse(path)
    route = parsed.path
    if method == "GET" and route == "/api/health":
        return HTTPStatus.OK, {"status": "ok", "robots": len(server.scenario.robots)}
    if method == "GET" and route == "/api/map":
        return HTTPStatus.OK, server.scenario.map_geometry
    if method == "GET" and route == "/api/robots":
        return HTTPStatus.OK, server.state.robots()
    if method == "GET" and route.startswith("/api/robots/"):
        serial = route.removeprefix("/api/robots/")
        robot = server.state.robot(serial)
        if robot is None:
            return HTTPStatus.NOT_FOUND, {"error": "robot not found"}
        return HTTPStatus.OK, robot
    if method == "POST" and route.startswith("/api/robots/") and route.endswith("/navigate"):
        serial = route.removeprefix("/api/robots/").removesuffix("/navigate").strip("/")
        return _handle_navigate(server, serial, body)
    if method == "POST" and route == "/api/demo/patrol":
        return HTTPStatus.ACCEPTED, {"status": "accepted", "robots": len(server.scenario.robots)}
    return HTTPStatus.NOT_FOUND, {"error": "not found"}


def build_navigation_command(server: ApiServer, serial: str, destination: str) -> NavigationCommand:
    robot = next((item for item in server.scenario.robots if item.identity.serial_number == serial), None)
    if robot is None:
        raise ValueError("unknown robot")
    if destination not in server.scenario.routes.destinations:
        raise ValueError("unknown destination")
    goal = server.scenario.routes.nodes[destination]
    current = server.state.robot(serial)
    if current is None:
        start = robot.initial_pose
    else:
        position = current["position"]
        start = Pose2D(position["x"], position["y"], position.get("theta", 0.0))
    return NavigationCommand(
        task_id=f"ui-{serial}-{destination}-{int(datetime.now(UTC).timestamp())}",
        fleet=robot.robot_type,
        robot=serial,
        map_id=server.scenario.map_id,
        start=start,
        goal=goal,
    )


def _handle_navigate(server: ApiServer, serial: str, body: bytes) -> tuple[HTTPStatus, Any]:
    try:
        payload = json.loads(body.decode("utf-8") or "{}")
    except json.JSONDecodeError:
        return HTTPStatus.BAD_REQUEST, {"error": "invalid JSON"}
    destination = payload.get("destination")
    if not isinstance(destination, str) or destination == "":
        return HTTPStatus.BAD_REQUEST, {"error": "destination is required"}
    try:
        command = build_navigation_command(server, serial, destination)
    except ValueError as error:
        return HTTPStatus.BAD_REQUEST, {"error": str(error)}
    identity = RobotIdentity("ICS", serial)
    server.bridge.navigate(identity, command)
    return HTTPStatus.ACCEPTED, {"status": "accepted", "robot": serial, "destination": destination}


def handler_factory(server: ApiServer):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            self._handle("GET")

        def do_POST(self) -> None:
            self._handle("POST")

        def log_message(self, format: str, *args: object) -> None:
            logging.getLogger("ics_web.api").info(format, *args)

        def _handle(self, method: str) -> None:
            length = int(self.headers.get("content-length", "0"))
            body = self.rfile.read(length) if length else b""
            status, payload = handle_api_request(server, method, self.path, body)
            data = json.dumps(payload).encode("utf-8")
            self.send_response(status)
            self.send_header("content-type", "application/json")
            self.send_header("access-control-allow-origin", "*")
            self.send_header("content-length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    return Handler


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    server = ApiServer(
        Path(os.getenv("ICS_HOTEL_SCENARIO_DIR", default_hotel_scenario_dir())),
        os.getenv("MQTT_HOST", "localhost"),
        int(os.getenv("MQTT_PORT", "1883")),
    )
    httpd = ThreadingHTTPServer(
        ("0.0.0.0", int(os.getenv("ICS_API_PORT", "8000"))),
        handler_factory(server),
    )
    try:
        httpd.serve_forever()
    finally:
        server.close()


if __name__ == "__main__":
    main()
```

- [ ] **Step 5: Run API tests and commit**

Run:

```bash
python -m pytest tests/unit/test_api_service.py tests/unit/test_web_dashboard.py -q
```

Expected: PASS.

Commit:

```bash
git add src/ics_web/state.py src/ics_web/api.py tests/unit/test_api_service.py
git commit -m "feat: add hotel operations API"
```

---

### Task 5: Gazebo Hotel World

**Files:**
- Create: `sim/gazebo/worlds/ics_hotel.sdf`
- Modify: `tests/unit/test_gazebo_assets.py`

- [ ] **Step 1: Add failing SDF asset test**

Modify `tests/unit/test_gazebo_assets.py` to include:

```python
def test_hotel_world_contains_five_robot_models() -> None:
    root = Path(__file__).parents[2]
    world = ET.parse(root / "sim" / "gazebo" / "worlds" / "ics_hotel.sdf")
    model_names = {
        model.attrib["name"]
        for model in world.findall(".//model")
        if "name" in model.attrib
    }

    assert "ics_hotel" in {
        item.attrib["name"]
        for item in world.findall(".//world")
        if "name" in item.attrib
    }
    assert {
        "passenger-01",
        "passenger-02",
        "parts-01",
        "parts-02",
        "cleaner-01",
    }.issubset(model_names)
    assert "hotel_floor" in model_names
    assert "elevator_marker" in model_names
```

- [ ] **Step 2: Run the test and verify it fails because the world file does not exist**

Run:

```bash
python -m pytest tests/unit/test_gazebo_assets.py -q
```

Expected: FAIL with `FileNotFoundError` for `ics_hotel.sdf`.

- [ ] **Step 3: Create the hotel SDF world**

Create `sim/gazebo/worlds/ics_hotel.sdf`:

```xml
<?xml version="1.0" ?>
<sdf version="1.10">
  <world name="ics_hotel">
    <plugin filename="gz-sim-physics-system" name="gz::sim::systems::Physics" />
    <plugin filename="gz-sim-user-commands-system" name="gz::sim::systems::UserCommands" />
    <plugin filename="gz-sim-scene-broadcaster-system" name="gz::sim::systems::SceneBroadcaster" />

    <light name="sun" type="directional">
      <pose>0 0 10 0 0 0</pose>
      <diffuse>0.8 0.8 0.8 1</diffuse>
      <specular>0.2 0.2 0.2 1</specular>
      <direction>-0.4 0.4 -1</direction>
    </light>

    <model name="hotel_floor">
      <static>true</static>
      <link name="floor">
        <collision name="collision">
          <geometry><box><size>15 8 0.1</size></box></geometry>
        </collision>
        <visual name="visual">
          <geometry><box><size>15 8 0.1</size></box></geometry>
          <material><diffuse>0.16 0.18 0.22 1</diffuse></material>
        </visual>
      </link>
      <pose>7.5 4 -0.05 0 0 0</pose>
    </model>

    <model name="outer_walls">
      <static>true</static>
      <link name="walls">
        <visual name="north"><pose>7.5 8 0.5 0 0 0</pose><geometry><box><size>15 0.12 1</size></box></geometry><material><diffuse>0.65 0.70 0.80 1</diffuse></material></visual>
        <visual name="south"><pose>7.5 0 0.5 0 0 0</pose><geometry><box><size>15 0.12 1</size></box></geometry><material><diffuse>0.65 0.70 0.80 1</diffuse></material></visual>
        <visual name="east"><pose>15 4 0.5 0 0 0</pose><geometry><box><size>0.12 8 1</size></box></geometry><material><diffuse>0.65 0.70 0.80 1</diffuse></material></visual>
        <visual name="west"><pose>0 4 0.5 0 0 0</pose><geometry><box><size>0.12 8 1</size></box></geometry><material><diffuse>0.65 0.70 0.80 1</diffuse></material></visual>
      </link>
    </model>

    <model name="lobby_zone">
      <static>true</static>
      <link name="lobby">
        <visual name="visual">
          <pose>3.5 2.5 0.02 0 0 0</pose>
          <geometry><box><size>5 3 0.04</size></box></geometry>
          <material><diffuse>0.12 0.28 0.50 0.75</diffuse></material>
        </visual>
      </link>
    </model>

    <model name="main_corridor">
      <static>true</static>
      <link name="corridor">
        <visual name="visual">
          <pose>9.5 2 0.03 0 0 0</pose>
          <geometry><box><size>9 2 0.04</size></box></geometry>
          <material><diffuse>0.30 0.30 0.34 0.75</diffuse></material>
        </visual>
      </link>
    </model>

    <model name="guest_rooms">
      <static>true</static>
      <link name="rooms">
        <visual name="room_101"><pose>10.5 5 0.35 0 0 0</pose><geometry><box><size>2 2 0.7</size></box></geometry><material><diffuse>0.40 0.45 0.55 1</diffuse></material></visual>
        <visual name="room_102"><pose>13 5 0.35 0 0 0</pose><geometry><box><size>2 2 0.7</size></box></geometry><material><diffuse>0.40 0.45 0.55 1</diffuse></material></visual>
      </link>
    </model>

    <model name="service_area">
      <static>true</static>
      <link name="service">
        <visual name="visual">
          <pose>13 1 0.2 0 0 0</pose>
          <geometry><box><size>2 1.2 0.4</size></box></geometry>
          <material><diffuse>0.42 0.32 0.18 1</diffuse></material>
        </visual>
      </link>
    </model>

    <model name="elevator_marker">
      <static>true</static>
      <link name="elevator">
        <visual name="visual">
          <pose>5 6 0.05 0 0 0</pose>
          <geometry><box><size>1.2 1.2 0.1</size></box></geometry>
          <material><diffuse>0.7 0.7 0.8 1</diffuse></material>
        </visual>
      </link>
    </model>

    <model name="charger_bank">
      <static>true</static>
      <link name="chargers">
        <visual name="charger_a"><pose>1 1 0.15 0 0 0</pose><geometry><box><size>0.5 0.4 0.3</size></box></geometry><material><diffuse>0.10 0.90 0.45 1</diffuse></material></visual>
        <visual name="charger_b"><pose>1 1.8 0.15 0 0 0</pose><geometry><box><size>0.5 0.4 0.3</size></box></geometry><material><diffuse>0.10 0.90 0.45 1</diffuse></material></visual>
        <visual name="charger_c"><pose>1 2.6 0.15 0 0 0</pose><geometry><box><size>0.5 0.4 0.3</size></box></geometry><material><diffuse>0.10 0.90 0.45 1</diffuse></material></visual>
      </link>
    </model>

    <model name="passenger-01">
      <pose>2 2 0.25 0 0 0</pose>
      <link name="base"><visual name="body"><geometry><cylinder><radius>0.28</radius><length>0.5</length></cylinder></geometry><material><diffuse>0.15 0.39 0.92 1</diffuse></material></visual></link>
    </model>
    <model name="passenger-02">
      <pose>5 2 0.25 0 0 0</pose>
      <link name="base"><visual name="body"><geometry><cylinder><radius>0.28</radius><length>0.5</length></cylinder></geometry><material><diffuse>0.38 0.65 0.98 1</diffuse></material></visual></link>
    </model>
    <model name="parts-01">
      <pose>13 1 0.25 0 0 0</pose>
      <link name="base"><visual name="body"><geometry><box><size>0.6 0.45 0.5</size></box></geometry><material><diffuse>0.96 0.62 0.04 1</diffuse></material></visual></link>
    </model>
    <model name="parts-02">
      <pose>8 2 0.25 0 0 0</pose>
      <link name="base"><visual name="body"><geometry><box><size>0.6 0.45 0.5</size></box></geometry><material><diffuse>0.98 0.75 0.14 1</diffuse></material></visual></link>
    </model>
    <model name="cleaner-01">
      <pose>8 6 0.18 0 0 3.14</pose>
      <link name="base"><visual name="body"><geometry><box><size>0.7 0.5 0.35</size></box></geometry><material><diffuse>0.13 0.77 0.37 1</diffuse></material></visual></link>
    </model>
  </world>
</sdf>
```

- [ ] **Step 4: Run Gazebo asset tests and commit**

Run:

```bash
python -m pytest tests/unit/test_gazebo_assets.py -q
```

Expected: PASS.

Commit:

```bash
git add sim/gazebo/worlds/ics_hotel.sdf tests/unit/test_gazebo_assets.py
git commit -m "feat: add hotel Gazebo world"
```

---

### Task 6: React Operations UI

**Files:**
- Create: `web/package.json`
- Create: `web/package-lock.json`
- Create: `web/index.html`
- Create: `web/vite.config.ts`
- Create: `web/tsconfig.json`
- Create: `web/src/App.tsx`
- Create: `web/src/api.ts`
- Create: `web/src/types.ts`
- Create: `web/src/components/HotelMap.tsx`
- Create: `web/src/components/RobotPanel.tsx`
- Create: `web/src/components/TaskControls.tsx`
- Create: `web/src/styles.css`
- Test: `tests/unit/test_react_assets.py`

- [ ] **Step 1: Write failing React asset tests**

Create `tests/unit/test_react_assets.py`:

```python
from pathlib import Path


ROOT = Path(__file__).parents[2]


def test_react_app_declares_expected_api_routes() -> None:
    app = (ROOT / "web" / "src" / "api.ts").read_text(encoding="utf-8")

    assert "/api/robots" in app
    assert "/api/map" in app
    assert "/api/robots/${serialNumber}/navigate" in app


def test_react_components_include_hotel_map_and_robot_panel() -> None:
    app = (ROOT / "web" / "src" / "App.tsx").read_text(encoding="utf-8")

    assert "HotelMap" in app
    assert "RobotPanel" in app
    assert "TaskControls" in app
```

- [ ] **Step 2: Run the tests and verify they fail because React files do not exist**

Run:

```bash
python -m pytest tests/unit/test_react_assets.py -q
```

Expected: FAIL with `FileNotFoundError`.

- [ ] **Step 3: Create React metadata**

Create `web/package.json`:

```json
{
  "name": "ics-hotel-ops-ui",
  "version": "0.1.0",
  "private": true,
  "type": "module",
  "scripts": {
    "build": "vite build",
    "dev": "vite --host 0.0.0.0"
  },
  "dependencies": {
    "@vitejs/plugin-react": "^4.3.4",
    "typescript": "^5.7.2",
    "vite": "^6.0.7",
    "react": "^19.0.0",
    "react-dom": "^19.0.0"
  },
  "devDependencies": {}
}
```

Run from `web/`:

```bash
npm install
```

This creates `web/package-lock.json`.

- [ ] **Step 4: Create React source files**

Create `web/src/types.ts`:

```typescript
export type Pose = {
  x: number;
  y: number;
  theta: number;
  mapId: string;
  localized: boolean;
};

export type RobotSummary = {
  identity: string;
  manufacturer: string;
  serialNumber: string;
  type: string;
  color: string;
  orderId: string;
  lastNodeId: string;
  position: Pose;
  raw: unknown;
};

export type HotelMap = {
  mapId: string;
  width: number;
  height: number;
  zones: Record<string, {x: number; y: number; width: number; height: number; label: string}>;
};
```

Create `web/src/api.ts`:

```typescript
import type {HotelMap, RobotSummary} from './types';

const API_BASE = import.meta.env.VITE_API_BASE ?? 'http://localhost:8000';

export async function fetchHotelMap(): Promise<HotelMap> {
  const response = await fetch(`${API_BASE}/api/map`);
  if (!response.ok) throw new Error(`map request failed: ${response.status}`);
  return response.json();
}

export async function fetchRobots(): Promise<RobotSummary[]> {
  const response = await fetch(`${API_BASE}/api/robots`);
  if (!response.ok) throw new Error(`robots request failed: ${response.status}`);
  return response.json();
}

export async function navigateRobot(serialNumber: string, destination: string): Promise<void> {
  const response = await fetch(`${API_BASE}/api/robots/${serialNumber}/navigate`, {
    method: 'POST',
    headers: {'content-type': 'application/json'},
    body: JSON.stringify({destination}),
  });
  if (!response.ok) throw new Error(`navigate request failed: ${response.status}`);
}
```

Create `web/index.html`:

```html
<!doctype html>
<html lang="en">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0" />
    <title>ICS Hotel Operations</title>
  </head>
  <body>
    <div id="root"></div>
    <script type="module" src="/src/App.tsx"></script>
  </body>
</html>
```

Create `web/vite.config.ts`:

```typescript
import react from '@vitejs/plugin-react';
import {defineConfig} from 'vite';

export default defineConfig({
  plugins: [react()],
});
```

Create `web/tsconfig.json`:

```json
{
  "compilerOptions": {
    "target": "ES2022",
    "useDefineForClassFields": true,
    "lib": ["DOM", "DOM.Iterable", "ES2022"],
    "allowJs": false,
    "skipLibCheck": true,
    "esModuleInterop": true,
    "allowSyntheticDefaultImports": true,
    "strict": true,
    "forceConsistentCasingInFileNames": true,
    "module": "ESNext",
    "moduleResolution": "Node",
    "resolveJsonModule": true,
    "isolatedModules": true,
    "noEmit": true,
    "jsx": "react-jsx"
  },
  "include": ["src"]
}
```

Create `web/src/components/HotelMap.tsx`:

```typescript
import type {HotelMap as HotelMapType, RobotSummary} from '../types';

type Props = {
  map: HotelMapType | null;
  robots: RobotSummary[];
  selectedSerial: string | null;
  onSelect: (robot: RobotSummary) => void;
};

const scale = 52;

export function HotelMap({map, robots, selectedSerial, onSelect}: Props) {
  if (!map) return <section className="card map-card">Loading map...</section>;
  return (
    <section className="card map-card">
      <h2>Hotel Map</h2>
      <svg viewBox={`0 0 ${map.width * scale} ${map.height * scale}`} role="img" aria-label="hotel map">
        {Object.entries(map.zones).map(([key, zone]) => (
          <g key={key}>
            <rect
              className={`zone zone-${key}`}
              x={zone.x * scale}
              y={(map.height - zone.y - zone.height) * scale}
              width={zone.width * scale}
              height={zone.height * scale}
            />
            <text
              className="zone-label"
              x={(zone.x + 0.2) * scale}
              y={(map.height - zone.y - zone.height + 0.45) * scale}
            >
              {zone.label}
            </text>
          </g>
        ))}
        {robots.map((robot) => {
          const x = robot.position.x * scale;
          const y = (map.height - robot.position.y) * scale;
          const selected = robot.serialNumber === selectedSerial;
          return (
            <g
              key={robot.serialNumber}
              className={`robot robot-${robot.type} ${selected ? 'selected' : ''}`}
              transform={`translate(${x} ${y}) rotate(${robot.position.theta * 57.2958})`}
              onClick={() => onSelect(robot)}
            >
              <circle r={selected ? 15 : 12} fill={robot.color} />
              <path d="M 0 -18 L 6 -5 L -6 -5 Z" fill="#f8fafc" />
              <text className="robot-label" x="18" y="4">{robot.serialNumber}</text>
            </g>
          );
        })}
      </svg>
    </section>
  );
}
```

Create `web/src/components/RobotPanel.tsx`:

```typescript
import type {RobotSummary} from '../types';

type Props = {
  robot: RobotSummary | null;
};

export function RobotPanel({robot}: Props) {
  if (!robot) {
    return <section className="card"><h2>Robot</h2><p>Select a robot on the map.</p></section>;
  }
  return (
    <section className="card">
      <h2>{robot.serialNumber}</h2>
      <dl className="robot-detail">
        <dt>Type</dt><dd>{robot.type}</dd>
        <dt>Order</dt><dd>{robot.orderId || 'idle'}</dd>
        <dt>Last Node</dt><dd>{robot.lastNodeId || 'unknown'}</dd>
        <dt>Pose</dt><dd>{robot.position.x.toFixed(2)}, {robot.position.y.toFixed(2)}, {robot.position.theta.toFixed(2)}</dd>
      </dl>
      <pre>{JSON.stringify(robot.raw, null, 2)}</pre>
    </section>
  );
}
```

Create `web/src/components/TaskControls.tsx`:

```typescript
import type {RobotSummary} from '../types';

type Props = {
  selected: RobotSummary | null;
  destinations: string[];
  destination: string;
  setDestination: (value: string) => void;
  onNavigate: () => void;
  error: string | null;
};

export function TaskControls({
  selected,
  destinations,
  destination,
  setDestination,
  onNavigate,
  error,
}: Props) {
  return (
    <section className="card">
      <h2>Task Controls</h2>
      <label>
        Destination
        <select value={destination} onChange={(event) => setDestination(event.target.value)}>
          {destinations.map((item) => <option key={item} value={item}>{item}</option>)}
        </select>
      </label>
      <button disabled={!selected} onClick={onNavigate}>
        Send Navigate Order
      </button>
      <p className="muted">
        Target robot: {selected ? selected.serialNumber : 'select a robot first'}
      </p>
      {error && <p className="error">{error}</p>}
    </section>
  );
}
```

Create `web/src/App.tsx`:

```typescript
import {useEffect, useMemo, useState} from 'react';
import {createRoot} from 'react-dom/client';
import {fetchHotelMap, fetchRobots, navigateRobot} from './api';
import {HotelMap} from './components/HotelMap';
import {RobotPanel} from './components/RobotPanel';
import {TaskControls} from './components/TaskControls';
import type {HotelMap as HotelMapType, RobotSummary} from './types';
import './styles.css';

function App() {
  const [map, setMap] = useState<HotelMapType | null>(null);
  const [robots, setRobots] = useState<RobotSummary[]>([]);
  const [selectedSerial, setSelectedSerial] = useState<string | null>(null);
  const [destination, setDestination] = useState('lobby');
  const [error, setError] = useState<string | null>(null);

  const selected = useMemo(
    () => robots.find((robot) => robot.serialNumber === selectedSerial) ?? null,
    [robots, selectedSerial],
  );
  const destinations = ['lobby', 'front-desk', 'east-corridor', 'room-101', 'room-102', 'service', 'elevator', 'clean-zone'];

  useEffect(() => {
    fetchHotelMap().then(setMap).catch((err: Error) => setError(err.message));
  }, []);

  useEffect(() => {
    let active = true;
    async function refresh() {
      try {
        const nextRobots = await fetchRobots();
        if (active) {
          setRobots(nextRobots);
          setError(null);
        }
      } catch (err) {
        if (active) setError((err as Error).message);
      }
    }
    refresh();
    const timer = window.setInterval(refresh, 1000);
    return () => {
      active = false;
      window.clearInterval(timer);
    };
  }, []);

  async function sendNavigation() {
    if (!selected) return;
    try {
      await navigateRobot(selected.serialNumber, destination);
      setError(null);
    } catch (err) {
      setError((err as Error).message);
    }
  }

  return (
    <>
      <header>
        <h1>ICS Hotel Operations</h1>
        <p>VDA5050 five-robot hotel simulation</p>
      </header>
      <main>
        <HotelMap
          map={map}
          robots={robots}
          selectedSerial={selectedSerial}
          onSelect={(robot) => setSelectedSerial(robot.serialNumber)}
        />
        <aside>
          <TaskControls
            selected={selected}
            destinations={destinations}
            destination={destination}
            setDestination={setDestination}
            onNavigate={sendNavigation}
            error={error}
          />
          <RobotPanel robot={selected} />
        </aside>
      </main>
    </>
  );
}

createRoot(document.getElementById('root')!).render(<App />);
```

Create `web/src/styles.css`:

```css
:root {
  color: #e2e8f0;
  background: #0f172a;
  font-family: Inter, Segoe UI, Arial, sans-serif;
}

body {
  margin: 0;
}

header {
  padding: 18px 24px;
  background: #111827;
  border-bottom: 1px solid #334155;
}

header h1 {
  margin: 0;
}

header p {
  margin: 4px 0 0;
  color: #94a3b8;
}

main {
  display: grid;
  grid-template-columns: minmax(640px, 1.5fr) minmax(360px, 0.8fr);
  gap: 18px;
  padding: 18px;
}

.card {
  background: #172033;
  border: 1px solid #334155;
  border-radius: 14px;
  padding: 16px;
  box-shadow: 0 12px 36px #0004;
}

.map-card svg {
  width: 100%;
  min-height: 520px;
  background: #0b1120;
  border-radius: 12px;
}

.zone {
  fill: #1e293b;
  stroke: #475569;
  stroke-width: 2;
}

.zone-lobby {
  fill: #1d4ed8;
  opacity: 0.35;
}

.zone-corridor {
  fill: #334155;
}

.zone-label,
.robot-label {
  fill: #e2e8f0;
  font-size: 13px;
  pointer-events: none;
}

.robot {
  cursor: pointer;
}

.robot.selected circle {
  stroke: #f8fafc;
  stroke-width: 4;
}

aside {
  display: grid;
  gap: 18px;
}

button,
select {
  border: 0;
  border-radius: 10px;
  padding: 10px 12px;
  font-weight: 700;
}

button {
  background: #38bdf8;
  cursor: pointer;
  margin-top: 12px;
}

button:disabled {
  background: #475569;
  cursor: not-allowed;
}

label {
  display: grid;
  gap: 8px;
}

.robot-detail {
  display: grid;
  grid-template-columns: 90px 1fr;
  gap: 8px;
}

dt {
  color: #94a3b8;
}

dd {
  margin: 0;
}

pre {
  max-height: 280px;
  overflow: auto;
  padding: 12px;
  background: #0b1120;
  border-radius: 10px;
}

.muted {
  color: #94a3b8;
}

.error {
  color: #fca5a5;
}
```

- [ ] **Step 5: Run Python asset tests and React build**

Run:

```bash
python -m pytest tests/unit/test_react_assets.py -q
cd web
npm run build
```

Expected: both PASS.

Commit:

```bash
git add web tests/unit/test_react_assets.py
git commit -m "feat: add React hotel operations UI"
```

---

### Task 7: Docker Compose Wiring

**Files:**
- Create: `docker/react/Dockerfile`
- Modify: `docker/python/Dockerfile`
- Modify: `docker-compose.yml`
- Test: `tests/unit/test_compose_services.py`

- [ ] **Step 1: Write failing Compose service tests**

Create `tests/unit/test_compose_services.py`:

```python
from pathlib import Path

import yaml


ROOT = Path(__file__).parents[2]


def test_compose_declares_hotel_services() -> None:
    compose = yaml.safe_load((ROOT / "docker-compose.yml").read_text(encoding="utf-8"))
    services = compose["services"]

    assert {"mqtt", "fleet-sim", "api", "web", "gazebo", "gazebo-gui"}.issubset(services)
    assert services["fleet-sim"]["command"] == ["python", "-m", "ics_sim.multi_app"]
    assert services["api"]["command"] == ["python", "-m", "ics_web.api"]
    assert services["web"]["ports"] == ["127.0.0.1:5173:80"]
    assert "ics_hotel.sdf" in " ".join(services["gazebo"]["command"])
```

- [ ] **Step 2: Run the Compose test and verify it fails because services are not wired**

Run:

```bash
python -m pytest tests/unit/test_compose_services.py -q
```

Expected: FAIL because `fleet-sim`, `api`, or `web` is missing.

- [ ] **Step 3: Add React Dockerfile**

Create `docker/react/Dockerfile`:

```dockerfile
FROM node:22-bookworm AS build
WORKDIR /app
COPY web/package*.json ./
RUN npm ci
COPY web ./
RUN npm run build

FROM nginx:1.27-alpine
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 80
```

- [ ] **Step 4: Update Python Dockerfile**

Modify `docker/python/Dockerfile` so it copies hotel assets:

```dockerfile
COPY sim/hotel ./sim/hotel
```

Keep existing schema and source copies.

- [ ] **Step 5: Update Compose services**

Modify `docker-compose.yml`:

```yaml
  fleet-sim:
    build:
      context: .
      dockerfile: docker/python/Dockerfile
    command: ["python", "-m", "ics_sim.multi_app"]
    environment:
      MQTT_HOST: mqtt
      MQTT_PORT: "1883"
      ICS_SIM_TICK_SECONDS: "0.5"
    depends_on:
      mqtt:
        condition: service_healthy

  api:
    build:
      context: .
      dockerfile: docker/python/Dockerfile
    command: ["python", "-m", "ics_web.api"]
    environment:
      MQTT_HOST: mqtt
      MQTT_PORT: "1883"
      ICS_API_PORT: "8000"
    ports:
      - "127.0.0.1:8000:8000"
    depends_on:
      mqtt:
        condition: service_healthy
      fleet-sim:
        condition: service_started

  web:
    build:
      context: .
      dockerfile: docker/react/Dockerfile
    ports:
      - "127.0.0.1:5173:80"
    depends_on:
      api:
        condition: service_started
```

Change both `gazebo` and `gazebo-gui` commands from `ics_demo.sdf` to
`ics_hotel.sdf`.

- [ ] **Step 6: Run Compose tests and commit**

Run:

```bash
python -m pytest tests/unit/test_compose_services.py -q
```

Expected: PASS.

Commit:

```bash
git add docker/react/Dockerfile docker/python/Dockerfile docker-compose.yml tests/unit/test_compose_services.py
git commit -m "feat: wire hotel Docker services"
```

---

### Task 8: Documentation and Full Verification

**Files:**
- Modify: `README.md`

- [ ] **Step 1: Update README run instructions**

Add a section:

```markdown
## Hotel Simulation PoC

The hotel PoC runs five VDA5050 robots, a React UI, and optional Gazebo
visualization.

```bash
docker compose up -d --wait mqtt fleet-sim api web
```

Open:

- React UI: http://localhost:5173
- API: http://localhost:8000/api/robots

Optional Gazebo headless:

```bash
docker compose --profile gazebo up -d gazebo
```

Optional WSLg Gazebo GUI:

```bash
DISPLAY=:0 WAYLAND_DISPLAY=wayland-0 XDG_RUNTIME_DIR=/mnt/wslg/runtime-dir \
  docker compose --profile gui up -d gazebo-gui
```
```

- [ ] **Step 2: Run all Python tests**

Run:

```bash
python -m pytest -q
```

Expected: PASS, with broker-backed tests skipped only when Mosquitto is not
running.

- [ ] **Step 3: Run React build**

Run:

```bash
cd web
npm run build
```

Expected: PASS and `web/dist` generated.

- [ ] **Step 4: Run Docker smoke test in WSL2**

Run:

```bash
cd ~/ICS-wsl
git pull --ff-only
docker compose down --remove-orphans
docker compose up -d --build --wait mqtt fleet-sim api web
curl -fsS http://localhost:8000/api/robots
curl -fsS http://localhost:5173/
docker compose ps
```

Expected:

- `api` returns five robot summaries.
- React HTML loads.
- `mqtt`, `fleet-sim`, `api`, and `web` are up.

- [ ] **Step 5: Run Gazebo smoke tests**

Run:

```bash
docker compose --profile gazebo up -d --build gazebo
docker compose --profile gazebo ps gazebo
```

If WSLg is available:

```bash
DISPLAY=:0 WAYLAND_DISPLAY=wayland-0 XDG_RUNTIME_DIR=/mnt/wslg/runtime-dir \
  docker compose --profile gui up -d gazebo-gui
docker compose --profile gui ps gazebo-gui
```

Expected: Gazebo services stay `Up`.

- [ ] **Step 6: Commit docs and verification updates**

Commit:

```bash
git add README.md
git commit -m "docs: explain hotel simulation runbook"
```

---

## Final Acceptance Checklist

- [ ] `python -m pytest -q` passes.
- [ ] `cd web && npm run build` passes.
- [ ] `docker compose up -d --build --wait mqtt fleet-sim api web` succeeds in WSL2.
- [ ] `curl -fsS http://localhost:8000/api/robots` returns five robot states.
- [ ] `curl -fsS http://localhost:5173/` returns the React page.
- [ ] `docker compose --profile gazebo up -d --build gazebo` stays running.
- [ ] `gazebo-gui` profile starts under WSLg when display variables are provided.
- [ ] Existing single-robot app and tests still work.
- [ ] Branch is committed and pushed to `origin/codex/rmf-vda-foundation` when the user approves publishing.
