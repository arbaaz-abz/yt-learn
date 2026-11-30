from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace

import pytest
import yt_dlp

from ytlearn import whisper
from ytlearn.errors import BlockedError, NonEnglishError, TranscriptionError, VideoUnavailableError
from ytlearn.models import Segment
from ytlearn.whisper import (
    ENGINES,
    PARAKEET_MODEL,
    WHISPER_MODEL,
    download_audio,
    transcribe_parakeet,
    transcribe_whisper,
)

VID = "dQw4w9WgXcQ"


def fake_download(video_id, dest):
    p = dest / f"{video_id}.m4a"
    p.write_bytes(b"x")
    return p


def recording_download(seen):
    def dl(video_id, dest):
        seen["dir"] = dest
        return fake_download(video_id, dest)
    return dl


def must_not_download(video_id, dest):
    raise AssertionError("download must not be called")


def test_constants():
    assert WHISPER_MODEL == "mlx-community/whisper-large-v3-turbo"
    assert PARAKEET_MODEL == "mlx-community/parakeet-tdt-0.6b-v2"
    assert ENGINES == ("whisper", "parakeet")


def test_returns_segments_and_source():
    t = transcribe_whisper(VID, fake_download,
        lambda p: {"language": "en", "segments": [{"start": 1.5, "text": " Hi."}]})
    assert t.source == "whisper:whisper-large-v3-turbo" and t.segments == (Segment(1.5, "Hi."),)


def test_non_english_detected_raises():
    with pytest.raises(NonEnglishError, match="English"):
        transcribe_whisper(VID, fake_download, lambda p: {"language": "es", "segments": []})


def test_temp_audio_deleted_even_on_error():
    seen = {}
    def bad(p): raise RuntimeError("metal")
    with pytest.raises(TranscriptionError, match="metal"):
        transcribe_whisper(VID, recording_download(seen), bad)
    assert not seen["dir"].exists()


def test_temp_audio_deleted_after_non_english():
    seen = {}
    with pytest.raises(NonEnglishError):
        transcribe_whisper(VID, recording_download(seen), lambda p: {"language": "fr", "segments": []})
    assert not seen["dir"].exists()


def test_temp_dir_is_outside_library(isolated_library):
    seen = {}
    transcribe_whisper(VID, recording_download(seen), lambda p: {"language": "en", "segments": []})
    assert isolated_library not in seen["dir"].parents
    assert not seen["dir"].exists()


def test_whisper_default_calls_mlx_with_model_and_auto_language(monkeypatch):
    calls = []
    def fake_transcribe(path, **kwargs):
        calls.append((path, kwargs))
        return {"language": "en", "segments": [{"start": 0, "text": "Hello."}]}
    monkeypatch.setitem(sys.modules, "mlx_whisper", SimpleNamespace(transcribe=fake_transcribe))
    t = transcribe_whisper(VID, fake_download)
    assert t.segments == (Segment(0.0, "Hello."),)
    path, kwargs = calls[0]
    assert path.endswith(f"{VID}.m4a")
    assert kwargs == {"path_or_hf_repo": WHISPER_MODEL, "language": None}


def test_parakeet_source_value():
    t = transcribe_parakeet(VID, "en", fake_download, lambda p: (Segment(0.0, "Hi."),))
    assert t.source == "parakeet:parakeet-tdt-0.6b-v2" and t.segments == (Segment(0.0, "Hi."),)


@pytest.mark.parametrize("language", ["de", "fr-FR"])
def test_parakeet_rejects_non_english_before_download(language):
    with pytest.raises(NonEnglishError, match="English"):
        transcribe_parakeet(VID, language, must_not_download, lambda p: ())


@pytest.mark.parametrize("language", ["", "en-US"])
def test_parakeet_accepts_unknown_or_english_language(language):
    assert transcribe_parakeet(VID, language, fake_download, lambda p: ()).segments == ()


def test_parakeet_temp_audio_deleted_on_error():
    seen = {}
    def bad(p): raise RuntimeError("oom")
    with pytest.raises(TranscriptionError, match="Parakeet failed: oom"):
        transcribe_parakeet(VID, "", recording_download(seen), bad)
    assert not seen["dir"].exists()


