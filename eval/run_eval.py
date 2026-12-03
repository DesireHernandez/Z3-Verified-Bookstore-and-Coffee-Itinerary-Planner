import csv
import time
from pathlib import Path

from dotenv import load_dotenv

from planner.data_loader import load_travel, load_venues
from planner.llm_client import NRPClient
from planner.loop import run_loop
from planner.synthesizer import synthesize
from planner.verifier import verify_plan

REQUESTS = [
    "Saturday, two bookstores and a coffee shop, under $40, done by 5pm",
    "Sunday, one bookstore and one coffee shop, under $25, between 10am and 3pm",
    "Monday, two bookstores and a coffee shop, under $40, done by 5pm",
    "Saturday, two bookstores and a vegan coffee shop, under $50, done by 4pm",
    "Saturday, one bookstore and a vegan gluten-free coffee shop, under $30, done by 1pm",
    "Friday, three bookstores and one coffee shop, under $60, done by 6pm",
    "Saturday, two bookstores and two coffee shops, under $45, done by 3pm",
    "Sunday, one bookstore and one gluten-free coffee shop, under $20, start at 9am, done by noon",
    "Tuesday, one bookstore and one coffee shop, under $20, done by 2pm",
    "Saturday, start at 1pm, one bookstore and one coffee shop, under $30, done by 5pm",
    # Deliberately impossible requests: the right answer is an explanation, not a plan
    "Saturday, two bookstores and a coffee shop, under $5, done by 5pm",
    "Saturday, three bookstores and two coffee shops, done by 11am, under $100",
    # Showing that the loop in planner/loop.py can fix a plan that violates constraints
    "Saturday, start at 11am, two bookstores and a coffee shop, under $40, done by 2pm",
    "Sunday, two bookstores and a vegan gluten-free coffee shop, under $25, between 9am and 1pm",
    "Friday, one bookstore and one coffee shop, under $12, start at 3pm, done by 6pm",
    "Monday, three bookstores, under $30, done by 4pm",
]

RESULTS_DIR = Path(__file__).resolve().parent / "results"
CSV_COLUMNS = [
    "request", "parse_ok", "llm_only_valid", "loop_valid_llm_plan", "iterations",
    "final_source", "final_valid", "z3_alone_valid", "z3_alone_reasons",
    "most_common_violation", "seconds",
]


def violation_labels(plan, venues, travel, constraints) -> list[str]:
    if plan is None:
        return ["invalid_plan_format"]
    return [violation.label.rstrip("_0123456789") for violation in verify_plan(plan, venues, travel, constraints).violations]


def main() -> None:
    load_dotenv()
    venues, travel = load_venues(), load_travel()
    llm = NRPClient()
    rows = []

    for request_text in REQUESTS:
        print(f"Running: {request_text}")
        started = time.perf_counter()
        row = {column: "" for column in CSV_COLUMNS}
        row["request"] = request_text
        try:
            result = run_loop(llm, request_text, venues, travel, max_iterations=4)
        except Exception as error:                       # parse failure or API problem
            row.update(parse_ok=False, most_common_violation=f"ERROR: {str(error)[:80]}")
            rows.append(row)
            continue

        row["parse_ok"] = True
        first = result.iterations[0] if result.iterations else None
        row["llm_only_valid"] = bool(first and first.feedback == "OK")
        row["loop_valid_llm_plan"] = result.source == "llm"
        row["iterations"] = len(result.iterations)
        row["final_source"] = result.source
        row["final_valid"] = result.plan is not None

        # Z3 alone, on the same parsed constraints
        synthesis = synthesize(venues, travel, result.constraints)
        row["z3_alone_valid"] = (
            synthesis.plan is not None
            and verify_plan(synthesis.plan, venues, travel, result.constraints).valid
        )
        row["z3_alone_reasons"] = "; ".join(synthesis.reasons)

        # Which rules did the LLM's FIRST plan break?
        if first and first.feedback != "OK":
            labels = violation_labels(first.plan, venues, travel, result.constraints)
            row["most_common_violation"] = ", ".join(sorted(set(labels)))

        row["seconds"] = round(time.perf_counter() - started, 1)
        rows.append(row)

    RESULTS_DIR.mkdir(exist_ok=True)
    with open(RESULTS_DIR / "eval.csv", "w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)

    parsed = [r for r in rows if r["parse_ok"] is True]
    total = len(parsed) or 1
    print("\n=== SUMMARY ===")
    print(f"Requests parsed:            {len(parsed)}/{len(rows)}")
    print(f"LLM-only valid (1st try):   {sum(r['llm_only_valid'] for r in parsed)}/{total}")
    print(f"LLM + Z3 loop valid (LLM):  {sum(r['loop_valid_llm_plan'] for r in parsed)}/{total}")
    print(f"Final valid (loop+fallback):{sum(r['final_valid'] for r in parsed)}/{total}")
    print(f"Z3 alone valid:             {sum(r['z3_alone_valid'] for r in parsed)}/{total}")
    print("Results saved to eval/results/eval.csv")


if __name__ == "__main__":
    main()
