import math
import sys
from pathlib import Path

import pandas as pd

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))
from planner.osm_hours import parse_opening_hours

CENTERS = {
    "Fullerton":      (33.8829, -117.8869),
    "Costa Mesa":     (33.6411, -117.9187),
    "Long Beach":     (33.7701, -118.1937),
    "Downtown LA":    (34.0522, -118.2437),
    "Pasadena":       (34.1478, -118.1445),
    "Santa Monica":   (34.0195, -118.4912),
    "Hollywood":      (34.0928, -118.3287),
}


def distance_km(lat1, lon1, lat2, lon2):
    d_lat, d_lon = math.radians(lat2 - lat1), math.radians(lon2 - lon1)
    a = math.sin(d_lat / 2) ** 2 + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(d_lon / 2) ** 2
    return 2 * 6371.0 * math.asin(math.sqrt(a))


df = pd.read_csv(BASE_DIR / "data" / "processed" / "osm_places.csv")
df["parsed"] = df["opening_hours"].apply(parse_opening_hours)
df = df[df["parsed"].notna()].copy()
df["is_bookstore"] = df["category"] == "bookstore"
df["has_diet"] = df[["diet_vegan", "diet_vegetarian", "diet_gluten_free"]].notna().any(axis=1)

print(f"{'center':14} {'radius':>6} {'bookstores':>10} {'cafes':>6} {'cafes w/ diet':>14}")
for name, (lat, lon) in CENTERS.items():
    df["d"] = df.apply(lambda r: distance_km(lat, lon, r["latitude"], r["longitude"]), axis=1)
    for radius in (10, 15, 25):
        near = df[df["d"] <= radius]
        books = int(near["is_bookstore"].sum())
        cafes = int((~near["is_bookstore"]).sum())
        diet = int(((~near["is_bookstore"]) & near["has_diet"]).sum())
        print(f"{name:14} {radius:>5}k {books:>10} {cafes:>6} {diet:>14}")
