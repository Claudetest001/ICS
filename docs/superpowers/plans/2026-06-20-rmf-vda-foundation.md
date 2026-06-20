# RMF/VDA Foundation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a tested VDA5050 3.0.0 foundation that accepts an RMF-shaped navigation command, publishes a valid VDA order through MQTT, drives one virtual robot controller, and returns robot state to the bridge.

**Architecture:** A Python monorepo separates the RMF command boundary, VDA schema and topic rules, order correlation, MQTT transport, and virtual robot controller. Phase 1 uses a deterministic in-memory correlation repository and a kinematic virtual controller; later phases can replace those ports with PostgreSQL, ROS 2, and Gazebo without changing the protocol core.

**Tech Stack:** Python 3.12, pytest, jsonschema, paho-mqtt 2.x, Mosquitto 2.x, Docker Compose

---

## File Map

- `pyproject.toml`: Python package metadata, dependencies, and pytest configuration.
- `src/ics_vda/types.py`: Shared immutable command and identity types.
- `src/ics_vda/topics.py`: VDA5050 v3 MQTT topic construction and parsing.
- `src/ics_vda/schemas.py`: Official-schema registry and JSON validation.
- `src/ics_vda/correlation.py`: RMF task to VDA order correlation repository.
- `src/ics_vda/orders.py`: RMF navigation command to VDA order translation.
- `src/ics_vda/mqtt.py`: MQTT client port and paho implementation.
- `src/ics_vda/bridge.py`: Bridge orchestration and robot-state observation.
- `src/ics_sim/controller.py`: Shared VDA virtual robot state machine.
- `src/ics_sim/app.py`: Runnable single-robot simulator process.
- `scripts/sync_vda_schemas.py`: Fetch pinned official VDA5050 3.0.0 schemas.
- `schemas/vda5050/v3/*.schema`: Pinned official schema files.
- `tests/unit/`: Protocol, correlation, translation, and controller tests.
- `tests/integration/`: In-memory and real-MQTT round-trip tests.
- `docker-compose.yml`: Local Mosquitto service.
- `config/mosquitto.conf`: Broker configuration for the PoC.
- `README.md`: Setup and Phase 1 demonstration commands.

### Task 1: Bootstrap the Python Workspace

**Files:**
- Create: `pyproject.toml`
- Create: `src/ics_vda/__init__.py`
- Create: `src/ics_sim/__init__.py`
- Create: `tests/unit/test_package.py`

- [ ] **Step 1: Write the failing package import test**

```python
def test_packages_import() -> None:
    import ics_sim
    import ics_vda

    assert ics_sim.__name__ == "ics_sim"
    assert ics_vda.__name__ == "ics_vda"
```

- [ ] **Step 2: Run the test and verify it fails**

Run: `python -m pytest tests/unit/test_package.py -v`

Expected: FAIL with `ModuleNotFoundError: No module named 'ics_sim'`.

- [ ] **Step 3: Add package metadata and package markers**

```toml
[build-system]
requires = ["hatchling>=1.26"]
build-backend = "hatchling.build"

[project]
name = "ics-rmf-vda-foundation"
version = "0.1.0"
requires-python = ">=3.12"
dependencies = [
  "jsonschema>=4.23,<5",
  "paho-mqtt>=2.1,<3",
]

[project.optional-dependencies]
dev = ["pytest>=8.3,<9", "pytest-timeout>=2.3,<3"]

[tool.hatch.build.targets.wheel]
packages = ["src/ics_vda", "src/ics_sim"]

[tool.pytest.ini_options]
testpaths = ["tests"]
addopts = "-ra"
```

Create empty `src/ics_vda/__init__.py` and `src/ics_sim/__init__.py` files.

- [ ] **Step 4: Install and run the test**

Run: `python -m pip install -e ".[dev]" && python -m pytest tests/unit/test_package.py -v`

Expected: PASS.

- [ ] **Step 5: Commit the bootstrap**

```bash
git add pyproject.toml src tests/unit/test_package.py
git commit -m "build: bootstrap Python workspace"
```

### Task 2: Pin and Validate Official VDA5050 Schemas

