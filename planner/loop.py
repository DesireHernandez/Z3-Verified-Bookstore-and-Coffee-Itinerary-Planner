import json
import re
from dataclasses import dataclass, field

from pydantic import ValidationError

from planner.llm_client import LLMClient
from planner.models import Plan, UserConstraints, Venue
from planner.prompts import PARSE_SYSTEM_PROMPT, PROPOSE_SYSTEM_PROMPT
from planner.synthesizer import synthesize
from planner.timeutils import to_clock
from planner.verifier import verify_plan


@dataclass
class IterationRecord:
    iteration: int
    plan: Plan | None
    feedback: str            # violations found (or a parsing problem); "OK" if valid


@dataclass
class LoopResult:
    plan: Plan | None
    source: str                              # "llm", "z3_fallback", or "none"
    constraints: UserConstraints | None
    iterations: list[IterationRecord] = field(default_factory=list)
    failure_reasons: list[str] = field(default_factory=list)


def extract_json(text: str) -> dict:
    """Pull a JSON object out of an LLM reply, ignoring code fences and chatter."""
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL)
    text = re.sub(r"```(?:json)?", "", text)
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end == -1:
        raise ValueError("no JSON object found in the reply")
    return json.loads(text[start : end + 1])


def parse_request(llm: LLMClient, request_text: str, max_attempts: int = 3) -> UserConstraints:
    last_error = ""
    for _ in range(max_attempts):
        prompt = request_text if not last_error else (
            f"{request_text}\n\nYour previous reply was invalid: {last_error}. Return valid JSON only."
        )
        try:
            data = extract_json(llm.complete(PARSE_SYSTEM_PROMPT, prompt))
            constraints = UserConstraints(**data)
            constraints = constraints.model_copy(update={"day": constraints.day.lower()[:3]})

            if constraints.budget <= 0:
                raise ValueError("no budget amount was found in the request (budget must be greater than 0)")
            if constraints.num_bookstores + constraints.num_cafes == 0:
                raise ValueError("at least one bookstore or cafe must be requested")
            if constraints.end_by <= constraints.start_after:
                raise ValueError("end_by must be later than start_after")
            return constraints
        except (ValueError, ValidationError, TypeError) as error:
            last_error = str(error)[:300]
    raise ValueError(f"could not parse the request: {last_error}")


def describe_venues(venues: dict[str, Venue], constraints: UserConstraints, travel: dict) -> str:
    """Compact text description of the data for the proposer prompt."""
    lines = ["VENUES OPEN ON THE REQUESTED DAY:"]
    for venue in venues.values():
        intervals = venue.hours.get(constraints.day)
        if not intervals:
            continue
        periods = ", ".join(f"{to_clock(s)}-{to_clock(e)}" for s, e in intervals)
        diet = [name for name, ok in venue.diet.items() if ok is True]
        lines.append(
            f"- {venue.id} | {venue.name} | {venue.type} | open {periods} | "
            f"est. cost ${venue.est_cost:.2f} | diet: {', '.join(diet) or 'none confirmed'}"
        )
    lines.append("\nTRAVEL TIMES (minutes, same both directions):")
    shown = set()
    for (from_id, to_id), minutes in sorted(travel.items()):
        if (to_id, from_id) not in shown and from_id in venues and to_id in venues:
            lines.append(f"- {from_id} <-> {to_id}: {minutes}")
            shown.add((from_id, to_id))
    return "\n".join(lines)


def run_loop(
    llm: LLMClient,
    request_text: str,
    venues: dict[str, Venue],
    travel: dict,
    max_iterations: int = 4,
) -> LoopResult:
    constraints = parse_request(llm, request_text)
    venue_text = describe_venues(venues, constraints, travel)
    constraint_text = (
        f"REQUEST: {request_text}\n"
        f"Parsed: day={constraints.day}, bookstores={constraints.num_bookstores}, "
        f"cafes={constraints.num_cafes}, budget=${constraints.budget}, "
        f"start no earlier than {to_clock(constraints.start_after)}, "
        f"finish by {to_clock(constraints.end_by)}, diet={constraints.diet or 'none'}, "
        f"minimum visit {constraints.min_visit} minutes."
    )

    iterations: list[IterationRecord] = []
    feedback = ""
    previous_reply = ""

    for iteration in range(1, max_iterations + 1):
        prompt = f"{constraint_text}\n\n{venue_text}"
        if feedback:
            prompt += (
                f"\n\nYOUR PREVIOUS PLAN:\n{previous_reply}\n\n"
                f"PROBLEMS FOUND BY THE VERIFIER:\n{feedback}\n\nReturn a corrected plan."
            )

        try:
            previous_reply = llm.complete(PROPOSE_SYSTEM_PROMPT, prompt)
        except Exception as error:      # timeout, rate limit, network problem
            iterations.append(IterationRecord(iteration, None, f"LLM call failed: {str(error)[:150]}"))
            continue

        try:
            plan = Plan(**extract_json(previous_reply))
        except (ValueError, ValidationError, TypeError) as error:
            feedback = f"Your reply was not a valid plan: {str(error)[:300]}"
            iterations.append(IterationRecord(iteration, None, feedback))
            continue

        verification = verify_plan(plan, venues, travel, constraints)
        if verification.valid:
            iterations.append(IterationRecord(iteration, plan, "OK"))
            return LoopResult(plan, "llm", constraints, iterations)

        feedback = verification.feedback_text()
        iterations.append(IterationRecord(iteration, plan, feedback))

    # The repair loop did not converge: let Z3 build a plan directly
    synthesis = synthesize(venues, travel, constraints)
    if synthesis.plan is not None:
        return LoopResult(synthesis.plan, "z3_fallback", constraints, iterations)
    return LoopResult(None, "none", constraints, iterations, synthesis.reasons)
