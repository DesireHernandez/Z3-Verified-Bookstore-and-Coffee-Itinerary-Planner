from itertools import combinations

from planner.data_loader import load_travel, load_venues


def test_all_pairs_present_and_symmetric():
    venues = load_venues()
    travel = load_travel()
    for a, b in combinations(venues, 2):
        assert (a, b) in travel
        assert travel[(a, b)] == travel[(b, a)]


def test_far_venue_is_far():
    travel = load_travel()
    others = [v for v in load_venues() if v != "ca_005"]
    assert all(travel[("ca_005", o)] >= 60 for o in others)
