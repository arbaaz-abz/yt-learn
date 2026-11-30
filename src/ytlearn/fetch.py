"""Fetch one video into the library: metadata, captions or local engine, write."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from ytlearn.captions import fetch_captions
from ytlearn.config import library_root
from ytlearn.errors import YttError
from ytlearn.metadata import fetch_metadata
from ytlearn.models import Transcript, VideoMeta
from ytlearn.storage import ensure_library, write_atomic
from ytlearn.transcript_md import render_transcript
from ytlearn.video_id import parse_video_id
from ytlearn.whisper import ENGINES, transcribe_parakeet, transcribe_whisper

TRANSCRIPT_FILE = "transcript.md"
Transcriber = Callable[[VideoMeta], Transcript]
DEFAULT_TRANSCRIBERS: Mapping[str, Transcriber] = {
    "whisper": lambda meta: transcribe_whisper(meta.id),
    "parakeet": lambda meta: transcribe_parakeet(meta.id, meta.language),
}


@dataclass(frozen=True)
class FetchResult:
    path: Path
    created: bool


def _today() -> str:
    return date.today().isoformat()


def transcript_path(root: Path, video_id: str) -> Path:
    return root / "videos" / video_id / TRANSCRIPT_FILE


def _check_engine(engine: str) -> None:
    if engine not in ENGINES:
        raise YttError(f"Unknown engine '{engine}'; choose one of: {', '.join(ENGINES)}")


def _get_transcript(
    meta: VideoMeta,
    captions: Callable[[str], Transcript | None],
    transcriber: Transcriber,
    skip_captions: bool,
) -> Transcript:
    found = None if skip_captions else captions(meta.id)
    return found if found is not None else transcriber(meta)


def _download(
    video_id: str,
    metadata: Callable[[str], VideoMeta],
    captions: Callable[[str], Transcript | None],
    transcriber: Transcriber,
    skip_captions: bool,
) -> tuple[VideoMeta, Transcript]:
    """Run the network stages; wrap generic network errors in one YttError."""
    try:
        meta = metadata(video_id)
        return meta, _get_transcript(meta, captions, transcriber, skip_captions)
    except YttError:
        raise
    except OSError as err:  # ConnectionError, TimeoutError, requests.RequestException
        raise YttError(f"Network error while fetching {video_id}: {err}") from err


def _save(library: Path, path: Path, text: str) -> None:
    try:
        ensure_library(library)
        write_atomic(path, text)
    except OSError as err:
        raise YttError(f"Could not write to the library at {library}: {err}") from err


def fetch_video(
    value: str,
    *,
    refresh: bool = False,
    force_whisper: bool = False,
    engine: str = "whisper",
    root: Path | None = None,
    metadata: Callable[[str], VideoMeta] = fetch_metadata,
    captions: Callable[[str], Transcript | None] = fetch_captions,
    transcribers: Mapping[str, Transcriber] | None = None,
    today: Callable[[], str] = _today,
) -> FetchResult:
    """Save ``value``'s transcript to the library and return its path.

    An existing transcript is kept unless ``refresh`` or ``force_whisper``
    (skip captions, use ``engine``). Nothing is written when any stage fails.
    Does not rebuild the index.
    """
    video_id = parse_video_id(value)
    _check_engine(engine)
    library = root or library_root()
    path = transcript_path(library, video_id)
    if path.exists() and not (refresh or force_whisper):
        return FetchResult(path, False)
    transcriber = (transcribers or DEFAULT_TRANSCRIBERS)[engine]
    meta, transcript = _download(video_id, metadata, captions, transcriber, force_whisper)
    _save(library, path, render_transcript(meta, transcript, today()))
    return FetchResult(path, True)