def test_parakeet_default_maps_sentences(monkeypatch):
    calls = []
    class FakeModel:
        def transcribe(self, path, **kwargs):
            calls.append((path, kwargs))
            return SimpleNamespace(sentences=[SimpleNamespace(start=2.0, text=" Hello there. ")])
    fake_module = SimpleNamespace(from_pretrained=lambda repo: calls.append(repo) or FakeModel())
    monkeypatch.setitem(sys.modules, "parakeet_mlx", fake_module)
    t = transcribe_parakeet(VID, "", fake_download)
    assert t.segments == (Segment(2.0, "Hello there."),)
    assert calls[0] == PARAKEET_MODEL and calls[1][0].endswith(f"{VID}.m4a")


class FakeYDL:
    error = None
    params = None

    def __init__(self, params):
        FakeYDL.params = params

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def extract_info(self, url, download):
        if FakeYDL.error:
            raise FakeYDL.error
        assert download is True
        return {"id": VID, "ext": "webm"}

    def prepare_filename(self, info):
        return FakeYDL.params["outtmpl"].replace("%(id)s", info["id"]).replace("%(ext)s", info["ext"])


@pytest.fixture
def fake_ydl(monkeypatch):
    FakeYDL.error = None
    monkeypatch.setattr(whisper.yt_dlp, "YoutubeDL", FakeYDL)
    return FakeYDL


def test_download_audio_uses_bestaudio_and_node(fake_ydl, tmp_path):
    path = download_audio(VID, tmp_path)
    assert path == tmp_path / f"{VID}.webm"
    assert fake_ydl.params["format"] == "bestaudio/best"
    assert fake_ydl.params["js_runtimes"] == {"node": {}}


def test_download_audio_block_becomes_blocked_error(fake_ydl, tmp_path):
    fake_ydl.error = yt_dlp.utils.DownloadError("ERROR: HTTP Error 429: Too Many Requests")
    with pytest.raises(BlockedError, match="blocking"):
        download_audio(VID, tmp_path)


def test_download_audio_other_error_becomes_unavailable(fake_ydl, tmp_path):
    fake_ydl.error = yt_dlp.utils.DownloadError("ERROR: [youtube] x: Video unavailable")
    with pytest.raises(VideoUnavailableError):
        download_audio(VID, tmp_path)


def test_download_audio_without_until_downloads_everything(fake_ydl, tmp_path):
    download_audio(VID, tmp_path)
    assert "download_ranges" not in fake_ydl.params


def test_download_audio_until_downloads_normally_then_cuts_locally(fake_ydl, tmp_path, monkeypatch):
    calls = []
    def fake_run(cmd, check, capture_output):
        calls.append(cmd)
        Path(cmd[-1]).write_bytes(b"clip")
    monkeypatch.setattr(whisper.subprocess, "run", fake_run)
    path = download_audio(VID, tmp_path, until=1800.0)
    assert "download_ranges" not in fake_ydl.params   # ranged downloads are throttled by YouTube
    source = str(tmp_path / f"{VID}.webm")
    assert calls == [["ffmpeg", "-y", "-loglevel", "error", "-i", source, "-t", "1800.0", "-c", "copy",
                      str(path)]]
    assert path.parent == tmp_path and path.suffix == ".webm" and path.read_bytes() == b"clip"


def test_failed_cut_gives_readable_error(fake_ydl, tmp_path, monkeypatch):
    def fake_run(cmd, check, capture_output):
        raise subprocess.CalledProcessError(1, cmd, stderr=b"bad input")
    monkeypatch.setattr(whisper.subprocess, "run", fake_run)
    with pytest.raises(TranscriptionError, match="Could not cut the audio"):
        download_audio(VID, tmp_path, until=1800.0)


def test_stale_audio_dirs_are_swept_and_fresh_ones_kept(tmp_path):
    import os
    old, fresh, other = (tmp_path / n for n in ("ytlearn-audio-old", "ytlearn-audio-new", "unrelated"))
    for d in (old, fresh, other):
        d.mkdir()
        (d / "a.m4a").write_bytes(b"x")
    now = 1_000_000.0
    stale = now - whisper.STALE_AUDIO_SECONDS - 1
    for d in (old, other):
        os.utime(d, (stale, stale))
    os.utime(fresh, (now, now))
    whisper.sweep_stale_audio(tmp_path, now)
    assert not old.exists() and fresh.exists() and other.exists()


def test_run_local_sweeps_before_download(monkeypatch):
    swept = []
    monkeypatch.setattr(whisper, "sweep_stale_audio", lambda root, now: swept.append(root))
    transcribe_whisper(VID, fake_download, lambda p: {"language": "en", "segments": []})
    assert len(swept) == 1
