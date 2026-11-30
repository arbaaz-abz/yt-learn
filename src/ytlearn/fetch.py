"""Fetch one video into the library: metadata, captions and/or local engine, write.

Source order (spec 7.3b): manual English captions alone; otherwise the local
engine writes ``transcript.md`` and auto-captions, if any, are saved beside it
as ``captions-auto.md`` for cross-checking; ``fast`` uses auto-captions only.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from functools import partial
from datetime import date
from pathlib import Path

from ytlearn.captions import NO_CAPTIONS, Captions, fetch_captions
from ytlearn.config import library_root
from ytlearn.errors import YttError
from ytlearn.frontmatter import split_front_matter
from ytlearn.metadata import fetch_metadata
from ytlearn.models import Transcript, VideoMeta
from ytlearn.storage import ensure_library, write_atomic
from ytlearn.timefmt import parse_ts
from ytlearn.transcript_md import render_transcript
from ytlearn.video_id import parse_video_id
from ytlearn.whisper import ENGINES, download_audio, transcribe_parakeet, transcribe_whisper

TRANSCRIPT_FILE = "transcript.md"
SECONDARY_FILE = "captions-auto.md"
DEFAULT_ENGINE = "parakeet"
BLOCKED_NOTICE = ("YouTube blocked the caption request, so the video was transcribed locally; "
                  "manual captions, if any, were not checked")
Transcriber = Callable[[VideoMeta], Transcript]


def default_transcribers(until: float | None = None) -> Mapping[str, Transcriber]:
    """Local engines; with ``until`` they download only the first ``until`` seconds."""
    download = partial(download_audio, until=until)
    return {
        "whisper": lambda meta: transcribe_whisper(meta.id, download),
        "parakeet": lambda meta: transcribe_parakeet(meta.id, meta.language, download),
    }


@dataclass(frozen=True)
class FetchResult:
    path: Path
    created: bool
    notice: str = ""  # something the user should know, e.g. captions were blocked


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
    until: float | None


@dataclass(frozen=True)
class _Fetched:
    meta: VideoMeta
    main: Transcript
    secondary: Transcript | None
    notice: str = ""


def _covers(path: Path, until: float | None) -> bool:
    """True if the saved transcript at ``path`` reaches at least ``until`` (None = the whole video)."""
    if not path.exists():
        return False
    try:
        saved = split_front_matter(path.read_text(encoding="utf-8"))[0].get("until")
        saved_until = None if saved is None else parse_ts(str(saved))
    except (OSError, ValueError):
        return True  # unreadable: keep it; `ytt index` reports the problem and --refresh replaces it
    if saved_until is None:
        return True
    return until is not None and until <= saved_until


def _check_options(engine: str, force_local: bool, fast: bool, until: float | None) -> None:
    if until is not None and until <= 0:
        raise YttError("--until must be a positive time, e.g. 30:00")
    if engine not in ENGINES:
        raise YttError(f"Unknown engine '{engine}'; choose one of: {', '.join(ENGINES)}")
    if fast and force_local:
        raise YttError("--fast uses YouTube captions only, so it can't be combined with --force-local")


def _clip(transcript: Transcript | None, until: float | None) -> Transcript | None:
    if transcript is None or until is None:
        return transcript
    return replace(transcript, segments=tuple(s for s in transcript.segments if s.start < until))


def _require_text(transcript: Transcript, video_id: str, until: float | None) -> Transcript:
    """Return ``transcript``, or raise if no segment has text (so nothing empty is saved and cached)."""
    if any(s.text.strip() for s in transcript.segments):
        return transcript
    if until is not None:
        raise YttError(f"No speech in {video_id} before --until; try a later time")
    raise YttError(f"The transcript for {video_id} has no text; try --force-local or another --engine")


def _choose(meta: VideoMeta, caps: Captions, plan: _Plan) -> tuple[Transcript, Transcript | None]:
    """Return (main transcript, secondary auto-captions or None)."""
    if caps.manual is not None:
        return caps.manual, None
    if plan.fast:
        if caps.blocked:
            raise YttError(f"YouTube blocked the caption request for {meta.id}; try again later, "
                           "or run without --fast to transcribe it locally")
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
        main, secondary = _choose(meta, caps, plan)
        notice = BLOCKED_NOTICE if caps.blocked else ""
        return _Fetched(meta, _require_text(_clip(main, plan.until), meta.id, plan.until),
                        _clip(secondary, plan.until), notice)
    except YttError:
        raise
    except OSError as err:  # ConnectionError, TimeoutError, requests.RequestException
        raise YttError(f"Network error while fetching {video_id}: {err}") from err


def _save(library: Path, path: Path, fetched: _Fetched, fetched_on: str, until: float | None) -> None:
    secondary = path.parent / SECONDARY_FILE
    try:
        ensure_library(library)
        if fetched.secondary is None:
            secondary.unlink(missing_ok=True)
        else:
            write_atomic(secondary, render_transcript(fetched.meta, fetched.secondary, fetched_on, until))
        write_atomic(path, render_transcript(fetched.meta, fetched.main, fetched_on, until))
    except OSError as err:
        raise YttError(f"Could not write to the library at {library}: {err}") from err


def fetch_video(
    value: str,
    *,
    refresh: bool = False,
    force_local: bool = False,
    fast: bool = False,
    engine: str = DEFAULT_ENGINE,
    until: float | None = None,
    root: Path | None = None,
    metadata: Callable[[str], VideoMeta] = fetch_metadata,
    captions: Callable[[str], Captions] = fetch_captions,
    transcribers: Mapping[str, Transcriber] | None = None,
    today: Callable[[], str] = _today,
) -> FetchResult:
    """Save ``value``'s transcript to the library and return its path.

    An existing transcript is kept unless ``refresh`` or ``force_local`` (skip
    captions, use ``engine``), or it was cut with ``until`` shorter than this
    request. ``fast`` uses YouTube captions only. ``until``
    keeps only the first ``until`` seconds (and downloads only that audio). Nothing is
    written when any stage fails. Does not rebuild the index.
    """
    video_id = parse_video_id(value)
    _check_options(engine, force_local, fast, until)
    library = root or library_root()
    path = transcript_path(library, video_id)
    if not (refresh or force_local) and _covers(path, until):
        return FetchResult(path, False)
    plan = _Plan((transcribers or default_transcribers(until))[engine], force_local, fast, until)
    fetched = _download(video_id, metadata, captions, plan)
    _save(library, path, fetched, today(), until)
    return FetchResult(path, True, fetched.notice)
