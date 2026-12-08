from planner.filters import detect_local_types, exclude_chains
from planner.models import Venue


def make(venue_id, name, vtype, indie):
    return Venue(id=venue_id, name=name, type=vtype, hours={}, indie=indie)


VENUES = {
    "ca_1": make("ca_1", "Starbucks", "cafe", False),
    "ca_2": make("ca_2", "Starbucks Reserve", "cafe", True),     # brand tag missing: caught by name
    "ca_3": make("ca_3", "Corner Beans", "cafe", True),
    "bk_1": make("bk_1", "Big Chain Books", "bookstore", False),
    "bk_2": make("bk_2", "Little Shop", "bookstore", True),
}


def test_detects_cafe_phrases():
    assert detect_local_types("two bookstores and a local coffee shop") == {"cafe"}
    assert detect_local_types("a coffee shop, no Starbucks") == {"cafe"}
    assert detect_local_types("avoid chains please") == {"cafe"}


def test_detects_bookstore_phrases():
    assert detect_local_types("two indie bookstores and a coffee shop") == {"bookstore"}
    assert detect_local_types("independent bookshops and an independent cafe") == {"cafe", "bookstore"}


def test_plain_requests_are_not_filtered():
    assert detect_local_types("two bookstores and a coffee shop, under $40") == set()
    assert detect_local_types("a local area tour with a coffee shop") == set()


def test_exclude_chain_cafes_only():
    kept = exclude_chains(VENUES, {"cafe"})
    assert set(kept) == {"ca_3", "bk_1", "bk_2"}      # chain bookstore untouched


def test_exclude_both_types():
    assert set(exclude_chains(VENUES, {"cafe", "bookstore"})) == {"ca_3", "bk_2"}


def test_no_types_means_no_filtering():
    assert exclude_chains(VENUES, set()) == VENUES
