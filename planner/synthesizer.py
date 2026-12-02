"""Solve mode: ask Z3 to BUILD a valid itinerary instead of checking one.

The same rules as the verifier are used, but venue choice and times are free
variables that Z3 must find values for.
"""
from dataclasses import dataclass, field

from z3 import (
    And, Bool, BoolVal, Distinct, If, Int, IntVal, Optimize, Or, RealVal, Solver, Sum, sat, unsat,
)

from planner.models import Plan, Stop, UserConstraints, Venue

# Numeric codes so Z3 can tell venue types apart
BOOKSTORE_CODE = 0
CAFE_CODE = 1

# If the plan is impossible, these explain which group of rules conflicted
CONFLICT_EXPLANATIONS = {
    "range": "internal venue-index constraint",
    "window": "the start time and deadline leave too little time for the requested stops",
    "counts": "the requested number of bookstores and cafes cannot be met",
    "distinct": "there are not enough different venues",
    "opening": "no combination of venues is open at workable times that day",
    "duration": "the minimum visit times do not fit",
    "travel": "travel times between venues do not fit the schedule",
    "budget": "the budget is too low for the requested stops",
    "diet": "no cafe in the data confirms the requested dietary options",
}


@dataclass
class SynthesisResult:
    plan: Plan | None
    reasons: list[str] = field(default_factory=list)   # Why no plan was possible


def pick_value_by_venue_index(venue_index_var, values_by_venue, default_value):
    """Build a Z3 expression that returns values_by_venue[venue_index_var].

    Z3 cannot index a Python list with a Z3 variable, so we build a chain:
    If(index == 0, values[0], If(index == 1, values[1], ... default)).
    """
    expr = default_value
    for venue_index in reversed(range(len(values_by_venue))):
        expr = If(venue_index_var == venue_index, values_by_venue[venue_index], expr)
    return expr


