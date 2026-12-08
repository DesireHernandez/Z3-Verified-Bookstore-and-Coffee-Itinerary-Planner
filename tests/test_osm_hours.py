from planner.osm_hours import parse_opening_hours as parse


def test_basic_week_with_closed_day():
    hours = parse("Mo-Sa 11:00-17:00; Su off")
    assert set(hours) == {"mon", "tue", "wed", "thu", "fri", "sat"}
    assert hours["mon"] == [(660, 1020)]


def test_midday_break_gives_two_intervals():
    assert parse("Mo-Fr 10:00-12:00,13:00-18:00")["tue"] == [(600, 720), (780, 1080)]


def test_day_ranges_can_wrap():
    assert set(parse("Sa-Mo 10:00-14:00")) == {"sat", "sun", "mon"}


def test_later_rule_overrides_earlier():
    assert "wed" not in parse("Mo-Fr 09:00-17:00; We off")


def test_holiday_rules_are_ignored():
    assert set(parse("Mo-Fr 09:00-17:00; PH off")) == {"mon", "tue", "wed", "thu", "fri"}


def test_24_7_and_midnight_close():
    assert parse("24/7")["sat"] == [(0, 1440)]
    assert parse("Mo-Su 10:00-24:00")["sun"] == [(600, 1440)]


def test_unsupported_formats_return_none():
    assert parse("Fr 20:00-02:00") is None            # overnight
    assert parse("sunrise-sunset") is None
    assert parse("Mo-Fr 09:00-17:00, Sa 10:00-14:00") is None
    assert parse(None) is None and parse("") is None and parse(float("nan")) is None
    assert parse("Su off") is None
