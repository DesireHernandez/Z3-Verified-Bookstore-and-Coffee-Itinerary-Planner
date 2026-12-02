def to_minutes(clock: str) -> int:
    """'11:30' -> 690. Accepts 24-hour 'HH:MM'."""
    h, m = clock.split(":")
    return int(h) * 60 + int(m)

def to_clock(minutes: int) -> str:
    """690 -> '11:30 AM'."""
    h, m = divmod(minutes, 60)
    suffix = "AM" if h < 12 else "PM"
    return f"{(h - 1) % 12 + 1}:{m:02d} {suffix}"