**Files:**
- Create: `scripts/sync_vda_schemas.py`
- Create: `schemas/vda5050/v3/`
- Create: `src/ics_vda/schemas.py`
- Create: `tests/unit/test_schemas.py`

- [ ] **Step 1: Write failing registry tests**

```python
from pathlib import Path

import pytest

from ics_vda.schemas import SchemaRegistry, VdaValidationError


def test_order_requires_identity_and_nodes(tmp_path: Path) -> None:
    schema = {
        "type": "object",
        "required": ["manufacturer", "serialNumber", "nodes", "edges"],
    }
    (tmp_path / "order.schema").write_text(__import__("json").dumps(schema))
    registry = SchemaRegistry(tmp_path)

    with pytest.raises(VdaValidationError):
        registry.validate("order", {"manufacturer": "ICS"})


def test_unknown_topic_is_rejected(tmp_path: Path) -> None:
    registry = SchemaRegistry(tmp_path)
    with pytest.raises(KeyError, match="unknown VDA schema"):
        registry.validate("unknown", {})
```

- [ ] **Step 2: Run the registry tests and verify they fail**

Run: `python -m pytest tests/unit/test_schemas.py -v`

Expected: FAIL because `ics_vda.schemas` does not exist.

- [ ] **Step 3: Implement the schema registry**

```python
import json
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator


class VdaValidationError(ValueError):
    pass


class SchemaRegistry:
    def __init__(self, schema_dir: Path) -> None:
        self._schema_dir = schema_dir
        self._validators: dict[str, Draft202012Validator] = {}

    def validate(self, topic: str, payload: dict[str, Any]) -> None:
        path = self._schema_dir / f"{topic}.schema"
        if not path.exists():
            raise KeyError(f"unknown VDA schema: {topic}")
        validator = self._validators.get(topic)
        if validator is None:
            validator = Draft202012Validator(json.loads(path.read_text()))
            self._validators[topic] = validator
        errors = sorted(validator.iter_errors(payload), key=lambda error: list(error.path))
        if errors:
            detail = "; ".join(error.message for error in errors)
            raise VdaValidationError(f"invalid {topic}: {detail}")
```

- [ ] **Step 4: Add the pinned schema sync script**

```python
from pathlib import Path
from urllib.request import urlopen

REF = "ea7c62a34a35cc5a61ddbe48d84e246870718b45"
NAMES = (
    "connection",
    "factsheet",
    "instantActions",
    "order",
    "state",
    "visualization",
)
ROOT = Path(__file__).resolve().parents[1] / "schemas" / "vda5050" / "v3"


def main() -> None:
    ROOT.mkdir(parents=True, exist_ok=True)
    for name in NAMES:
        url = f"https://raw.githubusercontent.com/VDA5050/VDA5050/{REF}/json_schemas/{name}.schema"
        with urlopen(url, timeout=30) as response:
            content = response.read()
        (ROOT / f"{name}.schema").write_bytes(content)


if __name__ == "__main__":
    main()
```

- [ ] **Step 5: Fetch schemas and run registry tests**

Run: `python scripts/sync_vda_schemas.py && python -m pytest tests/unit/test_schemas.py -v`

Expected: six schema files are created and both tests PASS.

- [ ] **Step 6: Commit schema support**

```bash
git add scripts schemas src/ics_vda/schemas.py tests/unit/test_schemas.py
git commit -m "feat: validate VDA5050 messages"
```

### Task 3: Implement Identity and Topic Rules

**Files:**
- Create: `src/ics_vda/types.py`
- Create: `src/ics_vda/topics.py`
- Create: `tests/unit/test_topics.py`

- [ ] **Step 1: Write failing topic tests**

```python
import pytest

from ics_vda.topics import VdaTopic, parse_topic
from ics_vda.types import RobotIdentity


def test_round_trip_topic() -> None:
    identity = RobotIdentity("ICS", "PASSENGER-01")
    topic = VdaTopic(identity, "order")
    assert topic.value == "vda5050/v3/ICS/PASSENGER-01/order"
    assert parse_topic(topic.value) == topic


@pytest.mark.parametrize("value", ["bad/name", "robot#1", "robot+1", "robot$1"])
def test_invalid_identity_part(value: str) -> None:
    with pytest.raises(ValueError):
        RobotIdentity(value, "01")
```

