# ICS Heterogeneous AMR Control

Phase 1 provides the VDA5050 3.0.0 protocol foundation and one virtual
passenger robot round trip. It is the simulation PoC base for a future
Open-RMF-centered heterogeneous AMR control system.

## Setup

```powershell
python -m pip install -e ".[dev]"
python scripts/sync_vda_schemas.py
docker compose up -d --wait mqtt
```

The Docker step starts Mosquitto on `localhost:1883`. If Docker is not
available, the real-broker integration test is skipped and the in-memory
round trip remains runnable.

## Run

Start the virtual robot:

```powershell
python -m ics_sim.app
```

The robot listens for orders on:

```text
vda5050/v3/ICS/robot-1/order
```

Use `VdaBridge.navigate()` to publish a `NavigationCommand`. The simulator
validates the VDA order, steps the virtual controller to the goal node, and
publishes state on:

```text
vda5050/v3/ICS/robot-1/state
```

## Test

```powershell
python -m pytest -v --timeout=10
```

With Mosquitto running, the suite includes the real MQTT round trip. Without
Mosquitto, that broker-backed test is skipped with an explicit reason.

## Phase 1 Scope

- Official VDA5050 3.0.0 schema validation
- VDA5050 topic construction and parsing
- RMF-shaped navigation command to VDA order translation
- Publish-safe RMF task to VDA order correlation
- Deterministic virtual robot controller
- In-memory and Mosquitto-backed order/state round-trip tests

## Later Phases

ROS 2, Open-RMF runtime integration, Gazebo models, three fleets, passenger
NURBS radius turns, PostgreSQL persistence, the operations UI, doors, lifts,
multi-floor operation, charging, and injected failure recovery are delivered
by later implementation plans.
