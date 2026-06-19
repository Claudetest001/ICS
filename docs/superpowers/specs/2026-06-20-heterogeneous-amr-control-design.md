# Heterogeneous AMR Control Simulation Design

## 1. Purpose

Build a simulation-based virtual operations system for three heterogeneous AMR types:

- Passenger transport robots
- Parts delivery robots
- Cleaning robots

The proof of concept uses Ubuntu 24.04, ROS 2 Jazzy, Open-RMF, Gazebo Harmonic, and VDA5050 3.0.0. Six robots, two of each type, share a multi-floor environment with doors and lifts. All robot commands and robot state cross the robot boundary through VDA5050 MQTT; no simulated robot receives operational commands directly from RMF or the UI.

## 2. Scope

The system demonstrates:

- Individual operation of each robot type
- Integrated traffic management for six robots and approximately ten concurrent tasks
- Passenger transport, parts delivery, and area cleaning tasks
- Battery-aware dispatch and charging
- Automatic door and lift coordination
- Passenger-robot-only radius-constrained left and right turns
- A virtual operations UI for maps, tasks, robots, alarms, history, and statistics
- Recovery from MQTT loss, order rejection, low battery, trajectory failure, and infrastructure failure

Functional safety certification, physical emergency-stop implementation, production cybersecurity certification, reverse multi-point turning, and fleets larger than six robots are outside this proof of concept.

## 3. Architecture

Open-RMF is the sole task and traffic orchestrator. It performs bidding, task allocation, schedule negotiation, conflict avoidance, charging planning, and door/lift coordination. The UI never publishes VDA5050 commands directly.

```mermaid
flowchart LR
    UI[Operations UI] --> API[Control API and RMF Gateway]
    API --> RMF[Open-RMF Core]
    RMF --> PA[Passenger Fleet Adapter]
    RMF --> DA[Delivery Fleet Adapter]
    RMF --> CA[Cleaning Fleet Adapter]
    PA --> VB[VDA5050 Bridge]
    DA --> VB
    CA --> VB
    VB <--> MQ[MQTT Broker]
    MQ <--> PR[Passenger Controllers]
    MQ <--> DR[Delivery Controllers]
    MQ <--> CR[Cleaning Controllers]
    PR --> GZ[Gazebo and ROS 2]
    DR --> GZ
    CR --> GZ
    RMF <--> INFRA[Door and Lift Adapters]
    INFRA <--> GZ
```

### 3.1 Responsibilities

- **Open-RMF Core:** Global task allocation, traffic schedule, conflict avoidance, charging, doors, and lifts.
- **Fleet Adapters:** Expose each fleet's capabilities and bid costs to RMF and translate assigned RMF activities into bridge commands.
- **VDA5050 Bridge:** Produce and validate VDA5050 3.0.0 messages, correlate RMF task IDs with VDA order IDs, and translate robot feedback into RMF updates.
- **Virtual Robot Controllers:** Subscribe to VDA5050 orders and instant actions, drive Gazebo robots, and publish connection, factsheet, state, and visualization messages.
- **Control API:** Authenticate UI requests and manage tasks, robots, maps, settings, alarms, history, and statistics.
- **RMF Gateway:** Integrate the backend with RMF Web API and required ROS 2 messages.
- **VDA Observer:** Consume robot-originated MQTT topics for device state, alarms, and history.
- **PostgreSQL:** Store configuration, task history, alarms, audit records, and RMF/VDA correlations.

Redis is not required at the six-robot proof-of-concept scale. Live RMF and MQTT state plus PostgreSQL are sufficient.

## 4. Protocol Boundary

The implementation targets VDA5050 3.0.0 and validates messages against the official JSON schemas. Suggested local topics follow:

```text
vda5050/v3/{manufacturer}/{serialNumber}/{topic}
```

The bridge publishes `order` and `instantActions`. Robot controllers publish `state`, `connection`, `factsheet`, and `visualization`. Optional topics are implemented only when needed by a scenario.

The UI sends commands only through the Control API and RMF. Task state is authoritative in RMF; robot device state is authoritative in VDA5050. This rule prevents split-brain state and duplicate commands.

Each RMF task maps to one active VDA `orderId`; every change increments `orderUpdateId`. The correlation record retains RMF task ID, fleet, robot, order ID, update ID, current phase, and timestamps so updates, retries, cancellations, and rejections are idempotent and traceable.

## 5. Robot and Task Profiles

All robots share an identity and capability model containing manufacturer, serial number, footprint, speed limits, battery state, charger, map pose, supported actions, operating mode, and errors.

### 5.1 Passenger Transport

- RMF task: composed passenger transport
- VDA actions: `openDoor`, `board`, `closeDoor`, and `alight`
- Constraints: passenger capacity, boarding time, occupied priority, minimum turn radius, curvature, lateral acceleration, and angular velocity

### 5.2 Parts Delivery

- RMF task: delivery
- VDA actions: `pick`, `drop`, `load`, and `unload`
- Constraints: payload mass, rack or part type, and pickup/drop-off sequence

### 5.3 Cleaning

- RMF task: clean or composed cleaning activity
- VDA actions: `startCleaning`, `stopCleaning`, `refill`, and `drain`
- Constraints: allowed areas, water and waste capacity, and overlap prevention

