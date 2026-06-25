# ICS Heterogeneous AMR Control

Phase 1 provides the VDA5050 3.0.0 protocol foundation and a hotel simulation
PoC base for a future Open-RMF-centered heterogeneous AMR control system. The
current PoC runs five VDA5050 robots with MQTT, an HTTP API, a React operations
UI, and optional Gazebo visualization.

## Setup

```powershell
python -m pip install -e ".[dev]"
python scripts/sync_vda_schemas.py
```

## Hotel Simulation PoC

Start the default hotel stack:

```bash
docker compose up -d --wait mqtt fleet-sim api web
```

This stack starts Mosquitto on `localhost:1883`, the multi-robot `fleet-sim`
process, the API, and the React UI. The default stack uses `fleet-sim`; it does
not use the older single-robot `sim` service. Ports are bound to loopback for
local PoC use.

Open:

- React UI: `http://localhost:5173`
- API robots endpoint: `http://localhost:8000/api/robots`

Run optional headless Gazebo visualization:

```bash
docker compose --profile gazebo up -d gazebo
```

Run optional WSLg Gazebo GUI visualization:

```bash
DISPLAY=:0 WAYLAND_DISPLAY=wayland-0 XDG_RUNTIME_DIR=/mnt/wslg/runtime-dir \
  docker compose --profile gui up -d gazebo-gui
```

If Docker is not available, broker-backed integration tests are skipped and the
in-memory round trip remains runnable.

## Legacy Single-Robot Sim

The original single passenger-robot simulator is still available through the
legacy compose profile:

```bash
docker compose --profile legacy up -d sim
```

It can also be run directly:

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
python -m pytest tests/unit -q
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
