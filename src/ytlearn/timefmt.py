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
