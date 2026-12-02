import json
from pathlib import Path
from planner.models import Venue

DATA_DIR = Path(__file__).resolve().parent.parent / "data"


def load_venues(path: Path | None = None) -> dict[str, Venue]:
    path = path or DATA_DIR / "venues.json"
    with open(path, encoding="utf-8") as f:
        raw = json.load(f)
    return {v["id"]: Venue(**v) for v in raw}
