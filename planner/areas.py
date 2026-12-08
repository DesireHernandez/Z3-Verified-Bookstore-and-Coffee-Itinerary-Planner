"""Areas of Los Angeles County that have their own cached dataset."""

AREAS = {
    "hollywood": {
        "label": "Hollywood", "lat": 34.0928, "lon": -118.3287, "radius_km": 10,
        "aliases": ["hollywood", "west hollywood", "los feliz", "silver lake"],
    },
    "downtown_la": {
        "label": "Downtown LA", "lat": 34.0522, "lon": -118.2437, "radius_km": 10,
        "aliases": ["downtown la", "downtown los angeles", "dtla"],
    },
    "pasadena": {
        "label": "Pasadena", "lat": 34.1478, "lon": -118.1445, "radius_km": 10,
        "aliases": ["pasadena", "south pasadena", "altadena"],
    },
    "santa_monica": {
        "label": "Santa Monica", "lat": 34.0195, "lon": -118.4912, "radius_km": 15,
        "aliases": ["santa monica", "venice", "culver city"],
    },
}


def match_area(text: str) -> str | None:
    """Return the area key named in the text, or None. Longest alias wins."""
    text = text.lower()
    candidates = [
        (len(alias), key)
        for key, config in AREAS.items()
        for alias in config["aliases"]
        if alias in text
    ]
    return max(candidates)[1] if candidates else None