- [ ] **Step 2: Run topic tests and verify they fail**

Run: `python -m pytest tests/unit/test_topics.py -v`

Expected: FAIL because the modules do not exist.

- [ ] **Step 3: Implement identity and topics**

```python
# src/ics_vda/types.py
from dataclasses import dataclass
import re

_PART = re.compile(r"^[A-Za-z0-9_.:-]+$")


@dataclass(frozen=True, slots=True)
class RobotIdentity:
    manufacturer: str
    serial_number: str

    def __post_init__(self) -> None:
        for value in (self.manufacturer, self.serial_number):
            if not _PART.fullmatch(value):
                raise ValueError(f"invalid VDA identity part: {value}")
```

```python
# src/ics_vda/topics.py
from dataclasses import dataclass

from .types import RobotIdentity

TOPICS = frozenset({"order", "instantActions", "state", "connection", "factsheet", "visualization"})


@dataclass(frozen=True, slots=True)
class VdaTopic:
    identity: RobotIdentity
    subtopic: str

    def __post_init__(self) -> None:
        if self.subtopic not in TOPICS:
            raise ValueError(f"unsupported VDA topic: {self.subtopic}")

    @property
    def value(self) -> str:
        return f"vda5050/v3/{self.identity.manufacturer}/{self.identity.serial_number}/{self.subtopic}"


def parse_topic(value: str) -> VdaTopic:
    interface, version, manufacturer, serial_number, subtopic = value.split("/")
    if (interface, version) != ("vda5050", "v3"):
        raise ValueError(f"unsupported VDA topic prefix: {interface}/{version}")
    return VdaTopic(RobotIdentity(manufacturer, serial_number), subtopic)
```

- [ ] **Step 4: Run topic tests**

Run: `python -m pytest tests/unit/test_topics.py -v`

Expected: PASS.

- [ ] **Step 5: Commit topic rules**

```bash
git add src/ics_vda/types.py src/ics_vda/topics.py tests/unit/test_topics.py
git commit -m "feat: add VDA topic rules"
```

### Task 4: Add Idempotent Order Correlation

**Files:**
- Create: `src/ics_vda/correlation.py`
- Create: `tests/unit/test_correlation.py`

- [ ] **Step 1: Write failing correlation tests**

```python
from ics_vda.correlation import CorrelationRepository


def test_same_task_reuses_order_and_increments_update() -> None:
    repository = CorrelationRepository()
    first = repository.next("rmf-task-1", "passenger", "PASSENGER-01")
    second = repository.next("rmf-task-1", "passenger", "PASSENGER-01")
    assert first.order_id == second.order_id
    assert first.order_update_id == 0
    assert second.order_update_id == 1


def test_new_task_gets_new_order() -> None:
    repository = CorrelationRepository()
    first = repository.next("task-1", "passenger", "PASSENGER-01")
    second = repository.next("task-2", "passenger", "PASSENGER-01")
    assert first.order_id != second.order_id
```

- [ ] **Step 2: Run tests and verify they fail**

Run: `python -m pytest tests/unit/test_correlation.py -v`

Expected: FAIL because `ics_vda.correlation` does not exist.

- [ ] **Step 3: Implement the repository**

```python
from dataclasses import dataclass
from uuid import uuid4


@dataclass(frozen=True, slots=True)
class Correlation:
    rmf_task_id: str
    fleet: str
    robot: str
    order_id: str
    order_update_id: int


class CorrelationRepository:
    def __init__(self) -> None:
        self._records: dict[str, Correlation] = {}

    def next(self, rmf_task_id: str, fleet: str, robot: str) -> Correlation:
        current = self._records.get(rmf_task_id)
        record = Correlation(
            rmf_task_id=rmf_task_id,
            fleet=fleet,
            robot=robot,
            order_id=current.order_id if current else str(uuid4()),
            order_update_id=current.order_update_id + 1 if current else 0,
        )
        self._records[rmf_task_id] = record
        return record
```

