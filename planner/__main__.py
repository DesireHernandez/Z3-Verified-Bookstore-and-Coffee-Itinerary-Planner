import sys

from dotenv import load_dotenv

from planner.data_loader import load_travel, load_venues
from planner.llm_client import NRPClient
from planner.loop import run_loop
from planner.timeutils import to_clock


def main() -> None:
    load_dotenv()
    request_text = " ".join(sys.argv[1:]) or input("Describe your day: ")
    venues, travel = load_venues(), load_travel()

    try:
        result = run_loop(NRPClient(), request_text, venues, travel)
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
        print(f"{number}. {venue.name}: {to_clock(stop.arrive)} - {to_clock(stop.depart)}")


if __name__ == "__main__":
    main()
