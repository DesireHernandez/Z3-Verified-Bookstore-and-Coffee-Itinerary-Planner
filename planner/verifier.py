from dataclasses import dataclass, field

from z3 import Bool, Solver, sat

from planner.models import Plan, UserConstraints, Venue
from planner.rules import build_rules


@dataclass
class Violation:
    label: str
    rule: str
    stop: int | None
    message: str


@dataclass
class VerificationResult:
    valid: bool
    violations: list[Violation] = field(default_factory=list)

    def feedback_text(self) -> str:
        """Plain-text version to send back to the LLM."""
        if self.valid:
            return "The plan satisfies all constraints."
        return "\n".join(f"- {v.message}" for v in self.violations)


def verify_plan(
    plan: Plan,
    venues: dict[str, Venue],
    travel: dict[tuple[str, str], int],
    uc: UserConstraints,
) -> VerificationResult:
    rules, facts = build_rules(plan, venues, travel, uc)
    active = list(rules)
    violations = []

    while True:
        solver = Solver()
        solver.set("unsat_core", True)
        for fact in facts:
            solver.add(fact)
        for r in active:
            solver.assert_and_track(r.expr, Bool(r.label))

        if solver.check() == sat:
            break

        core = {str(c) for c in solver.unsat_core()}
        bad = [r for r in active if r.label in core]
        if not bad:          # defensive: avoid an infinite loop
            break
        violations.extend(bad)
        active = [r for r in active if r.label not in core]

    violations.sort(key=lambda r: (r.stop if r.stop is not None else 10_000, r.label))
    return VerificationResult(
        valid=not violations,
        violations=[Violation(r.label, r.name, r.stop, r.message) for r in violations],
    )
