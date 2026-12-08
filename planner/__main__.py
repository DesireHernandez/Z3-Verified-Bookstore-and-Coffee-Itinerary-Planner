import os
import re
import sys

from dotenv import load_dotenv
from planner.data_loader import load_dataset
from planner.llm_client import NRPClient
from planner.loop import run_loop
from planner.timeutils import to_clock
from planner.areas import AREAS, match_area
from planner.filters import detect_local_types, exclude_chains

DIET_WORDS = re.compile(r"vegan|vegetarian|gluten|dairy|keto|halal|kosher|allerg", re.IGNORECASE)
DIET_LABELS = {"vegan": "vegan", "vegetarian": "vegetarian", "gluten_free": "gluten-free"}
DATASET_AREA = {
    "api": "Los Angeles area (OpenStreetMap + OpenRouteService)",
    "hand": "Orange County (hand-written dataset)",
}

def choose_area(request_text: str) -> str:
    """Area named in the request, or from the AREA variable, or from a short menu."""
    area = (os.environ.get("AREA") or "").strip().lower() or match_area(request_text)
    if area in AREAS:
        return area
    keys = list(AREAS)
    print("Which area of Los Angeles County?")
    for number, key in enumerate(keys, start=1):
        print(f"  {number}. {AREAS[key]['label']}")
    try:
        choice = input("Enter a number: ").strip()
    except EOFError:
        choice = ""
    if choice.isdigit() and 1 <= int(choice) <= len(keys):
        return keys[int(choice) - 1]
    print(f"No valid choice; using {AREAS[keys[0]]['label']}.")
    return keys[0]

def diet_note(venue) -> str:
    """Dietary info is shown for the user's information only; it is never a filter."""
    if venue.type != "cafe":
        return ""
    confirmed = [label for key, label in DIET_LABELS.items() if venue.diet.get(key) is True]
    if confirmed:
        return f"   [dietary options listed: {', '.join(confirmed)}]"
    return "   [no dietary info listed]"


def main() -> None:
    load_dotenv()
    args = sys.argv[1:]
    local_types = set()
    if "--local-cafes" in args:
        args.remove("--local-cafes")
        local_types.add("cafe")
    if "--local-bookstores" in args:
        args.remove("--local-bookstores")
        local_types.add("bookstore")
    request_text = " ".join(args) or input("Describe your day: ")
    source = os.environ.get("DATA_SOURCE", "auto")
    if source == "auto" and "orange county" in request_text.lower():
        source = "hand"          # Orange County is covered by the hand-written dataset


    area = None if source == "hand" else choose_area(request_text)
    venues, travel, data_name = load_dataset(source, area)
    if data_name == "api":
        print(f"Dataset: {AREAS[area]['label']}, Los Angeles County (OpenStreetMap + OpenRouteService), {len(venues)} venues")
    else:
        print(f"Dataset: Orange County (hand-written), {len(venues)} venues")

    local_types |= detect_local_types(request_text)
    plan_venues = exclude_chains(venues, local_types)
    if local_types:
        removed = len(venues) - len(plan_venues)
        print(f"Local-only filter ({', '.join(sorted(local_types))}): excluded {removed} chain venue(s).")

    if DIET_WORDS.search(request_text):
        print("Note: dietary filters are not supported. Dietary info from the data is shown "
              "for cafes when available, but plans are not filtered by it.")

    try:
      result = run_loop(NRPClient(), request_text, plan_venues, travel)
    except ValueError as error:
        print(f"Could not understand the request: {error}")
        return

    print("\nParsed request:", result.constraints.model_dump() if result.constraints else None)
    for record in result.iterations:
        print(f"\n--- Iteration {record.iteration} ---")
        print(record.feedback)

    print("\n=== RESULT ===")
    if result.plan is None:
        print("No valid itinerary is possible:")
        for reason in result.failure_reasons:
            print(f"  - {reason}")
        return
    print(f"Source: {result.source}  (verified by Z3)")
    for number, stop in enumerate(result.plan.stops, start=1):
        venue = venues[stop.venue_id]
        print(f"{number}. {venue.name}: {to_clock(stop.arrive)} - {to_clock(stop.depart)}{diet_note(venue)}")


if __name__ == "__main__":
    main()