- [ ] **Step 4: Run correlation tests**

Run: `python -m pytest tests/unit/test_correlation.py -v`

Expected: PASS.

- [ ] **Step 5: Commit correlation support**

```bash
git add src/ics_vda/correlation.py tests/unit/test_correlation.py
git commit -m "feat: correlate RMF tasks with VDA orders"
```

### Task 5: Translate Navigation Commands into VDA Orders

**Files:**
- Modify: `src/ics_vda/types.py`
- Create: `src/ics_vda/orders.py`
- Create: `tests/unit/test_orders.py`

- [ ] **Step 1: Write the failing order translation test**

```python
from datetime import datetime, timezone

from ics_vda.correlation import CorrelationRepository
from ics_vda.orders import OrderFactory
from ics_vda.types import NavigationCommand, Pose2D, RobotIdentity


def test_builds_two_node_order_without_trajectory() -> None:
    factory = OrderFactory(CorrelationRepository(), lambda: datetime(2026, 6, 20, tzinfo=timezone.utc))
    command = NavigationCommand(
        task_id="task-1",
        fleet="passenger",
        robot="PASSENGER-01",
        map_id="L1",
        start=Pose2D(0.0, 0.0, 0.0),
        goal=Pose2D(4.0, 2.0, 1.57),
    )
    order = factory.build(RobotIdentity("ICS", "PASSENGER-01"), command)
    assert order["version"] == "3.0.0"
    assert [node["sequenceId"] for node in order["nodes"]] == [0, 2]
    assert order["edges"][0]["sequenceId"] == 1
    assert "trajectory" not in order["edges"][0]
```

- [ ] **Step 2: Run the test and verify it fails**

Run: `python -m pytest tests/unit/test_orders.py -v`

Expected: FAIL because navigation types and `OrderFactory` do not exist.

- [ ] **Step 3: Add navigation types**

```python
# append to src/ics_vda/types.py
@dataclass(frozen=True, slots=True)
class Pose2D:
    x: float
    y: float
    theta: float


@dataclass(frozen=True, slots=True)
class NavigationCommand:
    task_id: str
    fleet: str
    robot: str
    map_id: str
    start: Pose2D
    goal: Pose2D
```

- [ ] **Step 4: Implement the order factory**

```python
from collections.abc import Callable
from datetime import datetime
from typing import Any

from .correlation import CorrelationRepository
from .types import NavigationCommand, Pose2D, RobotIdentity


class OrderFactory:
    def __init__(self, correlations: CorrelationRepository, clock: Callable[[], datetime]) -> None:
        self._correlations = correlations
        self._clock = clock
        self._header_id = 0

    def build(self, identity: RobotIdentity, command: NavigationCommand) -> dict[str, Any]:
        correlation = self._correlations.next(command.task_id, command.fleet, command.robot)
        self._header_id += 1

        def node(node_id: str, sequence_id: int, pose: Pose2D) -> dict[str, Any]:
            return {
                "nodeId": node_id,
                "sequenceId": sequence_id,
                "released": True,
                "nodePosition": {
                    "x": pose.x,
                    "y": pose.y,
                    "theta": pose.theta,
                    "mapId": command.map_id,
                },
                "actions": [],
            }

        return {
            "headerId": self._header_id,
            "timestamp": self._clock().isoformat().replace("+00:00", "Z"),
            "version": "3.0.0",
            "manufacturer": identity.manufacturer,
            "serialNumber": identity.serial_number,
            "orderId": correlation.order_id,
            "orderUpdateId": correlation.order_update_id,
            "nodes": [node("start", 0, command.start), node("goal", 2, command.goal)],
            "edges": [{
                "edgeId": "start-goal",
                "sequenceId": 1,
                "released": True,
                "actions": [],
            }],
        }
```

- [ ] **Step 5: Run order tests and official schema validation**

Run: `python -m pytest tests/unit/test_orders.py -v`

Expected: PASS. Add `SchemaRegistry(Path("schemas/vda5050/v3")).validate("order", order)` to the test and rerun; expected PASS.

