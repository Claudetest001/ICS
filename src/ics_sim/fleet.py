"""Deterministic multi-robot fleet simulation for hotel scenarios."""

from __future__ import annotations

from dataclasses import dataclass
from math import atan2, hypot
from typing import Any

from ics_sim.controller import RobotController
from ics_sim.scenario import HotelScenario, ScenarioRobot
from ics_vda.types import Pose2D, RobotIdentity


@dataclass(slots=True)
class SimulatedRobot:
    """Runtime state for one scenario robot."""

    config: ScenarioRobot
    controller: RobotController
    target_pose: Pose2D | None = None
    target_map_id: str = ""
    target_node_id: str = ""
    active_order_id: str = ""
    active_order_update_id: int = 0

    @property
    def identity(self) -> RobotIdentity:
        return self.config.identity


class FleetSimulation:
    """Small deterministic simulation over a loaded hotel scenario."""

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
        state["information"] = [
            {
                "infoType": "robotType",
                "infoReferences": [
                    {
                        "referenceKey": "type",
                        "referenceValue": robot.config.robot_type,
                    }
                ],
                "infoLevel": "INFO",
            },
            {
                "infoType": "robotColor",
                "infoReferences": [
                    {
                        "referenceKey": "color",
                        "referenceValue": robot.config.color,
                    }
                ],
                "infoLevel": "INFO",
            },
        ]
        return state

    def states(self) -> list[dict[str, Any]]:
        return [self.robot_state(robot.identity) for robot in self.robots()]

    def navigate(self, identity: RobotIdentity, destination: str) -> None:
        robot = self._robot(identity)
        _raise_if_active_order(robot)
        try:
            target = self._scenario.routes.nodes[destination]
        except KeyError as error:
            raise ValueError(f"unknown destination: {destination}") from error

        self._set_target(robot, target, self._scenario.map_id, destination)

    def accept_order(self, identity: RobotIdentity, order: dict[str, Any]) -> None:
        robot = self._robot(identity)
        robot.controller.accept(order)

        node, position = _final_order_node(order)
        theta = position.get("theta", robot.controller.pose.theta)
        target = Pose2D(float(position["x"]), float(position["y"]), float(theta))
        self._set_target(robot, target, position["mapId"], node["nodeId"])
        robot.active_order_id = order["orderId"]
        robot.active_order_update_id = order["orderUpdateId"]

    def start_patrols(self) -> None:
        for robot in self._robots.values():
            _raise_if_active_order(robot)

        for robot in self._robots.values():
            route = self._scenario.routes.routes[robot.config.patrol_route]
            node_id = route[0]
            self._set_target(
                robot,
                self._scenario.routes.nodes[node_id],
                self._scenario.map_id,
                node_id,
            )

    def tick(self) -> None:
        for robot in self._robots.values():
            if robot.target_pose is None:
                continue

            reached = self._move_toward_target(robot)
            if not reached:
                continue

            if robot.active_order_id:
                robot.controller.step()
                robot.active_order_id = ""
                robot.active_order_update_id = 0
            robot.target_pose = None
            robot.target_map_id = ""
            robot.target_node_id = ""

    def _robot(self, identity: RobotIdentity) -> SimulatedRobot:
        try:
            return self._robots[identity]
        except KeyError as error:
            raise ValueError(
                f"unknown robot: {identity.manufacturer}/{identity.serial_number}"
            ) from error

    def _set_target(
        self,
        robot: SimulatedRobot,
        pose: Pose2D,
        map_id: str,
        node_id: str,
    ) -> None:
        robot.target_pose = pose
        robot.target_map_id = map_id
        robot.target_node_id = node_id

    def _move_toward_target(self, robot: SimulatedRobot) -> bool:
        target = robot.target_pose
        if target is None:
            return False

        pose = robot.controller.pose
        dx = target.x - pose.x
        dy = target.y - pose.y
        distance = hypot(dx, dy)
        if distance <= robot.config.speed:
            robot.controller.move_to(target, robot.target_map_id)
            return True

        heading = atan2(dy, dx)
        scale = robot.config.speed / distance
        robot.controller.move_to(
            Pose2D(pose.x + dx * scale, pose.y + dy * scale, heading),
            robot.target_map_id,
        )
        return False


def _final_order_node(order: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    nodes = order["nodes"]
    node = nodes[-1]
    return node, node["nodePosition"]


def _raise_if_active_order(robot: SimulatedRobot) -> None:
    if robot.active_order_id:
        raise ValueError(
            "cannot replace target while active order remains for "
            f"{robot.identity.serial_number}"
        )
