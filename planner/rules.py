from dataclasses import dataclass

from z3 import And, BoolRef, BoolVal, Distinct, Int, Or, RealVal, Sum

from planner.models import Plan, UserConstraints, Venue
from planner.timeutils import to_clock


@dataclass
class Rule:
    label: str          # e.g. "open_2"; used as the unsat-core tracking name
    name: str           # e.g. "Opening hours"
    stop: int | None    # 1-based stop number, None for whole-plan rules
    expr: BoolRef       # the Z3 constraint
    message: str        # human-readable explanation if this rule is violated


def travel_time(travel: dict, a: str, b: str) -> int | None:
    if a == b:
        return 0
    return travel.get((a, b))


def build_rules(
    plan: Plan,
    venues: dict[str, Venue],
    travel: dict[tuple[str, str], int],
    uc: UserConstraints,
) -> tuple[list[Rule], list[BoolRef]]:
    """Return (rules, facts).

    facts: untracked equalities that pin the Z3 variables to the plan's values.
    rules: tracked constraints, one per rule per stop.
    """
    rules: list[Rule] = []
    facts: list[BoolRef] = []
    ids = sorted(venues)
    idx = {vid: n for n, vid in enumerate(ids)}

    known: list[tuple[int, Venue]] = []       # (stop number, venue) for known venues
    prev: tuple[int, Venue] | None = None     # previous stop if its venue is known

    for i, stop in enumerate(plan.stops, start=1):
        a, d = Int(f"a_{i}"), Int(f"d_{i}")
        facts += [a == stop.arrive, d == stop.depart]

        venue = venues.get(stop.venue_id)
        if venue is None:
            rules.append(Rule(
                f"unknown_venue_{i}", "Known venue", i, BoolVal(False),
                f"Stop {i} uses venue '{stop.venue_id}', which is not in the dataset.",
            ))
            prev = None
            continue

        v = Int(f"v_{i}")
        facts.append(v == idx[venue.id])
        known.append((i, venue))
        label_name = f"Stop {i} ({venue.name})"

        # Rule 1: opening hours (visit must fit entirely inside ONE interval)
        intervals = venue.hours.get(uc.day, [])
        if intervals:
            expr = Or([And(a >= s, d <= e) for s, e in intervals])
            periods = ", ".join(f"{to_clock(s)}-{to_clock(e)}" for s, e in intervals)
            if stop.arrive < intervals[0][0]:
                msg = (f"{label_name} opens at {to_clock(intervals[0][0])} "
                       f"but arrival is {to_clock(stop.arrive)}. Open periods: {periods}.")
            else:
                msg = (f"{label_name} is not open for the whole visit "
                       f"{to_clock(stop.arrive)}-{to_clock(stop.depart)} on {uc.day}. "
                       f"Open periods: {periods}.")
        else:
            expr = BoolVal(False)
            msg = f"{label_name} is closed on {uc.day}."
        rules.append(Rule(f"open_{i}", "Opening hours", i, expr, msg))

        # Rule 2: minimum visit time
        min_visit = uc.min_visit.get(venue.type, 30)
        rules.append(Rule(
            f"dur_{i}", "Minimum visit", i, d - a >= min_visit,
            f"{label_name} visit is {stop.depart - stop.arrive} min "
            f"but at least {min_visit} min is required.",
        ))

        # Rule 3: travel time from the previous stop
        if prev is not None:
            pi, pvenue = prev
            prev_stop = plan.stops[pi - 1]
            t = travel_time(travel, pvenue.id, venue.id)
            if t is None:
                rules.append(Rule(
                    f"travel_{i}", "Travel time", i, BoolVal(False),
                    f"No travel time data between {pvenue.name} and {venue.name}.",
                ))
            else:
                earliest = prev_stop.depart + t
                rules.append(Rule(
                    f"travel_{i}", "Travel time", i, a >= Int(f"d_{pi}") + t,
                    f"Stop {pi} ends at {to_clock(prev_stop.depart)} and travel to stop {i} "
                    f"takes {t} min, so arrival cannot be before {to_clock(earliest)}, "
                    f"but the plan says {to_clock(stop.arrive)}.",
                ))

        # Rule 6: dietary needs (cafes only; unknown/None counts as not satisfied)
        if venue.type == "cafe" and uc.diet:
            missing = [k for k in uc.diet if venue.diet.get(k) is not True]
            rules.append(Rule(
                f"diet_{i}", "Dietary", i, BoolVal(not missing),
                f"{label_name} is not confirmed to offer: {', '.join(missing)}.",
            ))

        prev = (i, venue)

    # Rule 5: start and deadline
    if plan.stops:
        n = len(plan.stops)
        rules.append(Rule(
            "start", "Start time", None, Int("a_1") >= uc.start_after,
            f"The plan starts at {to_clock(plan.stops[0].arrive)} but the earliest "
            f"start is {to_clock(uc.start_after)}.",
        ))
        rules.append(Rule(
            "deadline", "Deadline", None, Int(f"d_{n}") <= uc.end_by,
            f"The plan ends at {to_clock(plan.stops[-1].depart)} but the deadline "
            f"is {to_clock(uc.end_by)}.",
        ))

    # Rule 4: budget (sum of estimated costs)
    total = sum(v.est_cost for _, v in known)
    cost_terms = [RealVal(str(v.est_cost)) for _, v in known]
    total_expr = Sum(cost_terms) if cost_terms else RealVal(0)
    rules.append(Rule(
        "budget_total", "Budget", None, total_expr <= RealVal(str(uc.budget)),
        f"Estimated total is ${total:.2f} but the budget is ${uc.budget:.2f}.",
    ))

    # Rule 7: counts per type
    for vtype, wanted, label in (
        ("bookstore", uc.num_bookstores, "count_bookstore"),
        ("cafe", uc.num_cafes, "count_cafe"),
    ):
        actual = sum(1 for _, v in known if v.type == vtype)
        rules.append(Rule(
            label, "Stop counts", None, BoolVal(actual == wanted),
            f"The plan has {actual} {vtype}(s) but {wanted} were requested.",
        ))

    # Rule 8: no repeated venues
    vars_ = [Int(f"v_{i}") for i, _ in known]
    repeated = sorted({v.name for _, v in known
                       if [x.id for _, x in known].count(v.id) > 1})
    rules.append(Rule(
        "distinct", "No repeats", None,
        Distinct(*vars_) if len(vars_) > 1 else BoolVal(True),
        f"These venues appear more than once: {', '.join(repeated)}.",
    ))

    return rules, facts