- [ ] **Step 6: Commit order translation**

```bash
git add src/ics_vda/types.py src/ics_vda/orders.py tests/unit/test_orders.py
git commit -m "feat: translate navigation commands to VDA orders"
```

### Task 6: Build the Shared Virtual Robot State Machine

**Files:**
- Create: `src/ics_sim/controller.py`
- Create: `tests/unit/test_controller.py`

- [ ] **Step 1: Write failing traversal tests**

```python
from ics_sim.controller import RobotController
from ics_vda.types import Pose2D, RobotIdentity


def test_order_moves_robot_and_finishes_order() -> None:
    controller = RobotController(RobotIdentity("ICS", "PASSENGER-01"), Pose2D(0, 0, 0))
    controller.accept({
        "orderId": "order-1",
        "orderUpdateId": 0,
        "nodes": [
            {"nodeId": "start", "sequenceId": 0, "nodePosition": {"x": 0, "y": 0, "theta": 0, "mapId": "L1"}},
            {"nodeId": "goal", "sequenceId": 2, "nodePosition": {"x": 2, "y": 1, "theta": 1.0, "mapId": "L1"}},
        ],
        "edges": [{"edgeId": "start-goal", "sequenceId": 1}],
    })
    controller.step()
    state = controller.state()
    assert state["lastNodeId"] == "goal"
    assert state["nodeStates"] == []
    assert state["edgeStates"] == []
    assert controller.pose == Pose2D(2, 1, 1.0)
```

- [ ] **Step 2: Run the test and verify it fails**

Run: `python -m pytest tests/unit/test_controller.py -v`

Expected: FAIL because `ics_sim.controller` does not exist.

- [ ] **Step 3: Implement the deterministic controller**

```python
from datetime import datetime, timezone
from typing import Any

from ics_vda.types import Pose2D, RobotIdentity


class OrderRejected(ValueError):
    pass


class RobotController:
    def __init__(self, identity: RobotIdentity, pose: Pose2D) -> None:
        self.identity = identity
        self.pose = pose
        self._order: dict[str, Any] | None = None
        self._last_node_id = ""
        self._last_node_sequence_id = 0
        self._map_id = "L1"
        self._header_id = 0

    def accept(self, order: dict[str, Any]) -> None:
        if self._order and (self._order["nodes"] or self._order["edges"]):
            raise OrderRejected("active order is not finished")
        self._order = {**order, "nodes": list(order["nodes"]), "edges": list(order["edges"])}

    def step(self) -> None:
        if not self._order:
            return
        goal = self._order["nodes"][-1]
        position = goal["nodePosition"]
        self.pose = Pose2D(position["x"], position["y"], position.get("theta", self.pose.theta))
        self._last_node_id = goal["nodeId"]
        self._last_node_sequence_id = goal["sequenceId"]
        self._map_id = position["mapId"]
        self._order["nodes"].clear()
        self._order["edges"].clear()

    def state(self) -> dict[str, Any]:
        self._header_id += 1
        order = self._order or {"orderId": "", "orderUpdateId": 0, "nodes": [], "edges": []}
        return {
            "headerId": self._header_id,
            "timestamp": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
            "version": "3.0.0",
            "manufacturer": self.identity.manufacturer,
            "serialNumber": self.identity.serial_number,
            "orderId": order["orderId"],
            "orderUpdateId": order["orderUpdateId"],
            "lastNodeId": self._last_node_id,
            "lastNodeSequenceId": self._last_node_sequence_id,
            "nodeStates": order["nodes"],
            "edgeStates": order["edges"],
            "actionStates": [],
            "mobileRobotPosition": {
                "x": self.pose.x,
                "y": self.pose.y,
                "theta": self.pose.theta,
                "mapId": self._map_id,
                "localized": True,
            },
            "velocity": {"vx": 0.0, "vy": 0.0, "omega": 0.0},
            "driving": False,
            "paused": False,
            "newBaseRequest": False,
            "distanceSinceLastNode": 0.0,
            "maps": [],
            "zoneSetId": "",
            "loads": [],
            "operatingMode": "AUTOMATIC",
            "powerSupply": {"stateOfCharge": 100.0, "charging": False},
            "errors": [],
            "information": [],
            "safetyState": {"activeEmergencyStop": "NONE", "fieldViolation": False},
        }
```

