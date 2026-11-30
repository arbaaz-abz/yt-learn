"""Fetch one video into the library: metadata, captions and/or local engine, write.

Source order (spec 7.3b): manual English captions alone; otherwise the local
engine writes ``transcript.md`` and auto-captions, if any, are saved beside it
as ``captions-auto.md`` for cross-checking; ``fast`` uses auto-captions only.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from ytlearn.captions import NO_CAPTIONS, Captions, fetch_captions
from ytlearn.config import library_root
from ytlearn.errors import YttError
from ytlearn.metadata import fetch_metadata
from ytlearn.models import Transcript, VideoMeta
from ytlearn.storage import ensure_library, write_atomic
from ytlearn.transcript_md import render_transcript
from ytlearn.video_id import parse_video_id
from ytlearn.whisper import ENGINES, transcribe_parakeet, transcribe_whisper

TRANSCRIPT_FILE = "transcript.md"
SECONDARY_FILE = "captions-auto.md"
DEFAULT_ENGINE = "parakeet"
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


@dataclass(frozen=True)
class _Plan:
    """How to get the transcript: which captions to ask for and which engine."""

    transcriber: Transcriber
    force_local: bool
    fast: bool


@dataclass(frozen=True)
class _Fetched:
    meta: VideoMeta
    main: Transcript
    secondary: Transcript | None


def _check_options(engine: str, force_local: bool, fast: bool) -> None:
    if engine not in ENGINES:
        raise YttError(f"Unknown engine '{engine}'; choose one of: {', '.join(ENGINES)}")
    if fast and force_local:
        raise YttError("--fast uses YouTube captions only, so it can't be combined with --force-local")


def _choose(meta: VideoMeta, caps: Captions, plan: _Plan) -> tuple[Transcript, Transcript | None]:
    """Return (main transcript, secondary auto-captions or None)."""
    if caps.manual is not None:
        return caps.manual, None
    if plan.fast:
        if caps.auto is None:
            raise YttError(f"No YouTube captions for {meta.id}; run without --fast to transcribe it locally")
        return caps.auto, None
    return plan.transcriber(meta), caps.auto


def _download(
    video_id: str,
    metadata: Callable[[str], VideoMeta],
    captions: Callable[[str], Captions],
    plan: _Plan,
) -> _Fetched:
    """Run the network stages; wrap generic network errors in one YttError."""
    try:
        meta = metadata(video_id)
        caps = NO_CAPTIONS if plan.force_local else captions(meta.id)
        return _Fetched(meta, *_choose(meta, caps, plan))
    except YttError:
        raise
    except OSError as err:  # ConnectionError, TimeoutError, requests.RequestException
        raise YttError(f"Network error while fetching {video_id}: {err}") from err


def _save(library: Path, path: Path, fetched: _Fetched, fetched_on: str) -> None:
    secondary = path.parent / SECONDARY_FILE
    try:
        ensure_library(library)
        if fetched.secondary is None:
            secondary.unlink(missing_ok=True)
        else:
            write_atomic(secondary, render_transcript(fetched.meta, fetched.secondary, fetched_on))
        write_atomic(path, render_transcript(fetched.meta, fetched.main, fetched_on))
    except OSError as err:
        raise YttError(f"Could not write to the library at {library}: {err}") from err


def fetch_video(
    value: str,
    *,
    refresh: bool = False,
    force_local: bool = False,
    fast: bool = False,
    engine: str = DEFAULT_ENGINE,
    root: Path | None = None,
    metadata: Callable[[str], VideoMeta] = fetch_metadata,
    captions: Callable[[str], Captions] = fetch_captions,
    transcribers: Mapping[str, Transcriber] | None = None,
    today: Callable[[], str] = _today,
) -> FetchResult:
    """Save ``value``'s transcript to the library and return its path.

    An existing transcript is kept unless ``refresh`` or ``force_local`` (skip
    captions, use ``engine``). ``fast`` uses YouTube captions only. Nothing is
    written when any stage fails. Does not rebuild the index.
    """
    video_id = parse_video_id(value)
    _check_options(engine, force_local, fast)
    library = root or library_root()
    path = transcript_path(library, video_id)
    if path.exists() and not (refresh or force_local):
        return FetchResult(path, False)
    plan = _Plan((transcribers or DEFAULT_TRANSCRIBERS)[engine], force_local, fast)
    _save(library, path, _download(video_id, metadata, captions, plan), today())
    return FetchResult(path, True)
