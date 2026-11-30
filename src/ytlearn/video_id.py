"""Parse a YouTube video ID from a URL or a bare ID."""

import re
from urllib.parse import parse_qs, urlparse

from ytlearn.errors import InvalidUrlError

_ID_PATTERN = re.compile(r"[A-Za-z0-9_-]{11}")
_YOUTUBE_HOSTS = frozenset({"youtube.com", "m.youtube.com", "music.youtube.com"})
_SHORT_HOSTS = frozenset({"youtu.be"})
_PATH_PREFIXES = frozenset({"shorts", "embed", "live", "v"})


def _is_id(value: str) -> bool:
    return _ID_PATTERN.fullmatch(value) is not None


def _host(netloc: str) -> str:
    host = netloc.lower().split(":", 1)[0]
    return host.removeprefix("www.")


def _id_from_url(value: str) -> str | None:
    url = value if "://" in value else f"https://{value}"
    parsed = urlparse(url)
    host = _host(parsed.netloc)
    parts = [p for p in parsed.path.split("/") if p]
    if host in _SHORT_HOSTS:
        return parts[0] if parts else None
    if host not in _YOUTUBE_HOSTS:
        return None
    if parts == ["watch"]:
        return parse_qs(parsed.query).get("v", [None])[0]
    if len(parts) >= 2 and parts[0] in _PATH_PREFIXES:
        return parts[1]
    return None


def parse_video_id(value: str) -> str:
    """Return the 11-character video ID in ``value`` or raise InvalidUrlError."""
    cleaned = value.strip()
    if _is_id(cleaned):
        return cleaned
    candidate = _id_from_url(cleaned) if cleaned else None
    if candidate and _is_id(candidate):
        return candidate
    raise InvalidUrlError(f"Not a YouTube video URL or ID: {value}")