Extend the test with `SchemaRegistry(Path("schemas/vda5050/v3")).validate("state", state)` so field drift is detected against the pinned official schema.

- [ ] **Step 4: Run controller tests**

Run: `python -m pytest tests/unit/test_controller.py -v`

Expected: PASS, including official state-schema validation.

- [ ] **Step 5: Commit the controller**

```bash
git add src/ics_sim/controller.py tests/unit/test_controller.py
git commit -m "feat: add virtual VDA robot controller"
```

### Task 7: Add an MQTT Port and In-Memory Round Trip

**Files:**
- Create: `src/ics_vda/mqtt.py`
- Create: `src/ics_vda/bridge.py`
- Create: `tests/integration/test_round_trip.py`

- [ ] **Step 1: Write the failing round-trip test**

```python
import json

from ics_sim.controller import RobotController
from ics_vda.bridge import VdaBridge
from ics_vda.mqtt import InMemoryMqtt
from ics_vda.types import NavigationCommand, Pose2D, RobotIdentity


def test_command_reaches_robot_and_state_returns() -> None:
    mqtt = InMemoryMqtt()
    identity = RobotIdentity("ICS", "PASSENGER-01")
    controller = RobotController(identity, Pose2D(0, 0, 0))
    bridge = VdaBridge(mqtt)
    bridge.register(identity)
    mqtt.subscribe(f"vda5050/v3/ICS/PASSENGER-01/order", lambda _, body: controller.accept(json.loads(body)))

    bridge.navigate(identity, NavigationCommand("task-1", "passenger", "PASSENGER-01", "L1", Pose2D(0, 0, 0), Pose2D(2, 1, 0)))
    controller.step()
    mqtt.publish("vda5050/v3/ICS/PASSENGER-01/state", json.dumps(controller.state()))

    assert bridge.latest_state(identity)["lastNodeId"] == "goal"
```

- [ ] **Step 2: Run the test and verify it fails**

Run: `python -m pytest tests/integration/test_round_trip.py -v`

Expected: FAIL because MQTT and bridge modules do not exist.

- [ ] **Step 3: Implement the in-memory MQTT port**

```python
from collections import defaultdict
from collections.abc import Callable

MessageHandler = Callable[[str, str], None]


class InMemoryMqtt:
    def __init__(self) -> None:
        self._handlers: dict[str, list[MessageHandler]] = defaultdict(list)

    def subscribe(self, topic: str, handler: MessageHandler) -> None:
        self._handlers[topic].append(handler)

    def publish(self, topic: str, payload: str) -> None:
        for handler in self._handlers[topic]:
            handler(topic, payload)
```

- [ ] **Step 4: Implement bridge orchestration**

```python
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .correlation import CorrelationRepository
from .orders import OrderFactory
from .schemas import SchemaRegistry
from .topics import VdaTopic
from .types import NavigationCommand, RobotIdentity


class VdaBridge:
    def __init__(self, mqtt: Any) -> None:
        self._mqtt = mqtt
        self._schemas = SchemaRegistry(Path("schemas/vda5050/v3"))
        self._orders = OrderFactory(CorrelationRepository(), lambda: datetime.now(timezone.utc))
        self._states: dict[RobotIdentity, dict[str, Any]] = {}

    def register(self, identity: RobotIdentity) -> None:
        topic = VdaTopic(identity, "state").value

        def receive(_: str, body: str) -> None:
            state = json.loads(body)
            self._schemas.validate("state", state)
            self._states[identity] = state

        self._mqtt.subscribe(topic, receive)

    def navigate(self, identity: RobotIdentity, command: NavigationCommand) -> None:
        order = self._orders.build(identity, command)
        self._schemas.validate("order", order)
        self._mqtt.publish(VdaTopic(identity, "order").value, json.dumps(order))

    def latest_state(self, identity: RobotIdentity) -> dict[str, Any]:
        return self._states[identity]
```

