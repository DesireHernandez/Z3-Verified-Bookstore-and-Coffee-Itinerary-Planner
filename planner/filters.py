"""Optional 'local only' filter: removes chain venues before planning."""
import re

# Backup for chains whose OSM entry has no brand tag. Edit freely.
CHAIN_NAME_HINTS = (
    "starbucks", "coffee bean", "peet", "dunkin",
    "philz", "panera", "mcdonald", "barnes & noble", "barnes and noble",
    "books-a-million", "half price books",
)

CAFE_PATTERN = re.compile(
    r"\b(no|not|avoid|skip|without|except)\s+(a\s+|any\s+)?(starbucks|chains?)\b"
    r"|\bnon[- ]chain\b|\bchain[- ]free\b"
    r"|\b(local|independent|indie|locally[- ]owned)\s+(only\s+)?(cafes?|coffee)\b"
    r"|\blocal\s+only\b",
    re.IGNORECASE,
)
BOOKSTORE_PATTERN = re.compile(
    r"\b(local|independent|indie|locally[- ]owned)\s+(only\s+)?(book\s?stores?|book\s?shops?)\b",
    re.IGNORECASE,
)


def detect_local_types(request_text: str) -> set[str]:
    """Venue types the request wants restricted to independent shops."""
    types = set()
    if CAFE_PATTERN.search(request_text):
        types.add("cafe")
    if BOOKSTORE_PATTERN.search(request_text):
        types.add("bookstore")
    return types


def is_chain(venue) -> bool:
    name = venue.name.lower()
    return (not venue.indie) or any(hint in name for hint in CHAIN_NAME_HINTS)


def exclude_chains(venues: dict, types: set[str]) -> dict:
    """Return the venues without chains of the given types (all venues if types is empty)."""
    if not types:
        return venues
    return {
        venue_id: venue
        for venue_id, venue in venues.items()
        if not (venue.type in types and is_chain(venue))
    }
