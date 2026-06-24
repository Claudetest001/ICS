import json
from importlib import resources
from pathlib import Path

import pytest

from ics_sim.scenario import (
    ScenarioError,
    default_hotel_scenario_dir,
    load_hotel_scenario,
)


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


def test_default_load_uses_packaged_resources_when_cwd_has_no_assets(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.chdir(tmp_path)

    package_dir = resources.files("ics_sim").joinpath("hotel")

    assert default_hotel_scenario_dir() == package_dir
    assert package_dir.joinpath("hotel_scenario.json").is_file()
    assert load_hotel_scenario().map_id == "hotel_l1"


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


def test_load_hotel_scenario_rejects_non_positive_robot_speed(
    tmp_path: Path,
) -> None:
    scenario_dir = _copy_hotel_scenario(tmp_path)
    scenario_data = json.loads((scenario_dir / "hotel_scenario.json").read_text())
    scenario_data["robots"][0]["speed"] = 0
    (scenario_dir / "hotel_scenario.json").write_text(
        json.dumps(scenario_data),
        encoding="utf-8",
    )

    with pytest.raises(ScenarioError, match="speed must be positive"):
        load_hotel_scenario(scenario_dir)


def test_load_hotel_scenario_rejects_non_positive_zone_dimensions(
    tmp_path: Path,
) -> None:
    scenario_dir = _copy_hotel_scenario(tmp_path)
    map_data = json.loads((scenario_dir / "map.json").read_text())
    map_data["zones"]["lobby"]["width"] = 0
    (scenario_dir / "map.json").write_text(
        json.dumps(map_data),
        encoding="utf-8",
    )

    with pytest.raises(ScenarioError, match="map.zones.lobby.width must be positive"):
        load_hotel_scenario(scenario_dir)


def _copy_hotel_scenario(target_dir: Path) -> Path:
    source_dir = ROOT / "sim" / "hotel"
    for filename in ("hotel_scenario.json", "routes.json", "map.json"):
        (target_dir / filename).write_text(
            (source_dir / filename).read_text(encoding="utf-8"),
            encoding="utf-8",
        )
    return target_dir