Action names and parameters are defined in a versioned Action Profile Registry. The registry is validated against each robot's factsheet instead of relying on ungoverned vendor strings.

## 6. Passenger Radius-Turn Design

Only passenger robots calculate radius-constrained trajectories. Delivery and cleaning robots retain waypoint-based movement.

### 6.1 Ownership and VDA Representation

The passenger virtual controller owns `PassengerTrajectoryPlanner`. The fleet controller sends VDA nodes and edges but omits optional `order.edge.trajectory`, which VDA5050 permits when a freely navigating robot plans its own path.

The controller uses node positions and orientations, edge constraints, robot geometry, and its configured minimum turn radius to calculate a forward-only left or right NURBS trajectory. It publishes the result as `visualization.plannedPath.trajectory`, including degree, knot vector, and weighted control points. The controller does not mutate the received order.

### 6.2 Validation and Execution

Before movement, the controller and bridge verify:

- Start and end pose consistency with the active edge
- Minimum turning radius and maximum curvature
- Angular velocity and lateral acceleration limits
- Robot footprint containment within the RMF-reserved corridor
- Collision-free occupancy against the current RMF schedule
- NURBS structure and coordinate-system consistency

The trajectory is sent to the Gazebo controller only after validation. A failed trajectory is not executed. The robot publishes an error referencing the active `edgeId`, and the Fleet Adapter requests RMF replanning. Reverse and multi-point turns are excluded from this proof of concept.

## 7. Operations UI

The React and TypeScript UI contains six areas:

1. **Integrated map:** Robot poses, planned paths, reserved lanes, doors, and lifts.
2. **Task control:** Create, cancel, retry, and inspect passenger, delivery, and cleaning tasks.
3. **Robot management:** Configure VDA identity, type, capabilities, footprint, turn radius, and charger.
4. **Map management:** Import RMF Traffic Editor outputs and manage waypoints, lanes, and cleaning zones.
5. **Alarms and history:** Connection loss, order rejection, trajectory failure, low battery, and task history.
6. **Statistics:** Utilization, success rate, completion time, charging time, and travel distance by robot type.

The FastAPI backend provides REST APIs for commands and configuration and WebSocket streams for live updates.

## 8. Failure Handling

- **MQTT disconnect:** Detect with the VDA connection topic and MQTT Last Will, then mark the robot offline.
- **Invalid message:** Reject messages that fail the official VDA5050 3.0.0 schema and raise an alarm.
- **Order rejection:** Preserve order and error references, stop progress, and request RMF replanning.
- **Trajectory failure:** Do not move; publish an edge-referenced error and request replanning.
- **Low battery:** Exclude the robot from new bids and allow RMF to schedule charging.
- **Door or lift failure:** Pause the task after a timeout, retry infrastructure coordination, or replan.
- **Emergency stop:** Simulate and display the VDA safety state without treating VDA5050 or RMF as a certified functional-safety layer.

## 9. Technology and Deployment

- Ubuntu 24.04
- ROS 2 Jazzy
- A Jazzy-compatible Open-RMF release
- Gazebo Harmonic
- Mosquitto MQTT broker
- Python Fleet Adapters and VDA5050 Bridge
- FastAPI backend
- React and TypeScript frontend
- PostgreSQL

Docker Compose runs the UI, API, PostgreSQL, and Mosquitto. ROS 2, Gazebo, and Open-RMF run on the host to avoid unnecessary graphics and DDS networking complexity during the proof of concept.

## 10. Delivery Phases

### Phase 1: RMF and VDA Foundation

Implement schema validation, MQTT transport, order correlation, a shared virtual-controller base, and one robot completing a round trip through VDA5050.

### Phase 2: Heterogeneous Integration

Add two robots of each type, task and action profiles, passenger radius turns, the core operations UI, charging, and the shared single-floor scenario.

### Phase 3: Virtual Operations Expansion

Add robot and map management, statistics, doors, lifts, multi-floor operation, and failure recovery scenarios.

Each phase must remain independently runnable and testable.

## 11. Verification and Acceptance

Verification proceeds through:

1. VDA schema and state-transition unit tests
2. RMF-to-VDA conversion and correlation integration tests
3. Individual two-robot scenarios for each robot type
4. Six robots and approximately ten concurrent tasks on one map
5. Passenger left/right radius, corridor containment, and rejection tests
6. Multi-floor scenarios using doors and lifts
7. MQTT loss, low battery, order rejection, trajectory failure, and infrastructure recovery tests

Acceptance requires zero simulated robot collisions, zero lost task-state transitions, zero accepted passenger trajectories that violate the configured turn radius, and deterministic restoration to a consistent task state after each injected failure.

## 12. References

- [VDA5050 3.0.0 specification](https://github.com/VDA5050/VDA5050/blob/main/VDA5050_EN.md)
- [VDA5050 order schema](https://github.com/VDA5050/VDA5050/blob/main/json_schemas/order.schema)
- [VDA5050 visualization schema](https://github.com/VDA5050/VDA5050/blob/main/json_schemas/visualization.schema)
- [Open-RMF demos](https://github.com/open-rmf/rmf_demos)
- [Open-RMF demo Fleet Adapter](https://github.com/open-rmf/rmf_demos/tree/main/rmf_demos_fleet_adapter)