- [ ] **Step 5: Run the round-trip test**

Run: `python -m pytest tests/integration/test_round_trip.py -v`

Expected: PASS.

- [ ] **Step 6: Commit the bridge boundary**

```bash
git add src/ics_vda/mqtt.py src/ics_vda/bridge.py tests/integration/test_round_trip.py
git commit -m "feat: add in-memory VDA round trip"
```

### Task 8: Run the Round Trip through Mosquitto

**Files:**
- Modify: `src/ics_vda/mqtt.py`
- Create: `src/ics_sim/app.py`
- Create: `tests/integration/test_mosquitto_round_trip.py`
- Create: `docker-compose.yml`
- Create: `config/mosquitto.conf`

- [ ] **Step 1: Add broker configuration**

```conf
listener 1883 0.0.0.0
allow_anonymous true
persistence false
```

```yaml
services:
  mqtt:
    image: eclipse-mosquitto:2.0
    ports:
      - "1883:1883"
    volumes:
      - ./config/mosquitto.conf:/mosquitto/config/mosquitto.conf:ro
    healthcheck:
      test: ["CMD-SHELL", "mosquitto_sub -h localhost -t '$$SYS/broker/version' -C 1 -W 3"]
      interval: 3s
      timeout: 4s
      retries: 10
```

- [ ] **Step 2: Implement `PahoMqtt`**

```python
from collections import defaultdict
from collections.abc import Callable

import paho.mqtt.client as mqtt

MessageHandler = Callable[[str, str], None]


class PahoMqtt:
    def __init__(self, client_id: str) -> None:
        self._client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=client_id)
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
        self._client.subscribe(topic, qos=1 if topic.endswith("/connection") else 0)

    def publish(self, topic: str, payload: str) -> None:
        info = self._client.publish(topic, payload, qos=1 if topic.endswith("/connection") else 0)
        info.wait_for_publish(timeout=5)

    def _on_message(self, _client: mqtt.Client, _userdata: object, message: mqtt.MQTTMessage) -> None:
        body = message.payload.decode("utf-8")
        for handler in self._handlers[message.topic]:
            handler(message.topic, body)
```

- [ ] **Step 3: Add the simulator entry point**

```python
import json
import os
from pathlib import Path
from threading import Event

from ics_vda.mqtt import PahoMqtt
from ics_vda.schemas import SchemaRegistry
from ics_vda.topics import VdaTopic
from ics_vda.types import Pose2D, RobotIdentity

from .controller import RobotController


def main() -> None:
    identity = RobotIdentity(os.getenv("VDA_MANUFACTURER", "ICS"), os.getenv("VDA_SERIAL_NUMBER", "PASSENGER-01"))
    schemas = SchemaRegistry(Path("schemas/vda5050/v3"))
    controller = RobotController(identity, Pose2D(0.0, 0.0, 0.0))
    client = PahoMqtt("ics-sim-passenger-01")

    def on_order(_: str, body: str) -> None:
        order = json.loads(body)
        schemas.validate("order", order)
        controller.accept(order)
        controller.step()
        state = controller.state()
        schemas.validate("state", state)
        client.publish(VdaTopic(identity, "state").value, json.dumps(state))

    client.connect(os.getenv("MQTT_HOST", "localhost"), int(os.getenv("MQTT_PORT", "1883")))
    client.subscribe(VdaTopic(identity, "order").value, on_order)
    try:
        Event().wait()
    finally:
        client.disconnect()


if __name__ == "__main__":
    main()
```

- [ ] **Step 4: Write a real-broker integration test**

