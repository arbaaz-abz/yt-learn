"""Timestamp formatting: M:SS below one hour, H:MM:SS from one hour."""

SECONDS_PER_MINUTE = 60
SECONDS_PER_HOUR = 3600


def format_ts(seconds: float) -> str:
    """Format seconds as ``M:SS`` or ``H:MM:SS`` (no brackets), rounding down."""
    total = max(0, int(seconds))
    hours, rest = divmod(total, SECONDS_PER_HOUR)
    minutes, secs = divmod(rest, SECONDS_PER_MINUTE)
    if hours:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes}:{secs:02d}"


_UNITS = {"s": 1, "m": SECONDS_PER_MINUTE, "h": SECONDS_PER_HOUR}


def _parse_clock(text: str) -> float:
    parts = text.split(":")
    if len(parts) > 3 or not all(p.isdigit() for p in parts):
        raise ValueError
    if any(int(p) >= SECONDS_PER_MINUTE for p in parts[1:]):
        raise ValueError
    total = 0
    for part in parts:
        total = total * SECONDS_PER_MINUTE + int(part)
    return float(total)


def parse_ts(text: str) -> float:
    """Parse ``M:SS``, ``H:MM:SS``, ``30m``, ``90s``, ``2h`` or plain seconds; must be > 0."""
    cleaned = text.strip().lower()
    try:
        if cleaned and cleaned[-1] in _UNITS and cleaned[:-1].isdigit():
            seconds = float(int(cleaned[:-1]) * _UNITS[cleaned[-1]])
        else:
            seconds = _parse_clock(cleaned)
    except ValueError:
        seconds = 0.0
    if seconds <= 0:
        raise ValueError(f"Not a valid time: '{text}' (use e.g. 30:00, 1:15:00 or 30m)")
    return seconds
