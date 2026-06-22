# Hotel-Style Five-Robot Simulation and React UI Design

## 1. Purpose

Build a hotel-style simulation environment inspired by Open-RMF's
`rmf_demos_gz/launch/hotel.launch.xml`, then run five heterogeneous virtual
robots through VDA5050 MQTT and show them in a React operations UI.

This is a Docker-first PoC that keeps the current ICS repository runnable on
Windows WSL2. It does not attempt to package the full Open-RMF runtime yet.
Instead, it mirrors the Open-RMF demo boundaries so that a later ROS 2/Open-RMF
adapter can replace the lightweight simulator without changing the UI contract.

## 2. Reference Pattern

The Open-RMF Gazebo hotel demo is split into two launch layers:

- `rmf_demos_gz/launch/hotel.launch.xml` includes the common hotel RMF launch,
  then includes `simulation.launch.xml` with `map_name=hotel`.
- `rmf_demos_gz/launch/simulation.launch.xml` resolves a world path, model
  path, Gazebo resource path, and simulation update rate, then launches Gazebo
  and bridges `/clock`.
- `rmf_demos/launch/hotel.launch.xml` includes common RMF infrastructure and
  starts multiple fleet adapters for cleaner, tiny, and delivery robots.

The ICS PoC should copy that separation:

- A scenario layer selects the hotel map, routes, and robot fleet.
- A simulation layer starts Gazebo with the selected world.
- A fleet layer starts five VDA5050-speaking robot simulations.
- A UI layer reads live state and creates demo commands through an API.

## 3. Scope

### Included

- A hotel-like single-floor Gazebo world with lobby, corridors, rooms, service
  area, elevator visual marker, and chargers.
- Five robots in the scenario:
  - `passenger-01`
  - `passenger-02`
  - `parts-01`
  - `parts-02`
  - `cleaner-01`
- Continuous VDA5050 state publication for all five robots.
- MQTT order handling for every robot.
- A deterministic route graph for hotel patrol and demo navigation.
- React UI connected to the live API.
- Docker Compose architecture for headless and WSLg GUI workflows.

### Excluded From This PoC Step

- Full ROS 2/Open-RMF task allocation.
- Real RMF traffic schedule negotiation.
- Real Gazebo physics-driven robot controllers.
- Multi-floor lift control beyond static visual markers.
- Production authentication, audit, and persistence.

These are intentionally excluded so the PoC remains runnable and testable
inside WSL2 without a large ROS 2 image or DDS networking setup.

## 4. Recommended Architecture

Use a three-plane architecture: simulation, protocol, and operations UI.

```mermaid
flowchart LR
    subgraph "Simulation Plane"
        GZ["Gazebo Hotel World"]
        FS["fleet-sim: 5 virtual robots"]
    end

    subgraph "Protocol Plane"
        MQ["mqtt: Mosquitto"]
        API["api: REST + static state aggregation"]
    end

    subgraph "Operations Plane"
        WEB["web: React UI"]
        USER["Operator Browser"]
    end

    FS <--> MQ
    API <--> MQ
    WEB --> API
    USER --> WEB
    GZ -. "same hotel map, visual world" .- FS
```

The simulator remains the source of robot state during this phase. Gazebo
provides the hotel visual context and robot models. React displays the same
hotel coordinate system from the API. The later Open-RMF phase will replace
`fleet-sim` with real RMF fleet adapters and Gazebo-controlled robot movement.

### 4.1 Approach Decision

Three approaches were considered:

- **Full Open-RMF now:** Closest to the official demo, but high Docker image
  size, ROS 2/DDS complexity, and WSLg friction make it slow to stabilize.
- **Static Gazebo only:** Quick to show a hotel world, but it does not prove
  five VDA5050 robots, UI command flow, or MQTT state handling.
- **Docker-first VDA hotel PoC:** Uses the current stable VDA5050 bridge and
  simulator, adds five robots and React UI, and preserves a clean upgrade path
  to Open-RMF.

The recommended approach is Docker-first VDA hotel PoC. It gives the operator
workflow quickly while keeping the architecture compatible with the official
Open-RMF hotel separation.

## 5. Components

### 5.1 Hotel Scenario Assets

Create a scenario package under `sim/hotel`.

```text
sim/hotel/
  hotel_scenario.json
  routes.json
  map.json
sim/gazebo/worlds/
  ics_hotel.sdf
```

