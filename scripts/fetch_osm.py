import json
import os
import sys
import time
import requests
import pandas as pd
from pathlib import Path


OVERPASS_URLS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",      # public mirrors; these can change,
    "https://overpass.private.coffee/api/interpreter",    # see the OSM wiki "Overpass API" page
]

# Project directory
BASE_DIR = Path(__file__).resolve().parent.parent

RAW_DIR = BASE_DIR / "data" / "raw"
PROCESSED_DIR = BASE_DIR / "data" / "processed"

RAW_DIR.mkdir(parents=True, exist_ok=True)
PROCESSED_DIR.mkdir(parents=True, exist_ok=True)

HEADERS = {"User-Agent": os.environ.get("OSM_CONTACT", "unknown")}

# Create the Overpass query

query = """
[out:json][timeout:180];

// California state boundary
area["ISO3166-2"="US-CA"]["admin_level"="4"]->.california;

// Orange County boundary
rel(area.california)
    ["boundary"="administrative"]
    ["admin_level"="6"]
    ["name"="Orange County"];
map_to_area->.orange;

// Los Angeles County boundary
rel(area.california)
    ["boundary"="administrative"]
    ["admin_level"="6"]
    ["name"="Los Angeles County"];
map_to_area->.losangeles;

// Collect bookstores and cafes
(
    // Orange County
    nwr["shop"="books"](area.orange);
    nwr["amenity"="cafe"](area.orange);
    nwr["cuisine"="coffee_shop"](area.orange);

    // Los Angeles County
    nwr["shop"="books"](area.losangeles);
    nwr["amenity"="cafe"](area.losangeles);
    nwr["cuisine"="coffee_shop"](area.losangeles);
);

out center;
"""

# Get the data: from the saved raw file (no network), or from Overpass with retries

raw_file = RAW_DIR / "osm_raw.json"

if "--from-raw" in sys.argv:
    print(f"Reading saved data from {raw_file} (no network)")
    data = json.loads(raw_file.read_text(encoding="utf-8"))
else:
    data = None
    for attempt in range(1, 4):
        for url in OVERPASS_URLS:
            try:
                print(f"Attempt {attempt}: {url}")
                response = requests.post(url, data={"data": query}, headers=HEADERS, timeout=240)
                print("HTTP status:", response.status_code)
                response.raise_for_status()
                data = response.json()
                break
            except (requests.exceptions.RequestException, ValueError) as error:
                print("  failed:", error)
        if data is not None:
            break
        wait = 30 * attempt
        print(f"All servers failed; waiting {wait} seconds before trying again...")
        time.sleep(wait)

    if data is None:
        raise SystemExit("Overpass is busy. Try again later, or run with --from-raw to use saved data.")

    with open(raw_file, "w", encoding="utf-8") as file:
        json.dump(data, file, indent=4, ensure_ascii=False)
    print(f"Raw data saved to: {raw_file}")

# Check for incomplete or failed Overpass queries
if data.get("remark"):
    raise SystemExit(f"Overpass warning: {data['remark']}")

elements = data["elements"]
print(f"Total OSM elements found: {len(elements)}")

# Parse the raw results
places = []

for element in elements:
    tags = element.get("tags", {})
    name = tags.get("name")    # extract the business name
    if not name:    # skip businesses without a name
        continue

    # Determine business category
    if tags.get("shop") == "books":
      category = "bookstore"
    elif "coffee_shop" in tags.get("cuisine", "").split(";"):
      category = "coffee_shop"
    elif tags.get("amenity") == "cafe":
      category = "cafe"
    else:
      continue

    # Extract coordinates
    # Nodes have direct latitude and longitude.
    # Ways and relations have center coordinates.
    if element["type"] == "node":
        latitude = element.get("lat")
        longitude = element.get("lon")
    else:
        center = element.get("center", {})
        latitude = center.get("lat")
        longitude = center.get("lon")

    # Skip locations without coordinates
    if latitude is None or longitude is None:
        continue

    # Extract opening hours
    opening_hours = tags.get("opening_hours")

    # Create a record for each business
    place = {
        "osm_id": f"{element['type']}/{element['id']}",
        "name": name,
        "category": category,
        "latitude": latitude,
        "longitude": longitude,
        "opening_hours": opening_hours,
        "website": tags.get(
            "website",
            tags.get("contact:website")
        ),
        "street_number": tags.get("addr:housenumber"),
        "street": tags.get("addr:street"),
        "city": tags.get("addr:city"),
        "hours_missing": not bool(opening_hours),
        "diet_vegan": tags.get("diet:vegan"),
        "diet_vegetarian": tags.get("diet:vegetarian"),
        "diet_gluten_free": tags.get("diet:gluten_free"),
        "brand": tags.get("brand"),
        "source": "OpenStreetMap"
    }

    places.append(place)

# Convert results into a DataFrame

columns = [
    "osm_id",
    "name",
    "category",
    "latitude",
    "longitude",
    "opening_hours",
    "website",
    "street_number",
    "street",
    "city",
    "hours_missing",
    "diet_vegan",
    "diet_vegetarian",
    "diet_gluten_free",
    "brand",
    "source"
]

df = pd.DataFrame(places, columns=columns)
df = df.drop_duplicates(subset=["osm_id"])
df = df.sort_values(
    by=["category", "name"]
).reset_index(drop=True)

# Save the processed dataset

csv_file = PROCESSED_DIR / "osm_places.csv"
df.to_csv(csv_file, index=False, encoding="utf-8-sig")
print(f"\nProcessed data saved to: {csv_file}")

# Display dataset summary

print("\n--- DATASET SUMMARY ---")

print(f"Total businesses: {len(df)}")

print("\nBusinesses by category:")
print(df["category"].value_counts())

print("\nBusinesses missing opening hours:")
print(df["hours_missing"].sum())

print("\nFirst five records:")
print(df.head().to_string(index=False))
