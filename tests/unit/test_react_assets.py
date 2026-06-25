from pathlib import Path


ROOT = Path(__file__).parents[2]


def test_react_app_declares_expected_api_routes() -> None:
    app = (ROOT / "web" / "src" / "api.ts").read_text(encoding="utf-8")

    assert "/api/robots" in app
    assert "/api/map" in app
    assert "/api/robots/${serialNumber}/navigate" in app


def test_react_api_default_uses_browser_host() -> None:
    app = (ROOT / "web" / "src" / "api.ts").read_text(encoding="utf-8")

    assert "window.location.hostname" in app
    assert "VITE_API_BASE" in app
    assert "http://localhost:8000" not in app
    assert "replace(/\\/$/, '')" in app


def test_react_components_include_hotel_map_and_robot_panel() -> None:
    app = (ROOT / "web" / "src" / "App.tsx").read_text(encoding="utf-8")

    assert "HotelMap" in app
    assert "RobotPanel" in app
    assert "TaskControls" in app