```python
import json
import time

import pytest

from ics_sim.controller import RobotController
from ics_vda.bridge import VdaBridge
from ics_vda.mqtt import PahoMqtt
from ics_vda.topics import VdaTopic
from ics_vda.types import NavigationCommand, Pose2D, RobotIdentity


@pytest.mark.mqtt
def test_mosquitto_round_trip() -> None:
    identity = RobotIdentity("ICS", "PASSENGER-01")
    bridge_mqtt = PahoMqtt("test-bridge")
    robot_mqtt = PahoMqtt("test-robot")
    bridge_mqtt.connect("localhost", 1883)
    robot_mqtt.connect("localhost", 1883)
    bridge = VdaBridge(bridge_mqtt)
    robot = RobotController(identity, Pose2D(0, 0, 0))
    bridge.register(identity)

    def on_order(_: str, body: str) -> None:
        robot.accept(json.loads(body))
        robot.step()
        robot_mqtt.publish(VdaTopic(identity, "state").value, json.dumps(robot.state()))

    robot_mqtt.subscribe(VdaTopic(identity, "order").value, on_order)
    time.sleep(0.2)
    bridge.navigate(identity, NavigationCommand("task-1", "passenger", "PASSENGER-01", "L1", Pose2D(0, 0, 0), Pose2D(2, 1, 0)))
    deadline = time.monotonic() + 5
    state = None
    while time.monotonic() < deadline:
        try:
            state = bridge.latest_state(identity)
        except KeyError:
            time.sleep(0.05)
            continue
        if state["lastNodeId"] == "goal":
            break
    bridge_mqtt.disconnect()
    robot_mqtt.disconnect()
    assert state is not None and state["lastNodeId"] == "goal", state
```

- [ ] **Step 5: Start the broker and run all tests**

Run: `docker compose up -d --wait mqtt && python -m pytest -v --timeout=10`

Expected: all unit, in-memory integration, and Mosquitto integration tests PASS.

- [ ] **Step 6: Commit MQTT integration**

```bash
git add src/ics_vda/mqtt.py src/ics_sim/app.py tests/integration/test_mosquitto_round_trip.py docker-compose.yml config/mosquitto.conf
git commit -m "feat: run VDA round trip over MQTT"
```

### Task 9: Document and Verify Phase 1

**Files:**
- Modify: `README.md`

- [ ] **Step 1: Document the supported scenario**

Replace the current repository README with these sections and commands:

```markdown
# ICS Heterogeneous AMR Control

Phase 1 provides the VDA5050 3.0.0 protocol foundation and one virtual passenger robot round trip.

## Setup

    python -m pip install -e ".[dev]"
    python scripts/sync_vda_schemas.py
    docker compose up -d --wait mqtt

## Run

Start the robot with `python -m ics_sim.app`, then use `VdaBridge.navigate` to publish a navigation command. Messages use `vda5050/v3/ICS/PASSENGER-01/{topic}`.

## Test

    python -m pytest -v --timeout=10

ROS 2, Open-RMF runtime integration, Gazebo models, passenger NURBS turns, PostgreSQL, the operations UI, doors, and lifts are delivered by later implementation plans.
```

- [ ] **Step 2: Run formatting-neutral checks**

Run: `python -m compileall -q src scripts && python -m pytest -v --timeout=10 && git diff --check`

Expected: all commands exit 0.

- [ ] **Step 3: Verify the end-to-end messages manually**

Run the broker and simulator, then inspect the complete robot exchange:

```bash
mosquitto_sub -h localhost -t 'vda5050/v3/ICS/PASSENGER-01/#' -v
python -m pytest tests/integration/test_mosquitto_round_trip.py -v --timeout=10
```

Expected: the subscriber prints one `order` payload followed by a `state` payload whose `lastNodeId` is `goal` and whose `nodeStates` and `edgeStates` are empty.

- [ ] **Step 4: Commit Phase 1 documentation**

```bash
git add README.md
git commit -m "docs: explain RMF VDA foundation demo"
```

## Plan Self-Review

- Spec coverage in this plan: VDA5050 schema validation, MQTT boundary, RMF-shaped navigation command, idempotent order correlation, shared virtual controller, and one-robot round trip.
- Deferred to Phase 2 plans: ROS 2/Open-RMF runtime integration, Gazebo models, three fleets, passenger NURBS radius turns, action profiles, charging, and core UI.
- Deferred to Phase 3 plans: PostgreSQL persistence, full operations UI, map management, statistics, doors, lifts, multi-floor operation, and injected failure recovery.
- No Phase 1 module depends on a deferred implementation; later systems replace explicit ports or add consumers.
