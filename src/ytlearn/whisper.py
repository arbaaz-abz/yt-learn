"""Local transcription fallback: download audio, run Whisper or Parakeet.

Audio goes to a system temp dir (never the library) that is always deleted.
MLX libraries are imported inside the default runners so tests don't load them.
"""

import shutil
import subprocess
import tempfile
import time
from collections.abc import Callable
from pathlib import Path
from typing import TypeVar

import yt_dlp

from ytlearn.errors import NonEnglishError, TranscriptionError, YttError
from ytlearn.metadata import WATCH_URL, download_error, ydl_params
from ytlearn.models import Segment, Transcript

WHISPER_MODEL = "mlx-community/whisper-large-v3-turbo"
PARAKEET_MODEL = "mlx-community/parakeet-tdt-0.6b-v2"
WHISPER_SOURCE = "whisper:whisper-large-v3-turbo"
PARAKEET_SOURCE = "parakeet:parakeet-tdt-0.6b-v2"
ENGINES = ("whisper", "parakeet")
PARAKEET_CHUNK_SECONDS = 120.0  # parakeet-mlx's own CLI default; None loads the whole file
TEMP_PREFIX = "ytlearn-audio-"
STALE_AUDIO_SECONDS = 6 * 3600  # longer than any real run, so a running fetch is never swept

Downloader = Callable[[str, Path], Path]
T = TypeVar("T")


def _not_english(language: str, detector: str) -> NonEnglishError:
    return NonEnglishError(
        f"This video isn't in English ({detector} reports '{language}'); "
        "only English videos are supported"
    )


def cut_audio(source: Path, until: float) -> Path:
    """Keep the first ``until`` seconds of ``source`` (stream copy, no re-encode)."""
    target = source.with_name(f"clip-{source.name}")
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-i", str(source), "-t", str(until), "-c", "copy", str(target)]
    try:
        subprocess.run(cmd, check=True, capture_output=True)
    except (subprocess.CalledProcessError, OSError) as err:
        detail = getattr(err, "stderr", b"") or b""
        raise TranscriptionError(f"Could not cut the audio with ffmpeg: {detail.decode(errors='replace').strip() or err}") from err
    return target


def download_audio(video_id: str, dest: Path, until: float | None = None) -> Path:
    """Download the best audio stream into ``dest``; with ``until``, cut it locally.

    The whole stream is downloaded with yt-dlp's normal downloader because
    YouTube throttles ranged (ffmpeg) downloads to a crawl.
    """
    params = ydl_params(format="bestaudio/best", outtmpl=str(dest / "%(id)s.%(ext)s"))
    try:
        with yt_dlp.YoutubeDL(params) as ydl:
            info = ydl.extract_info(WATCH_URL.format(video_id=video_id), download=True)
            path = Path(ydl.prepare_filename(info))
    except yt_dlp.utils.DownloadError as err:
        raise download_error(video_id, err) from err
    return path if until is None else cut_audio(path, until)


def sweep_stale_audio(temp_root: Path, now: float) -> None:
    """Delete audio temp dirs left by killed runs (SIGKILL skips cleanup)."""
    for stale in temp_root.glob(f"{TEMP_PREFIX}*"):
        try:
            if stale.is_dir() and now - stale.stat().st_mtime > STALE_AUDIO_SECONDS:
                shutil.rmtree(stale)
        except OSError:
            continue  # another run removed it, or it isn't ours to delete


def _run_local(video_id: str, engine: str, download: Downloader, run: Callable[[Path], T]) -> T:
    """Download to a temp dir, run ``run`` on the file, always delete the audio."""
    sweep_stale_audio(Path(tempfile.gettempdir()), time.time())
    with tempfile.TemporaryDirectory(prefix=TEMP_PREFIX) as tmp:
        path = download(video_id, Path(tmp))
        try:
            return run(path)
        except YttError:
            raise
        except Exception as err:
            raise TranscriptionError(f"{engine} failed: {err}") from err


def _whisper_default(path: Path) -> dict:
    import mlx_whisper

    return mlx_whisper.transcribe(str(path), path_or_hf_repo=WHISPER_MODEL, language=None)


def transcribe_whisper(
    video_id: str,
    download: Downloader = download_audio,
    transcribe: Callable[[Path], dict] | None = None,
) -> Transcript:
    """Transcribe with mlx-whisper; raise NonEnglishError unless it detects English."""
    runner = transcribe or _whisper_default

    def run(path: Path) -> tuple[Segment, ...]:
        result = runner(path)
        language = result.get("language") or "unknown"
        if language != "en":
            raise _not_english(language, "Whisper")
        return tuple(Segment(float(s["start"]), s["text"].strip()) for s in result.get("segments", ()))

    return Transcript(_run_local(video_id, "Whisper", download, run), WHISPER_SOURCE)


def _parakeet_default(path: Path) -> tuple[Segment, ...]:
    from parakeet_mlx import from_pretrained

    model = from_pretrained(PARAKEET_MODEL)
    result = model.transcribe(str(path), chunk_duration=PARAKEET_CHUNK_SECONDS)
    return tuple(Segment(float(s.start), s.text.strip()) for s in result.sentences)


def transcribe_parakeet(
    video_id: str,
    language: str = "",
    download: Downloader = download_audio,
    transcribe: Callable[[Path], tuple[Segment, ...]] | None = None,
) -> Transcript:
    """Transcribe with parakeet-mlx (English only, no language detection).

    A known non-English ``language`` (yt-dlp's field) is rejected before download.
    """
    if language and not language.lower().startswith("en"):
        raise _not_english(language, "YouTube")
    runner = transcribe or _parakeet_default
    return Transcript(_run_local(video_id, "Parakeet", download, runner), PARAKEET_SOURCE)
