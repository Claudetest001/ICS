from pathlib import Path
import re


ROOT = Path(__file__).parents[2]


def _service_names(compose_text: str) -> set[str]:
    return set(re.findall(r"^  ([A-Za-z0-9_-]+):$", compose_text, flags=re.MULTILINE))


def _service_block(compose_text: str, name: str) -> str:
    lines = compose_text.splitlines()
    start = lines.index(f"  {name}:")
    end = len(lines)
    for index in range(start + 1, len(lines)):
        if re.fullmatch(r"  [A-Za-z0-9_-]+:", lines[index]):
            end = index
            break
    return "\n".join(lines[start:end])


def test_compose_declares_hotel_services() -> None:
    compose_text = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    services = _service_names(compose_text)

    assert {"mqtt", "fleet-sim", "api", "web", "gazebo", "gazebo-gui"} <= services
    assert 'command: ["python", "-m", "ics_sim.multi_app"]' in _service_block(
        compose_text, "fleet-sim"
    )
    assert 'command: ["python", "-m", "ics_web.api"]' in _service_block(
        compose_text, "api"
    )
    assert '"127.0.0.1:1883:1883"' in _service_block(compose_text, "mqtt")
    assert '"127.0.0.1:8000:8000"' in _service_block(compose_text, "api")
    assert '"127.0.0.1:5173:80"' in _service_block(compose_text, "web")
    assert "ics_hotel.sdf" in _service_block(compose_text, "gazebo")
    assert "ics_hotel.sdf" in _service_block(compose_text, "gazebo-gui")
    assert "tty: true" in _service_block(compose_text, "gazebo")
    assert "stdin_open: true" in _service_block(compose_text, "gazebo")
    assert "tty: true" in _service_block(compose_text, "gazebo-gui")
    assert "stdin_open: true" in _service_block(compose_text, "gazebo-gui")


def test_docker_build_inputs_are_hardened() -> None:
    dockerignore = ROOT / ".dockerignore"
    assert dockerignore.exists()
    dockerignore_lines = {
        line.strip()
        for line in dockerignore.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.strip().startswith("#")
    }

    assert ".git" in dockerignore_lines
    assert ".agents" in dockerignore_lines
    assert ".codex" in dockerignore_lines
    assert "**/__pycache__/" in dockerignore_lines
    assert ".pytest_cache/" in dockerignore_lines
    assert "web/node_modules/" in dockerignore_lines
    assert "web/dist/" in dockerignore_lines
    assert ".venv/" in dockerignore_lines

    react_dockerfile = (ROOT / "docker/react/Dockerfile").read_text(encoding="utf-8")
    assert "RUN npm ci" in react_dockerfile
    assert "FROM nginx:" in react_dockerfile

    python_dockerfile = (ROOT / "docker/python/Dockerfile").read_text(
        encoding="utf-8"
    )
    assert "COPY sim/hotel ./sim/hotel" in python_dockerfile

    gazebo_dockerfile = (ROOT / "docker/gazebo/Dockerfile").read_text(
        encoding="utf-8"
    )
    assert "ics_hotel.sdf" in gazebo_dockerfile
