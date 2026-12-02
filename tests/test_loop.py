import json

import pytest

from planner.data_loader import load_travel, load_venues
from planner.llm_client import MockLLM
from planner.loop import extract_json, run_loop
from planner.verifier import verify_plan

REQUEST = "Saturday, two bookstores and a coffee shop, under $40, done by 5pm"

PARSED = json.dumps({
    "day": "sat", "region": "orange county", "num_bookstores": 2, "num_cafes": 1,
    "budget": 40, "start_after": "09:00", "end_by": "17:00", "diet": [],
})

BAD_PLAN = json.dumps({"stops": [          # bk_005 opens at 10:00
    {"venue_id": "bk_005", "arrive": "09:00", "depart": "09:45"},
    {"venue_id": "ca_002", "arrive": "11:00", "depart": "11:30"},
    {"venue_id": "bk_004", "arrive": "12:00", "depart": "12:45"},
]})

GOOD_PLAN = json.dumps({"stops": [
    {"venue_id": "bk_005", "arrive": "10:00", "depart": "10:45"},
    {"venue_id": "ca_002", "arrive": "11:00", "depart": "11:30"},
    {"venue_id": "bk_004", "arrive": "12:00", "depart": "12:45"},
]})


@pytest.fixture(scope="module")
def venues():
    return load_venues()


@pytest.fixture(scope="module")
def travel():
    return load_travel()


def test_extract_json_handles_code_fences():
    assert extract_json('Sure!\n```json\n{"a": 1}\n```') == {"a": 1}


def test_repairs_after_feedback(venues, travel):
    llm = MockLLM([PARSED, BAD_PLAN, GOOD_PLAN])
    result = run_loop(llm, REQUEST, venues, travel)
    assert result.source == "llm"
    assert len(result.iterations) == 2
    assert "opens at 10:00 AM" in result.iterations[0].feedback
    # the second proposer prompt must contain the verifier's feedback
    assert "opens at 10:00 AM" in llm.calls[2][1]


def test_valid_first_try(venues, travel):
    result = run_loop(MockLLM([PARSED, GOOD_PLAN]), REQUEST, venues, travel)
    assert result.source == "llm" and len(result.iterations) == 1


def test_falls_back_to_z3_when_llm_keeps_failing(venues, travel):
    llm = MockLLM([PARSED, BAD_PLAN])           # repeats BAD_PLAN forever
    result = run_loop(llm, REQUEST, venues, travel, max_iterations=2)
    assert result.source == "z3_fallback"
    assert verify_plan(result.plan, venues, travel, result.constraints).valid


def test_garbage_reply_counts_as_failed_iteration(venues, travel):
    llm = MockLLM([PARSED, "I think you should visit some shops!", GOOD_PLAN])
    result = run_loop(llm, REQUEST, venues, travel)
    assert result.source == "llm"
    assert "not a valid plan" in result.iterations[0].feedback


def test_infeasible_request_reports_reasons(venues, travel):
    cheap = json.loads(PARSED) | {"budget": 1}
    llm = MockLLM([json.dumps(cheap), BAD_PLAN])
    result = run_loop(llm, REQUEST, venues, travel, max_iterations=1)
    assert result.plan is None and result.source == "none"
    assert any("budget" in reason for reason in result.failure_reasons)
