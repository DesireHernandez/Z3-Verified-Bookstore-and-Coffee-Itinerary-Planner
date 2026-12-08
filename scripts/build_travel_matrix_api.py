import argparse
import json
import math
import os
import sys
import time
from datetime import date
from pathlib import Path

import requests
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))
from planner.areas import AREAS

DATA_DIR = BASE_DIR / "data"
load_dotenv()


def build_area(slug: str) -> None:
    venues_file = DATA_DIR / f"venues_api_{slug}.json"
    if not venues_file.exists():
        print(f"{slug}: {venues_file.name} not found; run build_venues_api.py first")
        return
    venues = json.loads(venues_file.read_text(encoding="utf-8"))
    venue_ids = [v["id"] for v in venues]
    locations = [[v["lon"], v["lat"]] for v in venues]    # ORS wants [longitude, latitude]

    response = requests.post(
        "https://api.heigit.org/openrouteservice/v2/matrix/driving-car",
        headers={"Authorization": os.environ["ORS_API_KEY"].strip(), "Content-Type": "application/json"},
        json={"locations": locations, "metrics": ["duration"]},
        timeout=60,
    )
    if not response.ok:
        print(f"{slug}: ORS failed with HTTP {response.status_code}: {response.text[:300]}")
        return

    durations = response.json()["durations"]    # seconds, N x N (None = unreachable)
    pairs, skipped = {}, 0
    for i in range(len(venue_ids)):
        for j in range(i + 1, len(venue_ids)):
            candidates = [x for x in (durations[i][j], durations[j][i]) if x is not None]
            if not candidates:
                skipped += 1
                continue
            # one symmetric value per pair: the slower direction, rounded up to whole minutes
            pairs[f"{venue_ids[i]}|{venue_ids[j]}"] = max(1, math.ceil(max(candidates) / 60))

    output = DATA_DIR / f"travel_matrix_api_{slug}.json"
    output.write_text(json.dumps({
        "driving": pairs,
        "_meta": {"source": "openrouteservice driving-car", "date": str(date.today()),
                  "note": "typical road travel time, not traffic-aware; slower direction used"},
    }, indent=2), encoding="utf-8")
    slowest = max(pairs.values()) if pairs else 0
    print(f"{AREAS[slug]['label']:14} {len(pairs)} pairs ({skipped} unreachable), slowest {slowest} min -> {output.name}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--area", choices=list(AREAS), help="build one area (default: all)")
    args = parser.parse_args()
    for slug in ([args.area] if args.area else AREAS):
        build_area(slug)
        time.sleep(2)   # stay under the rate limit


if __name__ == "__main__":
    main()
