"""Fetch English captions with youtube-transcript-api.

``fetch_captions`` returns ``None`` when the caller should fall back to local
transcription (no usable track, captions disabled, or caption requests blocked).
"""

from collections.abc import Iterable

from youtube_transcript_api import (
    AgeRestricted,
    PoTokenRequired,
    RequestBlocked,
    TranscriptsDisabled,
    VideoUnavailable,
    VideoUnplayable,
    YouTubeTranscriptApi,
    YouTubeTranscriptApiException,
)

from ytlearn.errors import NonEnglishError, VideoUnavailableError, YttError
from ytlearn.models import Segment, Transcript

SOURCE_MANUAL = "captions-manual"
SOURCE_AUTO = "captions-auto"
_FALLBACK_ERRORS = (TranscriptsDisabled, RequestBlocked, PoTokenRequired)  # IpBlocked is a RequestBlocked
UPGRADE_HINT = "updating may help: uv tool upgrade ytlearn"


def _is_english(track) -> bool:
    return track.language_code.lower().startswith("en")


def _select(tracks: tuple) -> tuple[object, str] | None:
    """Pick a track in spec 7.3 order; raise NonEnglishError for foreign ASR."""
    for generated, source in ((False, SOURCE_MANUAL), (True, SOURCE_AUTO)):
        for track in tracks:
            if track.is_generated == generated and _is_english(track):
                return track, source
    foreign_asr = [t.language_code for t in tracks if t.is_generated]
    if foreign_asr:
        raise NonEnglishError(
            f"This video isn't in English (speech detected as '{foreign_asr[0]}'); "
            "only English videos are supported"
        )
    return None


def _to_segments(snippets: Iterable) -> tuple[Segment, ...]:
    return tuple(Segment(float(s.start), s.text) for s in snippets)


def _unavailable(video_id: str, err: Exception) -> VideoUnavailableError:
    if isinstance(err, AgeRestricted):
        return VideoUnavailableError(f"Video {video_id} is age-restricted and can't be fetched without signing in")
    if isinstance(err, VideoUnplayable):
        reason = err.reason or "unplayable"
        return VideoUnavailableError(f"Video {video_id} can't be played: {reason}")
    return VideoUnavailableError(f"Video {video_id} is unavailable (private or removed)")


def _fetch(video_id: str, api) -> Transcript | None:
    chosen = _select(tuple(api.list(video_id)))
    if chosen is None:
        return None
    track, source = chosen
    return Transcript(_to_segments(track.fetch()), source)


def fetch_captions(video_id: str, api: object | None = None) -> Transcript | None:
    """Return English captions for ``video_id``, or ``None`` to signal fallback.

    Raises NonEnglishError, VideoUnavailableError or YttError. Generic network
    errors (ConnectionError, requests exceptions) propagate unchanged.
    """
    client = api if api is not None else YouTubeTranscriptApi()
    try:
        return _fetch(video_id, client)
    except _FALLBACK_ERRORS:
        return None
    except (AgeRestricted, VideoUnavailable, VideoUnplayable) as err:
        raise _unavailable(video_id, err) from err
    except YouTubeTranscriptApiException as err:
        raise YttError(f"Could not read captions for {video_id} ({type(err).__name__}); {UPGRADE_HINT}") from err
