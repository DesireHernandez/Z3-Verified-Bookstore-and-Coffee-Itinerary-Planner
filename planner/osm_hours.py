"""Parse the common subset of OpenStreetMap opening_hours into the format.

Returns {"mon": [(start_min, end_min), ...], ...} or None when the text uses
anything I do not model (overnight hours, sunrise/sunset, week numbers, ...).
Holiday rules (PH / SH) are ignored: the planner has no holiday calendar.
"""
import re

DAY_KEYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
OSM_DAY_TO_INDEX = {"mo": 0, "tu": 1, "we": 2, "th": 3, "fr": 4, "sa": 5, "su": 6}
TIME_RANGE = re.compile(r"^(\d{1,2}):(\d{2})\s*-\s*(\d{1,2}):(\d{2})$")


def _expand_days(day_text):
    """'Mo-Fr,Su' -> [0, 1, 2, 3, 4, 6]; ranges may wrap (Sa-Mo). None if unknown."""
    indexes = []
    for chunk in day_text.lower().replace(" ", "").split(","):
        if "-" in chunk:
            start_name, end_name = chunk.split("-", 1)
            if start_name not in OSM_DAY_TO_INDEX or end_name not in OSM_DAY_TO_INDEX:
                return None
            day = OSM_DAY_TO_INDEX[start_name]
            last_day = OSM_DAY_TO_INDEX[end_name]
            while True:
                indexes.append(day)
                if day == last_day:
                    break
                day = (day + 1) % 7
        elif chunk in OSM_DAY_TO_INDEX:
            indexes.append(OSM_DAY_TO_INDEX[chunk])
        else:
            return None
    return indexes


def _parse_times(time_text):
    """'10:00-12:00,13:00-18:00' -> [(600, 720), (780, 1080)]. None if unsupported."""
    intervals = []
    for chunk in time_text.split(","):
        match = TIME_RANGE.match(chunk.strip())
        if not match:
            return None
        start_hour, start_min, end_hour, end_min = (int(g) for g in match.groups())
        if start_min > 59 or end_min > 59:
            return None
        start = start_hour * 60 + start_min
        end = end_hour * 60 + end_min
        if start >= 1440 or end > 1440 or end <= start:   # overnight not supported
            return None
        intervals.append((start, end))
    return intervals


def parse_opening_hours(text):
    if not isinstance(text, str) or not text.strip():
        return None
    text = text.strip()
    if text == "24/7":
        return {day: [(0, 1440)] for day in DAY_KEYS}

    hours = {}
    for rule in text.split(";"):
        rule = rule.strip()
        if not rule:
            continue
        if rule[0].isdigit():                       # no days given = every day
            days, rest = list(range(7)), rule
        else:
            parts = rule.split(None, 1)
            if len(parts) != 2:
                return None
            if parts[0].upper() in ("PH", "SH"):    # holiday rules: ignored
                continue
            days = _expand_days(parts[0])
            if days is None:
                return None
            rest = parts[1].strip()

        if rest.lower() in ("off", "closed"):
            for day in days:
                hours.pop(DAY_KEYS[day], None)
            continue
        intervals = _parse_times(rest)
        if intervals is None:
            return None
        for day in days:                            # later rules override earlier ones
            hours[DAY_KEYS[day]] = intervals
    return hours or None
