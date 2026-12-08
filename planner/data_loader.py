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


API_VENUES_PATTERN = "venues_api_{area}.json"
API_TRAVEL_PATTERN = "travel_matrix_api_{area}.json"

def check_dataset(venues, travel) -> list[str]:
    """Return a list of problems; an empty list means the dataset is usable."""
    from itertools import combinations

    problems = []
    if sum(v.type == "bookstore" for v in venues.values()) < 2:
        problems.append("fewer than 2 bookstores")
    if sum(v.type == "cafe" for v in venues.values()) < 2:
        problems.append("fewer than 2 cafes")
    missing = [pair for pair in combinations(venues, 2) if pair not in travel]
    if missing:
        problems.append(f"{len(missing)} venue pairs have no travel time")
    return problems

def load_dataset(source: str = "auto", area: str | None = None):
    """Return (venues, travel, name). source: 'auto', 'api', or 'hand'.

    'auto' tries the cached dataset for the chosen area and falls back to the
    hand-written (Orange County) files if it is missing or inconsistent.
    """
    if source in ("auto", "api"):
        if not area:
            reason = "no area was selected"
        else:
            try:
                venues = load_venues(DATA_DIR / API_VENUES_PATTERN.format(area=area))
                travel = load_travel(DATA_DIR / API_TRAVEL_PATTERN.format(area=area))
                problems = check_dataset(venues, travel)
                reason = "; ".join(problems)
                if not problems:
                    return venues, travel, "api"
            except (OSError, ValueError, KeyError) as error:   # missing file, bad JSON, bad data
                reason = str(error)[:200]
        if source == "api":
            raise RuntimeError(f"API dataset is not usable: {reason}")
        print(f"[data] API dataset not used ({reason}); falling back to hand-written data.")
    return load_venues(), load_travel(), "hand"