`hotel_scenario.json` defines robot identity, type, initial pose, color,
charger, and default patrol route. `routes.json` defines named route nodes and
edges. `map.json` provides the React UI with rooms, corridors, doors, chargers,
and semantic zones.

The coordinate frame is shared:

- `mapId`: `hotel_l1`
- X/Y units: meters
- Origin: lower-left corner of the hotel drawing
- Theta: radians, VDA5050-compatible

### 5.2 Multi-Robot Fleet Simulator

Add a new process:

```text
python -m ics_sim.multi_app
```

Responsibilities:

- Load `sim/hotel/hotel_scenario.json`.
- Create five `RobotController` instances.
- Subscribe to each robot's VDA5050 `order` topic.
- Publish each robot's VDA5050 `state` at a fixed interval.
- Move robots deterministically along route segments.
- Accept direct demo navigation commands from the API through VDA5050 orders.
- Keep the existing single-robot `ics_sim.app` working for old tests.

Robot motion should be kinematic and predictable. A robot moves toward its
active target by a configured meters-per-tick value, updates theta toward the
segment heading, and marks the order complete when it reaches the final node.

Passenger robots may later use the existing radius-turn design. For this step,
all five robots can move waypoint-to-waypoint. The state model must preserve
room for `trajectory`/visualization expansion.

### 5.3 API Service

Split the current Python dashboard role into an API-first service:

```text
python -m ics_web.api
```

Endpoints:

```text
GET  /api/health
GET  /api/map
GET  /api/robots
GET  /api/robots/{serialNumber}
POST /api/robots/{serialNumber}/navigate
POST /api/demo/patrol
```

`GET /api/robots` returns the latest state for all five robots. `POST
/api/robots/{serialNumber}/navigate` validates that the robot exists, creates a
VDA5050 order using the current bridge, and returns the generated task/order
summary. The UI never publishes MQTT directly.

The current `ics_web.app` can remain as a backwards-compatible simple dashboard
until React fully replaces it.

### 5.4 React UI

Create a React app under:

```text
web/
  package.json
  vite.config.ts
  src/
    App.tsx
    api.ts
    components/
      HotelMap.tsx
      RobotPanel.tsx
      TaskControls.tsx
    styles.css
```

UI layout:

- Left: hotel map canvas/SVG with rooms, corridors, chargers, and five robots.
- Right top: selected robot detail panel.
- Right middle: task controls for demo navigation and patrol.
- Right bottom: raw VDA state/debug panel.

Refresh strategy:

- Poll `/api/robots` every 500-1000 ms for the PoC.
- Keep WebSocket/SSE out of this step unless polling becomes visibly poor.

Robot display:

- Passenger robots: blue circle.
- Parts robots: amber square.
- Cleaning robot: green rounded rectangle.
- Offline or stale state: gray and dimmed.

### 5.5 Gazebo Hotel World

Add `sim/gazebo/worlds/ics_hotel.sdf` with:

- Floor plane.
- Outer hotel walls.
- Lobby zone.
- Main corridor.
- Five to eight room blocks.
- Service/storage room.
- Elevator visual marker.
- Five robot models placed at scenario initial poses.
- Chargers as simple visual blocks.

The Gazebo world is initially visual/static. The authoritative movement is the
VDA simulator and React map. A later step can add a Gazebo visualizer process
that reads MQTT state and sends pose updates to Gazebo.

## 6. Docker Compose Design

Recommended services:

```text
mqtt
  image: eclipse-mosquitto:2.0
  purpose: VDA5050 broker

fleet-sim
  build: docker/python/Dockerfile
  command: python -m ics_sim.multi_app
  purpose: five VDA5050 virtual robots

api
  build: docker/python/Dockerfile
  command: python -m ics_web.api
  ports: 127.0.0.1:8000:8000
  purpose: REST API for React and robot commands

web
  build: docker/react/Dockerfile
  ports: 127.0.0.1:5173:80
  purpose: React operations UI

gazebo
  profile: gazebo
  build: docker/gazebo/Dockerfile
  command: gz sim -r -s sim/gazebo/worlds/ics_hotel.sdf
  purpose: headless Gazebo hotel world

gazebo-gui
  profile: gui
  build: docker/gazebo/Dockerfile
  command: gz sim sim/gazebo/worlds/ics_hotel.sdf
  purpose: WSLg Gazebo GUI
```

Recommended run commands:

