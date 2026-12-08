import argparse
import json
import math
import sys
from pathlib import Path

import pandas as pd

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from planner.areas import AREAS
from planner.osm_hours import parse_opening_hours

CSV_FILE = BASE_DIR / "data" / "processed" / "osm_places.csv"
DATA_DIR = BASE_DIR / "data"

# OSM has no prices, so these are documented assumptions (one drink + pastry; one paperback)
DEFAULT_COST = {"bookstore": 10.0, "cafe": 6.0}


def price_level(cost: float) -> int:
    if cost == 0:
        return 0
    if cost < 10:
        return 1
    if cost <= 20:
        return 2
    return 3


def is_missing(value) -> bool:
    return value is None or (isinstance(value, float) and math.isnan(value))


def yes_no_unknown(value):
    """OSM diet tag -> True / False / None (unknown)."""
    if is_missing(value):
        return None
    text = str(value).strip().lower()
    if text in ("yes", "only"):
        return True
    if text == "no":
        return False
    return None


def clock(minutes: int) -> str:
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def distance_km(lat1, lon1, lat2, lon2) -> float:
    d_lat, d_lon = math.radians(lat2 - lat1), math.radians(lon2 - lon1)
    a = (math.sin(d_lat / 2) ** 2
         + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(d_lon / 2) ** 2)
    return 2 * 6371.0 * math.asin(math.sqrt(a))


def build_area(places: pd.DataFrame, slug: str, config: dict, max_bookstores: int, max_cafes: int) -> None:
    near = places.copy()
    near["distance_km"] = near.apply(
        lambda row: distance_km(config["lat"], config["lon"], row["latitude"], row["longitude"]), axis=1
    )
    near = near[near["distance_km"] <= config["radius_km"]].sort_values("distance_km")
    available_books = int((near["venue_type"] == "bookstore").sum())
    available_cafes = int((near["venue_type"] == "cafe").sum())

    chosen = pd.concat([
        near[near["venue_type"] == "bookstore"].head(max_bookstores),
        near[near["venue_type"] == "cafe"].head(max_cafes),
    ])

    venues, counters = [], {"bookstore": 0, "cafe": 0}
    for _, row in chosen.iterrows():
        vtype = row["venue_type"]
        counters[vtype] += 1
        prefix = "bk" if vtype == "bookstore" else "ca"
        cost = DEFAULT_COST[vtype]

        vegan = yes_no_unknown(row.get("diet_vegan"))
        vegetarian = yes_no_unknown(row.get("diet_vegetarian"))
        if vegan is True:
            vegetarian = True            # vegan implies vegetarian (the data tests check this)

        venues.append({
            "id": f"osm_{prefix}_{counters[vtype]:03d}",
            "name": row["name"],
            "type": vtype,
            "lat": round(float(row["latitude"]), 6),
            "lon": round(float(row["longitude"]), 6),
            "hours": {
                day: [[clock(start), clock(end)] for start, end in intervals]
                for day, intervals in row["parsed_hours"].items()
            },
            "price_level": price_level(cost),
            "est_cost": cost,
            "diet": {
                "vegan": vegan,
                "vegetarian": vegetarian,
                "gluten_free": yes_no_unknown(row.get("diet_gluten_free")),
            },
            "indie": is_missing(row.get("brand")),   # heuristic: no brand tag = independent
            "source": "openstreetmap",
        })

    output = DATA_DIR / f"venues_api_{slug}.json"
    output.write_text(json.dumps(venues, indent=2, ensure_ascii=False), encoding="utf-8")
    warning = "   <-- few bookstores: consider a larger radius" if counters["bookstore"] < 4 else ""
    print(f"{config['label']:14} available: {available_books:3} bookstores, {available_cafes:3} cafes | "
          f"wrote {counters['bookstore']} + {counters['cafe']} -> {output.name}{warning}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--area", choices=list(AREAS), help="build one area (default: all)")
    parser.add_argument("--max-bookstores", type=int, default=10)
    parser.add_argument("--max-cafes", type=int, default=12)
    args = parser.parse_args()

    places = pd.read_csv(CSV_FILE)
    places["parsed_hours"] = places["opening_hours"].apply(parse_opening_hours)
    places = places[places["parsed_hours"].notna()].copy()
    places["venue_type"] = places["category"].map(lambda c: "bookstore" if c == "bookstore" else "cafe")
    print(f"Places with parseable hours: {len(places)}\n")

    for slug in ([args.area] if args.area else AREAS):
        build_area(places, slug, AREAS[slug], args.max_bookstores, args.max_cafes)


if __name__ == "__main__":
    main()
