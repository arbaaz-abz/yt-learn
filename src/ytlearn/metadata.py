"""Video metadata and chapters via yt-dlp; shared yt-dlp error handling."""

import re
from collections.abc import Callable

import yt_dlp

from ytlearn.errors import BlockedError, VideoUnavailableError, YttError
from ytlearn.models import Chapter, VideoMeta

WATCH_URL = "https://www.youtube.com/watch?v={video_id}"
YDL_BASE: dict = {"quiet": True, "no_warnings": True, "js_runtimes": {"node": {}}}
LIVE_STATUSES = frozenset({"is_live", "is_upcoming"})
BLOCKED_MESSAGE = "YouTube is blocking requests; try again later"
_BLOCK_MARKERS = ("not a bot", "http error 403", "http error 429", "too many requests")
_NETWORK_MARKERS = ("unable to download webpage", "urlopen error", "timed out", "connection")
_PREFIX = re.compile(r"^(ERROR:\s*)?(\[[^\]]+\]\s*[A-Za-z0-9_-]+:\s*)?")


class _SilentLogger:
    """Swallow yt-dlp output; failures surface as exceptions instead."""

    def debug(self, msg: str) -> None:
        return None

    def warning(self, msg: str) -> None:
        return None

    def error(self, msg: str) -> None:
        return None


def ydl_params(**extra) -> dict:
    """Return yt-dlp params: YDL_BASE, a silent logger, and ``extra``."""
    return {**YDL_BASE, "logger": _SilentLogger(), **extra}


def download_error(video_id: str, err: Exception) -> YttError:
    """Translate a yt-dlp DownloadError into one user-readable YttError."""
    detail = _PREFIX.sub("", str(err)).strip()
    lowered = detail.lower()
    if any(marker in lowered for marker in _BLOCK_MARKERS):
        return BlockedError(BLOCKED_MESSAGE)
    if any(marker in lowered for marker in _NETWORK_MARKERS):
        return YttError(f"Network error while fetching {video_id}: {detail}")
    return VideoUnavailableError(f"Video {video_id} is unavailable: {detail}")


def _published(upload_date: str | None) -> str:
    if upload_date and len(upload_date) == 8 and upload_date.isdigit():
        return f"{upload_date[:4]}-{upload_date[4:6]}-{upload_date[6:]}"
    return ""


def _chapters(raw: list | None) -> tuple[Chapter, ...]:
    return tuple(
        Chapter(float(item.get("start_time") or 0), str(item.get("title") or ""))
        for item in raw or ()
    )


def to_meta(info: dict) -> VideoMeta:
    """Map a yt-dlp info dict to VideoMeta (pure)."""
    video_id = info["id"]
    return VideoMeta(
        id=video_id,
        title=info.get("title") or "",
        channel=info.get("channel") or info.get("uploader") or "",
        url=WATCH_URL.format(video_id=video_id),
        published=_published(info.get("upload_date")),
        duration=float(info.get("duration") or 0),
        description=info.get("description") or "",
        chapters=_chapters(info.get("chapters")),
        language=info.get("language") or "",
    )


def _extract(url: str) -> dict:
    with yt_dlp.YoutubeDL(ydl_params(skip_download=True)) as ydl:
        return ydl.extract_info(url, download=False)


def fetch_metadata(video_id: str, extract: Callable[[str], dict] | None = None) -> VideoMeta:
    """Fetch metadata for ``video_id``; live/upcoming and unavailable videos raise."""
    runner = extract or _extract
    try:
        info = runner(WATCH_URL.format(video_id=video_id))
    except yt_dlp.utils.DownloadError as err:
        raise download_error(video_id, err) from err
    if info.get("live_status") in LIVE_STATUSES:
        raise VideoUnavailableError(
            f"Video {video_id} is live or upcoming; try again after the stream has ended"
        )
    return to_meta(info)