def synthesize(
    venues: dict[str, Venue],
    travel_minutes: dict[tuple[str, str], int],
    constraints: UserConstraints,
    timeout_ms: int = 10_000,
) -> SynthesisResult:
    # Fixed order so "venue number 3" always means the same venue
    venue_list = [venues[venue_id] for venue_id in sorted(venues)]
    num_stops = constraints.num_bookstores + constraints.num_cafes
    if num_stops == 0:
        return SynthesisResult(None, ["no stops were requested"])

    # ---- Free variables: what Z3 must decide for each stop --------------------
    chosen_venue = [Int(f"chosen_venue_{stop}") for stop in range(num_stops)]   # Index into venue_list
    arrival = [Int(f"arrival_{stop}") for stop in range(num_stops)]             # Minutes since midnight
    departure = [Int(f"departure_{stop}") for stop in range(num_stops)]

    # ---- Venue facts as Z3 constants (one entry per venue, same order as venue_list) ----
    venue_type_code = [
        IntVal(BOOKSTORE_CODE if venue.type == "bookstore" else CAFE_CODE) for venue in venue_list
    ]
    min_visit_minutes = [
        IntVal(constraints.min_visit.get(venue.type, 30)) for venue in venue_list
    ]
    estimated_cost = [RealVal(str(venue.est_cost)) for venue in venue_list]
    meets_all_diet_needs = [
        IntVal(1 if all(venue.diet.get(need) is True for need in constraints.diet) else 0)
        for venue in venue_list
    ]

    # ---- Rules, grouped by kind so an unsat core names the conflicting group ----
    rule_groups: dict[str, list] = {name: [] for name in CONFLICT_EXPLANATIONS}

    for stop in range(num_stops):
        # The chosen index must be a real venue
        rule_groups["range"] += [chosen_venue[stop] >= 0, chosen_venue[stop] < len(venue_list)]

        stop_type_code = pick_value_by_venue_index(chosen_venue[stop], venue_type_code, IntVal(BOOKSTORE_CODE))

        # Duration: stay exactly the minimum visit time for that venue type
        stay_minutes = pick_value_by_venue_index(chosen_venue[stop], min_visit_minutes, IntVal(30))
        rule_groups["duration"].append(departure[stop] - arrival[stop] == stay_minutes)

        # Opening hours: the visit must fit inside one open interval of the chosen venue
        open_options = [
            And(
                chosen_venue[stop] == venue_index,
                Or([
                    And(arrival[stop] >= open_time, departure[stop] <= close_time)
                    for open_time, close_time in venue.hours[constraints.day]
                ]),
            )
            for venue_index, venue in enumerate(venue_list)
            if venue.hours.get(constraints.day)          # Skip venues closed that day
        ]
        rule_groups["opening"].append(Or(open_options) if open_options else BoolVal(False))

        # Diet: if the stop is a cafe, it must meet every requested dietary need
        if constraints.diet:
            stop_meets_diet = pick_value_by_venue_index(chosen_venue[stop], meets_all_diet_needs, IntVal(0)) == 1
            rule_groups["diet"].append(Or(stop_type_code != CAFE_CODE, stop_meets_diet))

        # Travel: arrive no earlier than leaving the previous stop plus the drive
        if stop > 0:
            previous_stop = stop - 1
            drive_minutes = IntVal(9999)   # Pair missing from the matrix = effectively impossible
            for from_index, from_venue in enumerate(venue_list):
                for to_index, to_venue in enumerate(venue_list):
                    if from_index != to_index and (from_venue.id, to_venue.id) in travel_minutes:
                        drive_minutes = If(
                            And(chosen_venue[previous_stop] == from_index, chosen_venue[stop] == to_index),
                            IntVal(travel_minutes[(from_venue.id, to_venue.id)]),
                            drive_minutes,
                        )
            rule_groups["travel"].append(arrival[stop] >= departure[previous_stop] + drive_minutes)

    last_stop = num_stops - 1

    # Start time and deadline
    rule_groups["window"] += [
        arrival[0] >= constraints.start_after,
        departure[last_stop] <= constraints.end_by,
    ]

    # No venue used twice
    rule_groups["distinct"].append(Distinct(*chosen_venue) if num_stops > 1 else BoolVal(True))

    # Counts: bookstores must match; since total stops = bookstores + cafes, cafes match too
    bookstore_count = Sum([
        If(pick_value_by_venue_index(chosen_venue[stop], venue_type_code, IntVal(BOOKSTORE_CODE)) == BOOKSTORE_CODE, 1, 0)
        for stop in range(num_stops)
    ])
    rule_groups["counts"].append(bookstore_count == constraints.num_bookstores)

    # Budget: total estimated cost of all chosen venues
    total_cost = Sum([
        pick_value_by_venue_index(chosen_venue[stop], estimated_cost, RealVal(0))
        for stop in range(num_stops)
    ])
    rule_groups["budget"].append(total_cost <= RealVal(str(constraints.budget)))

    # ---- Stage 1: is any valid plan possible? (tracked, so we get an unsat core) ----
    feasibility_solver = Solver()
    feasibility_solver.set("timeout", timeout_ms)
    feasibility_solver.set("unsat_core", True)
    for group_name, group_rules in rule_groups.items():
        if group_rules:
            feasibility_solver.assert_and_track(And(group_rules), Bool(f"group_{group_name}"))

    check_result = feasibility_solver.check()
    if check_result == unsat:
        conflicting_groups = [str(label).removeprefix("group_") for label in feasibility_solver.unsat_core()]
        reasons = [CONFLICT_EXPLANATIONS[name] for name in conflicting_groups if name != "range"]
        return SynthesisResult(None, reasons or ["the constraints conflict"])
    if check_result != sat:
        return SynthesisResult(None, ["the solver timed out"])
    model = feasibility_solver.model()

    # ---- Stage 2: same rules, but minimize the finish time for a tidy plan ----
    optimizer = Optimize()
    optimizer.set("timeout", timeout_ms)
    for group_rules in rule_groups.values():
        for rule in group_rules:
            optimizer.add(rule)
    optimizer.minimize(departure[last_stop])
    if optimizer.check() == sat:
        model = optimizer.model()

    # ---- Read the answer back out of the model into a normal Plan ----
    stops = [
        Stop(
            venue_id=venue_list[model.eval(chosen_venue[stop], model_completion=True).as_long()].id,
            arrive=model.eval(arrival[stop], model_completion=True).as_long(),
            depart=model.eval(departure[stop], model_completion=True).as_long(),
        )
        for stop in range(num_stops)
    ]
    return SynthesisResult(Plan(stops=stops))
