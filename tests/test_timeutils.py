from planner.timeutils import to_clock, to_minutes


def test_to_minutes_basic():
    assert to_minutes("00:00") == 0
    assert to_minutes("11:30") == 690
    assert to_minutes("18:00") == 1080


def test_to_clock_basic():
    assert to_clock(690) == "11:30 AM"
    assert to_clock(1080) == "6:00 PM"


def test_to_clock_edges():
    assert to_clock(0) == "12:00 AM"
    assert to_clock(720) == "12:00 PM"
    assert to_clock(1439) == "11:59 PM"


def test_round_trip():
    for minutes in (0, 59, 60, 690, 720, 1080, 1439):
        h, m = divmod(minutes, 60)
        assert to_minutes(f"{h:02d}:{m:02d}") == minutes
