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