```bash
docker compose up -d --wait mqtt fleet-sim api web
docker compose --profile gazebo up -d gazebo
DISPLAY=:0 WAYLAND_DISPLAY=wayland-0 XDG_RUNTIME_DIR=/mnt/wslg/runtime-dir \
  docker compose --profile gui up -d gazebo-gui
```

The default command starts the broker, five robots, API, and React UI. Gazebo is
optional because WSLg/GPU support varies across Windows machines.

## 7. Data Flow

### 7.1 State Flow

```mermaid
sequenceDiagram
    participant Robot as fleet-sim robot
    participant MQTT as Mosquitto
    participant API as API aggregator
    participant UI as React UI

    Robot->>MQTT: vda5050/v3/ICS/{serial}/state
    MQTT->>API: subscribed state payload
    UI->>API: GET /api/robots
    API-->>UI: latest five robot states
```

### 7.2 Command Flow

```mermaid
sequenceDiagram
    participant UI as React UI
    participant API as API
    participant Bridge as VDA bridge
    participant MQTT as Mosquitto
    participant Robot as fleet-sim robot

    UI->>API: POST /api/robots/parts-01/navigate
    API->>Bridge: NavigationCommand
    Bridge->>MQTT: VDA5050 order
    MQTT->>Robot: robot-specific order topic
    Robot->>MQTT: updated state
```

## 8. Error Handling

- MQTT unavailable: API health reports degraded; UI shows broker offline.
- Unknown robot serial: API returns `404`.
- Invalid destination: API returns `400` with allowed node IDs.
- Stale robot state: UI marks robot stale after a configurable timeout.
- Order rejection: simulator publishes VDA error state and API exposes it.
- React API failure: UI keeps last known state and shows a visible connection
  warning.

## 9. Testing Strategy

Unit tests:

- Scenario loader rejects duplicate robot IDs.
- Scenario loader returns exactly five configured robots.
- Multi-robot simulator builds one controller per robot.
- API `/api/map` returns hotel geometry.
- API robot summaries preserve all robot identities.
- React build succeeds and references `/api/robots`.
- Gazebo SDF parses and contains the five robot model names.

Integration tests:

- Mosquitto round trip with five robots.
- API navigation command reaches the selected robot topic.
- `POST /api/demo/patrol` creates commands for all five robots.

Manual WSL2 acceptance:

- `docker compose up -d --wait mqtt fleet-sim api web` starts cleanly.
- `http://localhost:5173` shows five robots on the hotel map.
- `http://localhost:8000/api/robots` returns five robot states.
- Gazebo GUI starts with `gazebo-gui` profile and shows the hotel world.

## 10. Implementation Order

1. Add hotel scenario JSON and tests.
2. Add multi-robot simulator tests and implementation.
3. Add API tests and implementation.
4. Add Gazebo hotel SDF and parsing tests.
5. Add React app with build test.
6. Add Dockerfiles and Compose service wiring.
7. Update README with WSL2 run commands.
8. Run unit, integration, Docker, and WSL smoke tests.

## 11. Acceptance Criteria

The design is complete when:

- The default Docker stack starts with five robots, API, and React UI.
- React shows all five robots with type-specific styling.
- A selected robot can receive a demo navigation command from the UI.
- MQTT state is still VDA5050 schema validated.
- Gazebo headless can load the hotel SDF.
- Gazebo GUI can be launched through WSLg using the existing profile pattern.
- Existing single-robot tests still pass.

## 12. Future Open-RMF Upgrade Path

The next phase should introduce a real ROS 2/Open-RMF runtime container or host
launch that mirrors the official demo more closely:

- Replace `fleet-sim` dispatch logic with Open-RMF fleet adapters.
- Feed React task creation through RMF Web/API instead of direct VDA orders.
- Add `ros_gz_bridge` for `/clock` and robot pose topics.
- Connect Gazebo robot poses to simulator/RMF state.
- Add door and lift adapters after the single-floor flow is stable.

This keeps the current PoC useful while leaving a clean path toward a full
Open-RMF hotel-style deployment.

## 13. Sources

- Open-RMF `rmf_demos_gz/launch/hotel.launch.xml`
- Open-RMF `rmf_demos_gz/launch/simulation.launch.xml`
- Open-RMF `rmf_demos/launch/hotel.launch.xml`
- Existing ICS VDA5050 bridge, simulator, Docker, and dashboard code
