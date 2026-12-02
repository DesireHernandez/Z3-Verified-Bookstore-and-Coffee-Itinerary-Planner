from planner.data_loader import load_venues

def test_all_venues_load():
    venues = load_venues()
    assert len(venues) >= 8

def test_hours_are_minutes():
    for v in load_venues().values():
        for intervals in v.hours.values():
            for start, end in intervals:
                assert 0 <= start < end <= 1440

def test_vegan_implies_vegetarian():
    for v in load_venues().values():
        if v.diet.get("vegan") is True:
            assert v.diet.get("vegetarian") is True

def test_types_are_known():
    for v in load_venues().values():
        assert v.type in {"bookstore", "cafe"}
