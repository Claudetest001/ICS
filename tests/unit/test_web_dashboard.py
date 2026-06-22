from ics_vda.bridge import _default_schema_dir
from ics_web.app import DashboardState, render_index


def _state(x: float = 1.25, y: float = 2.5) -> dict:
    return {
        "manufacturer": "ICS",
        "serialNumber": "robot-1",
        "orderId": "order-1",
        "lastNodeId": "goal",
        "nodeStates": [],
        "edgeStates": [],
        "mobileRobotPosition": {
            "x": x,
            "y": y,
            "theta": 0.5,
            "mapId": "L1",
            "localized": True,
        },
    }


def test_dashboard_state_returns_robot_summary_defensively() -> None:
    dashboard = DashboardState()
    dashboard.update(_state())

    robots = dashboard.robots()
    robots[0]["position"]["x"] = 99.0

    assert dashboard.robots() == [
        {
            "identity": "ICS/robot-1",
            "manufacturer": "ICS",
            "serialNumber": "robot-1",
            "orderId": "order-1",
            "lastNodeId": "goal",
            "position": {
                "x": 1.25,
                "y": 2.5,
                "theta": 0.5,
                "mapId": "L1",
                "localized": True,
            },
            "nodeStates": [],
            "edgeStates": [],
        }
    ]


def test_render_index_contains_map_canvas_and_api_hooks() -> None:
    html = render_index()

    assert "<title>ICS AMR Dashboard</title>" in html
    assert "fetch('/api/robots')" in html
    assert "fetch('/api/demo/navigate'" in html
    assert "robot-marker" in html


def test_default_schema_dir_prefers_container_working_directory(
    tmp_path, monkeypatch
) -> None:
    schema_dir = tmp_path / "schemas" / "vda5050" / "v3"
    schema_dir.mkdir(parents=True)
    monkeypatch.chdir(tmp_path)

    assert _default_schema_dir() == schema_dir
