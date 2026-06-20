"""Download the pinned VDA5050 v3 JSON schemas."""

from pathlib import Path
from urllib.request import urlopen


COMMIT = "ea7c62a34a35cc5a61ddbe48d84e246870718b45"
TOPICS = (
    "connection",
    "factsheet",
    "instantActions",
    "order",
    "state",
    "visualization",
)
BASE_URL = f"https://raw.githubusercontent.com/VDA5050/VDA5050/{COMMIT}/json_schemas"
SCHEMA_DIR = Path(__file__).resolve().parents[1] / "schemas" / "vda5050" / "v3"


def main() -> None:
    SCHEMA_DIR.mkdir(parents=True, exist_ok=True)
    for topic in TOPICS:
        with urlopen(f"{BASE_URL}/{topic}.schema", timeout=30) as response:
            content = response.read()
        (SCHEMA_DIR / f"{topic}.schema").write_bytes(content)


if __name__ == "__main__":
    main()
