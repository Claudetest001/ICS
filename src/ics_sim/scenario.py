"""Hotel scenario assets and loader."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from importlib import resources
from importlib.resources.abc import Traversable
import json
from math import isfinite
from pathlib import Path
from types import MappingProxyType
from typing import Any

from ics_vda.types import Pose2D, RobotIdentity


class ScenarioError(ValueError):
    """Raised when hotel scenario assets are missing or malformed."""


@dataclass(frozen=True, slots=True)
class ScenarioRobot:
    """Robot entry loaded from the hotel scenario."""

    identity: RobotIdentity
    robot_type: str
    initial_pose: Pose2D
    speed: float
    color: str
    charger: str
    patrol_route: str


@dataclass(frozen=True, slots=True)
class RouteGraph:
    """Named route nodes and patrol paths."""

    nodes: Mapping[str, Pose2D]
    routes: Mapping[str, tuple[str, ...]]
    destinations: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class HotelScenario:
    """Complete hotel simulation scenario."""

    map_id: str
    robots: tuple[ScenarioRobot, ...]
    routes: RouteGraph
    map_geometry: Mapping[str, Any]


def load_hotel_scenario(base_dir: str | Path | None = None) -> HotelScenario:
    """Load and validate the hotel simulation scenario assets."""
    scenario_dir = (
        Path(base_dir) if base_dir is not None else default_hotel_scenario_dir()
    )
    scenario_data = _read_json_object(scenario_dir.joinpath("hotel_scenario.json"))
    routes_data = _read_json_object(scenario_dir.joinpath("routes.json"))
    map_geometry = _read_json_object(scenario_dir.joinpath("map.json"))

    map_id = _required_string(scenario_data, "mapId", "hotel_scenario")
    routes = _load_routes(routes_data)
    robots = _load_robots(scenario_data, routes)
    _validate_map_geometry(map_geometry, map_id)

    return HotelScenario(
        map_id=map_id,
        robots=robots,
        routes=routes,
        map_geometry=MappingProxyType(map_geometry),
    )


def default_hotel_scenario_dir() -> Traversable:
    """Return the preferred hotel scenario asset directory."""
    cwd_scenario_dir = Path.cwd() / "sim" / "hotel"
    if cwd_scenario_dir.exists():
        return cwd_scenario_dir
    return resources.files("ics_sim").joinpath("hotel")


def _read_json_object(path: Traversable) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as error:
        raise ScenarioError(f"missing scenario asset: {path}") from error
    except json.JSONDecodeError as error:
        raise ScenarioError(f"invalid JSON in scenario asset: {path}") from error

    if not isinstance(value, dict):
        raise ScenarioError(f"{path.name} must contain a JSON object")
    return value


def _load_routes(data: dict[str, Any]) -> RouteGraph:
    raw_nodes = _required_object(data, "nodes", "routes")
    raw_routes = _required_object(data, "routes", "routes")
    raw_destinations = _required_list(data, "destinations", "routes")

    nodes: dict[str, Pose2D] = {}
    for name, value in raw_nodes.items():
        _validate_mapping_key(name, "routes.nodes")
        nodes[name] = _load_pose(value, f"routes.nodes.{name}")
    routes: dict[str, tuple[str, ...]] = {}
    for name, value in raw_routes.items():
        _validate_mapping_key(name, "routes.routes")
        if not isinstance(value, list) or not value:
            raise ScenarioError(f"routes.routes.{name} must be a non-empty array")
        route_nodes = tuple(
            _required_list_string(node, f"routes.routes.{name}[{index}]")
            for index, node in enumerate(value)
        )
        _validate_known_nodes(route_nodes, nodes, f"routes.routes.{name}")
        routes[name] = route_nodes

    destinations = tuple(
        _required_list_string(value, f"routes.destinations[{index}]")
        for index, value in enumerate(raw_destinations)
    )
    _validate_known_nodes(destinations, nodes, "routes.destinations")

    return RouteGraph(
        nodes=MappingProxyType(nodes),
        routes=MappingProxyType(routes),
        destinations=destinations,
    )


def _load_robots(
    data: dict[str, Any],
    routes: RouteGraph,
) -> tuple[ScenarioRobot, ...]:
    raw_robots = _required_list(data, "robots", "hotel_scenario")
    robots: list[ScenarioRobot] = []
    serials: set[str] = set()

    for index, value in enumerate(raw_robots):
        context = f"hotel_scenario.robots[{index}]"
        if not isinstance(value, dict):
            raise ScenarioError(f"{context} must be an object")
        serial_number = _required_string(value, "serialNumber", context)
        if serial_number in serials:
            raise ScenarioError(f"duplicate robot serialNumber: {serial_number}")
        serials.add(serial_number)

    for index, value in enumerate(raw_robots):
        context = f"hotel_scenario.robots[{index}]"
        if not isinstance(value, dict):
            raise ScenarioError(f"{context} must be an object")

        manufacturer = _required_string(value, "manufacturer", context)
        serial_number = _required_string(value, "serialNumber", context)

        robot_type = _required_string(value, "type", context)
        patrol_route = _required_string(value, "patrolRoute", context)
        if patrol_route not in routes.routes:
            raise ScenarioError(f"{context}.patrolRoute references unknown route: {patrol_route}")

        charger = _required_string(value, "charger", context)
        if charger not in routes.nodes:
            raise ScenarioError(f"{context}.charger references unknown route node: {charger}")

        try:
            identity = RobotIdentity(manufacturer, serial_number)
            initial_pose = _load_pose(
                _required_object(value, "initialPose", context),
                f"{context}.initialPose",
            )
        except (TypeError, ValueError) as error:
            raise ScenarioError(f"{context}: {error}") from error

        robots.append(
            ScenarioRobot(
                identity=identity,
                robot_type=robot_type,
                initial_pose=initial_pose,
                speed=_required_positive_number(value, "speed", context),
                color=_required_string(value, "color", context),
                charger=charger,
                patrol_route=patrol_route,
            )
        )

    return tuple(robots)


def _validate_map_geometry(data: dict[str, Any], expected_map_id: str) -> None:
    map_id = _required_string(data, "mapId", "map")
    if map_id != expected_map_id:
        raise ScenarioError(f"map.mapId must match hotel_scenario.mapId: {expected_map_id}")

    _required_positive_number(data, "width", "map")
    _required_positive_number(data, "height", "map")

    zones = _required_object(data, "zones", "map")
    for name, value in zones.items():
        _validate_mapping_key(name, "map.zones")
        if not isinstance(value, dict):
            raise ScenarioError(f"map.zones.{name} must be an object")
        for field_name in ("x", "y"):
            _required_number(value, field_name, f"map.zones.{name}")
        for field_name in ("width", "height"):
            _required_positive_number(value, field_name, f"map.zones.{name}")
        _required_string(value, "label", f"map.zones.{name}")


def _load_pose(value: Any, context: str) -> Pose2D:
    if not isinstance(value, dict):
        raise ScenarioError(f"{context} must be an object")
    try:
        return Pose2D(
            _required_number(value, "x", context),
            _required_number(value, "y", context),
            _required_number(value, "theta", context),
        )
    except (TypeError, ValueError) as error:
        raise ScenarioError(f"{context}: {error}") from error


def _validate_known_nodes(
    node_names: tuple[str, ...],
    nodes: Mapping[str, Pose2D],
    context: str,
) -> None:
    unknown_nodes = [node_name for node_name in node_names if node_name not in nodes]
    if unknown_nodes:
        raise ScenarioError(f"{context} references unknown node: {unknown_nodes[0]}")


def _required_object(value: dict[str, Any], key: str, context: str) -> dict[str, Any]:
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
    if not isinstance(result, str) or result == "":
        raise ScenarioError(f"{context}.{key} must be a non-empty string")
    return result


def _required_number(value: dict[str, Any], key: str, context: str) -> float:
    result = value.get(key)
    if (
        isinstance(result, bool)
        or not isinstance(result, (int, float))
        or not isfinite(result)
    ):
        raise ScenarioError(f"{context}.{key} must be a finite number")
    return float(result)


def _required_positive_number(value: dict[str, Any], key: str, context: str) -> float:
    result = _required_number(value, key, context)
    if result <= 0:
        raise ScenarioError(f"{context}.{key} must be positive")
    return result


def _required_list_string(value: Any, context: str) -> str:
    if not isinstance(value, str) or value == "":
        raise ScenarioError(f"{context} must be a non-empty string")
    return value


def _validate_mapping_key(value: Any, context: str) -> bool:
    if not isinstance(value, str) or value == "":
        raise ScenarioError(f"{context} keys must be non-empty strings")
    return True
