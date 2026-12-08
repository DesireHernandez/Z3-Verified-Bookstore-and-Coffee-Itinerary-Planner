import pytest

from planner import data_loader
from planner.areas import AREAS


def test_falls_back_to_hand_written_data(monkeypatch):
    monkeypatch.setattr(data_loader, "API_VENUES_PATTERN", "does_not_exist_{area}.json")
    venues, travel, name = data_loader.load_dataset("auto", "hollywood")
    assert name == "hand" and "bk_001" in venues


def test_falls_back_when_no_area_is_given():
    _, _, name = data_loader.load_dataset("auto", None)
    assert name == "hand"


def test_api_mode_refuses_to_fall_back(monkeypatch):
    monkeypatch.setattr(data_loader, "API_VENUES_PATTERN", "does_not_exist_{area}.json")
    with pytest.raises(RuntimeError):
        data_loader.load_dataset("api", "hollywood")


def test_generated_area_datasets_are_consistent():
    built = [a for a in AREAS if (data_loader.DATA_DIR / data_loader.API_VENUES_PATTERN.format(area=a)).exists()]
    if not built:
        pytest.skip("no API datasets have been generated")
    for area in built:
        venues, travel, name = data_loader.load_dataset("api", area)
        assert name == "api"
        assert data_loader.check_dataset(venues, travel) == []
        for venue in venues.values():
            for intervals in venue.hours.values():
                for start, end in intervals:
                    assert 0 <= start < end <= 1440
            if venue.diet.get("vegan") is True:
                assert venue.diet.get("vegetarian") is True
