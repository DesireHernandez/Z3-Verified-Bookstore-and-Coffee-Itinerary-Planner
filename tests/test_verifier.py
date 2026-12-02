import pytest

from planner.data_loader import load_travel, load_venues
from planner.models import Plan, Stop, UserConstraints
from planner.verifier import verify_plan


@pytest.fixture(scope="module")
def venues():
    return load_venues()


@pytest.fixture(scope="module")
def travel():
    return load_travel()


@pytest.fixture
def uc():
    # Saturday, 2 bookstores + 1 cafe, $40, 9:00 AM to 5:00 PM
    return UserConstraints(
        day="sat", num_bookstores=2, num_cafes=1, budget=40,
        start_after=540, end_by=1020,
    )


def make_plan(*stops):
    return Plan(stops=[Stop(venue_id=v, arrive=a, depart=d) for v, a, d in stops])


def labels(result):
    return {v.label for v in result.violations}


GOOD = [("bk_005", 600, 645), ("ca_002", 660, 690), ("bk_004", 720, 765)]


def test_valid_plan(venues, travel, uc):
    result = verify_plan(make_plan(*GOOD), venues, travel, uc)
    assert result.valid, result.feedback_text()


def test_closed_on_monday(venues, travel, uc):
    uc = uc.model_copy(update={"day": "mon", "num_bookstores": 1, "num_cafes": 0})
    result = verify_plan(make_plan(("bk_001", 600, 660)), venues, travel, uc)
    assert labels(result) == {"open_1"}


def test_arrives_before_opening(venues, travel, uc):
    uc = uc.model_copy(update={"num_bookstores": 1, "num_cafes": 0})
    result = verify_plan(make_plan(("bk_005", 540, 600)), venues, travel, uc)
    assert labels(result) == {"open_1"}
    assert "opens at 10:00 AM but arrival is 9:00 AM" in result.violations[0].message


def test_lunch_break_straddle_invalid(venues, travel, uc):
    uc = uc.model_copy(update={"num_bookstores": 1, "num_cafes": 0})
    # Lido on Saturday: 9:00-11:30 and 12:00-18:00. 11:15-12:15 spans the gap.
    result = verify_plan(make_plan(("bk_004", 675, 735)), venues, travel, uc)
    assert labels(result) == {"open_1"}


@pytest.mark.parametrize("arrive,depart", [(600, 690), (720, 780)])
def test_lunch_break_boundaries_valid(venues, travel, uc, arrive, depart):
    uc = uc.model_copy(update={"num_bookstores": 1, "num_cafes": 0})
    result = verify_plan(make_plan(("bk_004", arrive, depart)), venues, travel, uc)
    assert result.valid, result.feedback_text()


def test_visit_ending_inside_break_invalid(venues, travel, uc):
    uc = uc.model_copy(update={"num_bookstores": 1, "num_cafes": 0})
    result = verify_plan(make_plan(("bk_004", 690, 720)), venues, travel, uc)
    assert labels(result) == {"open_1"}


def test_visit_too_short(venues, travel, uc):
    uc = uc.model_copy(update={"num_bookstores": 1, "num_cafes": 0})
    result = verify_plan(make_plan(("bk_005", 600, 610)), venues, travel, uc)
    assert labels(result) == {"dur_1"}


def test_travel_time_violation(venues, travel, uc):
    uc = uc.model_copy(update={"num_bookstores": 1, "num_cafes": 1})
    # bk_005 -> ca_002 takes 9 min: leaving 10:45, earliest arrival is 10:54
    result = verify_plan(
        make_plan(("bk_005", 600, 645), ("ca_002", 650, 690)), venues, travel, uc
    )
    assert labels(result) == {"travel_2"}
    assert "10:54 AM" in result.violations[0].message


def test_budget_violation(venues, travel, uc):
    uc = uc.model_copy(update={"num_bookstores": 1, "num_cafes": 1, "budget": 20})
    # bk_004 ($12) + ca_001 ($12) = $24 > $20
    result = verify_plan(
        make_plan(("bk_004", 600, 660), ("ca_001", 675, 705)), venues, travel, uc
    )
    assert labels(result) == {"budget_total"}


def test_diet_violation(venues, travel, uc):
    uc = uc.model_copy(update={"num_bookstores": 1, "num_cafes": 1, "diet": ["vegan"]})
    result = verify_plan(
        make_plan(("bk_005", 600, 645), ("ca_002", 660, 690)), venues, travel, uc
    )
    assert labels(result) == {"diet_2"}


def test_unknown_diet_is_not_satisfied(venues, travel, uc):
    uc = uc.model_copy(update={"num_bookstores": 0, "num_cafes": 1, "diet": ["vegan"]})
    result = verify_plan(make_plan(("ca_005", 600, 660)), venues, travel, uc)
    assert labels(result) == {"diet_1"}


def test_vegan_gluten_free_cafe_passes(venues, travel, uc):
    uc = uc.model_copy(update={
        "num_bookstores": 0, "num_cafes": 1, "diet": ["vegan", "gluten_free"],
    })
    result = verify_plan(make_plan(("ca_004", 600, 660)), venues, travel, uc)
    assert result.valid, result.feedback_text()


def test_wrong_count(venues, travel, uc):
    uc = uc.model_copy(update={"num_cafes": 2})
    result = verify_plan(make_plan(*GOOD), venues, travel, uc)
    assert labels(result) == {"count_cafe"}


def test_repeated_venue(venues, travel, uc):
    uc = uc.model_copy(update={"num_bookstores": 2, "num_cafes": 0})
    result = verify_plan(
        make_plan(("bk_005", 600, 645), ("bk_005", 645, 690)), venues, travel, uc
    )
    assert labels(result) == {"distinct"}


def test_unknown_venue(venues, travel, uc):
    uc = uc.model_copy(update={"num_bookstores": 0, "num_cafes": 0})
    result = verify_plan(make_plan(("bk_999", 600, 660)), venues, travel, uc)
    assert "unknown_venue_1" in labels(result)


def test_deadline_violation(venues, travel, uc):
    uc = uc.model_copy(update={"end_by": 700})
    result = verify_plan(make_plan(*GOOD), venues, travel, uc)
    assert labels(result) == {"deadline"}


def test_start_violation(venues, travel, uc):
    uc = uc.model_copy(update={"start_after": 630})
    result = verify_plan(make_plan(*GOOD), venues, travel, uc)
    assert labels(result) == {"start"}


def test_all_violations_reported_not_just_one(venues, travel, uc):
    # Two independent problems: arrives before opening AND over budget
    uc = uc.model_copy(update={"num_bookstores": 1, "num_cafes": 1, "budget": 10})
    result = verify_plan(
        make_plan(("bk_004", 480, 540), ("ca_001", 570, 630)), venues, travel, uc
    )
    assert {"open_1", "budget_total"} <= labels(result)
