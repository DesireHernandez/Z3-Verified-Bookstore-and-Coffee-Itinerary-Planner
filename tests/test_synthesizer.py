import pytest

from planner.data_loader import load_travel, load_venues
from planner.models import UserConstraints
from planner.synthesizer import synthesize
from planner.verifier import verify_plan


@pytest.fixture(scope="module")
def venues():
    return load_venues()


@pytest.fixture(scope="module")
def travel():
    return load_travel()


@pytest.fixture
def uc():
    return UserConstraints(
        day="sat", num_bookstores=2, num_cafes=1, budget=40,
        start_after=540, end_by=1020,
    )


def test_synthesized_plan_passes_verifier(venues, travel, uc):
    result = synthesize(venues, travel, uc)
    assert result.plan is not None, result.reasons
    check = verify_plan(result.plan, venues, travel, uc)
    assert check.valid, check.feedback_text()


def test_vegan_gluten_free_picks_the_only_matching_cafe(venues, travel, uc):
    uc = uc.model_copy(update={"diet": ["vegan", "gluten_free"]})
    result = synthesize(venues, travel, uc)
    assert result.plan is not None, result.reasons
    assert "ca_004" in [s.venue_id for s in result.plan.stops]
    assert verify_plan(result.plan, venues, travel, uc).valid


def test_avoids_venues_closed_on_monday(venues, travel, uc):
    uc = uc.model_copy(update={"day": "mon"})
    result = synthesize(venues, travel, uc)
    assert result.plan is not None, result.reasons
    ids = {s.venue_id for s in result.plan.stops}
    assert not ids & {"bk_001", "bk_003"}
    assert verify_plan(result.plan, venues, travel, uc).valid


def test_impossible_budget_explains_why(venues, travel, uc):
    uc = uc.model_copy(update={"budget": 1})
    result = synthesize(venues, travel, uc)
    assert result.plan is None
    assert any("budget" in r for r in result.reasons)


def test_impossible_deadline_returns_no_plan(venues, travel, uc):
    uc = uc.model_copy(update={"end_by": 560})   # 9:20 AM: too early for 3 stops
    result = synthesize(venues, travel, uc)
    assert result.plan is None
    assert result.reasons
