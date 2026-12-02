# planner/data_loader.py
import json
from pathlib import Path

from planner.models import Venue

DATA_DIR = Path(__file__).resolve().parent.parent / "data"


def load_venues(path: Path | None = None) -> dict[str, Venue]:
    path = path or DATA_DIR / "venues.json"
    with open(path, encoding="utf-8") as f:
        raw = json.load(f)
    return {v["id"]: Venue(**v) for v in raw}


def load_travel(path: Path | None = None, mode: str = "driving") -> dict[tuple[str, str], int]:
    path = path or DATA_DIR / "travel_matrix.json"
    with open(path, encoding="utf-8") as f:
        raw = json.load(f)
    out: dict[tuple[str, str], int] = {}
    for key, minutes in raw[mode].items():
        a, b = key.split("|")
        out[(a, b)] = minutes
        out[(b, a)] = minutes
    return out
