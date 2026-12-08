from planner.areas import AREAS, match_area


def test_match_area_finds_names_and_aliases():
    assert match_area("Saturday in Pasadena, two bookstores") == "pasadena"
    assert match_area("a day in West Hollywood") == "hollywood"
    assert match_area("downtown Los Angeles please") == "downtown_la"


def test_match_area_returns_none_when_unknown():
    assert match_area("Saturday, two bookstores and a coffee shop") is None


def test_every_area_has_required_fields():
    for config in AREAS.values():
        assert {"label", "lat", "lon", "radius_km", "aliases"} <= set(config)
