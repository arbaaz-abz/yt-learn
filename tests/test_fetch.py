import pytest
import requests

from ytlearn.captions import BLOCKED_CAPTIONS, NO_CAPTIONS, Captions
from ytlearn.errors import NonEnglishError, VideoUnavailableError, YttError
from ytlearn.fetch import FetchResult, fetch_video
from ytlearn.models import Segment, Transcript


def fail_if_called(*args, **kwargs):
    raise AssertionError("must not be called")


NO_ENGINES = {"whisper": fail_if_called, "parakeet": fail_if_called}


MANUAL = Transcript((Segment(0, "Hi."),), "captions-manual")
AUTO = Transcript((Segment(0, "hi"),), "captions-auto")
PARAKEET = Transcript((Segment(0, "Hi."),), "parakeet:parakeet-tdt-0.6b-v2")


def captions_ok(video_id):
    return Captions(manual=MANUAL)


def no_captions(video_id):
    return NO_CAPTIONS


def auto_only(video_id):
    return Captions(auto=AUTO)


def ok_fakes(meta):
    return {"metadata": lambda i: meta, "captions": captions_ok, "transcribers": NO_ENGINES,
            "today": lambda: "2026-11-29"}


def transcript_path(lib, meta):
    return lib / "videos" / meta.id / "transcript.md"


def test_fetch_writes_transcript_with_captions(isolated_library, sample_meta):
    r = fetch_video(sample_meta.id, **ok_fakes(sample_meta))
    assert r == FetchResult(transcript_path(isolated_library, sample_meta), True)
    text = r.path.read_text()
    assert "source: captions-manual" in text and "fetched: '2026-11-29'" in text


def test_fetch_accepts_url(isolated_library, sample_meta):
    r = fetch_video(f"https://youtu.be/{sample_meta.id}", **ok_fakes(sample_meta))
    assert r.path == transcript_path(isolated_library, sample_meta)


def test_explicit_root_overrides_env(tmp_path, isolated_library, sample_meta):
    other = tmp_path / "other"
    r = fetch_video(sample_meta.id, root=other, **ok_fakes(sample_meta))
    assert r.path == transcript_path(other, sample_meta) and not isolated_library.exists()


def test_creates_library_and_agents_md_on_first_run(isolated_library, sample_meta):
    assert not isolated_library.exists()
    fetch_video(sample_meta.id, **ok_fakes(sample_meta))
    assert (isolated_library / "AGENTS.md").exists()
    assert (isolated_library / "topics").is_dir() and (isolated_library / "sources").is_dir()


def test_existing_video_not_refetched(isolated_library, sample_meta):
    fetch_video(sample_meta.id, **ok_fakes(sample_meta))
    r = fetch_video(sample_meta.id, metadata=fail_if_called, captions=fail_if_called,
                    transcribers=NO_ENGINES)
    assert r == FetchResult(transcript_path(isolated_library, sample_meta), False)


def test_refresh_overwrites(isolated_library, sample_meta):
    fetch_video(sample_meta.id, **ok_fakes(sample_meta))
    engines = {**NO_ENGINES, "parakeet": lambda m: PARAKEET}
    r = fetch_video(sample_meta.id, refresh=True,
                    **{**ok_fakes(sample_meta), "captions": no_captions, "transcribers": engines})
    assert r.created and "source: parakeet:" in r.path.read_text()


@pytest.mark.parametrize("engine,source", [("whisper", "whisper:whisper-large-v3-turbo"),
                                           ("parakeet", "parakeet:parakeet-tdt-0.6b-v2")])
def test_force_local_implies_refresh_and_skips_captions(isolated_library, sample_meta, engine, source):
    fetch_video(sample_meta.id, **ok_fakes(sample_meta))
    engines = {**NO_ENGINES, engine: lambda m: Transcript((Segment(0, "Hi."),), source)}
    r = fetch_video(sample_meta.id, force_local=True, engine=engine, metadata=lambda i: sample_meta,
                    captions=fail_if_called, transcribers=engines)
    assert r.created and f"source: {source}" in r.path.read_text()


def test_no_captions_uses_parakeet_by_default_and_writes_no_secondary(isolated_library, sample_meta):
    r = fetch_video(sample_meta.id, metadata=lambda i: sample_meta, captions=no_captions,
                    transcribers={**NO_ENGINES, "parakeet": lambda m: PARAKEET})
    assert "source: parakeet:" in r.path.read_text()
    assert not (r.path.parent / "captions-auto.md").exists()


def test_whisper_engine_used_when_chosen(isolated_library, sample_meta):
    whisper = Transcript((Segment(0, "Hi."),), "whisper:whisper-large-v3-turbo")
    r = fetch_video(sample_meta.id, engine="whisper", metadata=lambda i: sample_meta, captions=no_captions,
                    transcribers={**NO_ENGINES, "whisper": lambda m: whisper})
    assert "whisper:" in r.path.read_text()


def test_manual_captions_used_alone(isolated_library, sample_meta):
    r = fetch_video(sample_meta.id, **ok_fakes(sample_meta))
    assert "source: captions-manual" in r.path.read_text()
    assert not (r.path.parent / "captions-auto.md").exists()


def test_auto_captions_saved_beside_local_transcript(isolated_library, sample_meta):
    r = fetch_video(sample_meta.id, metadata=lambda i: sample_meta, captions=auto_only,
                    transcribers={**NO_ENGINES, "parakeet": lambda m: PARAKEET})
    assert "source: parakeet:" in r.path.read_text()
    secondary = (r.path.parent / "captions-auto.md").read_text()
    assert "source: captions-auto" in secondary and "[0:00] hi" in secondary


def test_refresh_removes_stale_secondary(isolated_library, sample_meta):
    engines = {**NO_ENGINES, "parakeet": lambda m: PARAKEET}
    first = fetch_video(sample_meta.id, metadata=lambda i: sample_meta, captions=auto_only, transcribers=engines)
    fetch_video(sample_meta.id, refresh=True, **ok_fakes(sample_meta))
    assert not (first.path.parent / "captions-auto.md").exists()


def test_fast_uses_auto_captions_without_local_engine(isolated_library, sample_meta):
    r = fetch_video(sample_meta.id, fast=True, metadata=lambda i: sample_meta, captions=auto_only,
                    transcribers=NO_ENGINES)
    assert "source: captions-auto" in r.path.read_text()
    assert not (r.path.parent / "captions-auto.md").exists()


def test_fast_prefers_manual_captions(isolated_library, sample_meta):
    r = fetch_video(sample_meta.id, fast=True, **ok_fakes(sample_meta))
    assert "source: captions-manual" in r.path.read_text()


def test_fast_without_captions_explains_and_writes_nothing(isolated_library, sample_meta):
    with pytest.raises(YttError, match="without --fast"):
        fetch_video(sample_meta.id, fast=True, metadata=lambda i: sample_meta, captions=no_captions,
                    transcribers=NO_ENGINES)
    assert not isolated_library.exists()


def test_fast_and_force_local_conflict_before_network(isolated_library, sample_meta):
    with pytest.raises(YttError, match="--fast"):
        fetch_video(sample_meta.id, fast=True, force_local=True, metadata=fail_if_called,
                    captions=fail_if_called, transcribers=NO_ENGINES)


def test_transcriber_receives_metadata(isolated_library, sample_meta):
    seen = []
    def parakeet(meta):
        seen.append(meta)
        return PARAKEET
    fetch_video(sample_meta.id, engine="parakeet", metadata=lambda i: sample_meta,
                captions=no_captions, transcribers={**NO_ENGINES, "parakeet": parakeet})
    assert seen == [sample_meta]


def test_unknown_engine_rejected_before_network(isolated_library, sample_meta):
    with pytest.raises(YttError, match="Unknown engine 'vosk'"):
        fetch_video(sample_meta.id, engine="vosk", metadata=fail_if_called, captions=fail_if_called,
                    transcribers=NO_ENGINES)


def test_invalid_url_raises_before_network():
    with pytest.raises(YttError, match="Not a YouTube"):
        fetch_video("https://vimeo.com/1", metadata=fail_if_called, captions=fail_if_called,
                    transcribers=NO_ENGINES)


@pytest.mark.parametrize("err", [NonEnglishError("not English"), ConnectionError("reset"),
                                 requests.ConnectionError("dns"), TimeoutError("slow"),
                                 VideoUnavailableError("gone")])
def test_failures_write_nothing(isolated_library, sample_meta, err):
    def boom(i): raise err
    with pytest.raises(YttError):
        fetch_video(sample_meta.id, metadata=lambda i: sample_meta, captions=boom,
                    transcribers=NO_ENGINES)
    assert not transcript_path(isolated_library, sample_meta).parent.exists()
    assert not isolated_library.exists()


def test_network_error_mid_fetch_has_one_clear_message(isolated_library, sample_meta):
    def boom(i): raise ConnectionError("Connection reset by peer")
    with pytest.raises(YttError) as info:
        fetch_video(sample_meta.id, metadata=lambda i: sample_meta, captions=boom,
                    transcribers=NO_ENGINES)
    assert str(info.value) == f"Network error while fetching {sample_meta.id}: Connection reset by peer"


def test_network_error_in_metadata_is_wrapped(isolated_library, sample_meta):
    def boom(i): raise requests.Timeout("read timed out")
    with pytest.raises(YttError, match="Network error"):
        fetch_video(sample_meta.id, metadata=boom, captions=fail_if_called, transcribers=NO_ENGINES)


def test_failed_refresh_keeps_existing_transcript(isolated_library, sample_meta):
    first = fetch_video(sample_meta.id, **ok_fakes(sample_meta))
    before = first.path.read_text()
    def boom(i): raise ConnectionError("reset")
    with pytest.raises(YttError):
        fetch_video(sample_meta.id, refresh=True, metadata=lambda i: sample_meta, captions=boom,
                    transcribers=NO_ENGINES)
    assert first.path.read_text() == before


def test_unwritable_library_gives_readable_error(isolated_library, sample_meta):
    isolated_library.parent.mkdir(parents=True, exist_ok=True)
    isolated_library.write_text("a file, not a folder")
    with pytest.raises(YttError, match="Could not write to the library"):
        fetch_video(sample_meta.id, **ok_fakes(sample_meta))


LONG = Transcript((Segment(0, "Start."), Segment(1799, "Edge."), Segment(1800, "Past."), Segment(5000, "Late.")),
                  "parakeet:parakeet-tdt-0.6b-v2")


def test_until_trims_main_and_secondary_and_records_it(isolated_library, sample_meta):
    auto = Transcript(LONG.segments, "captions-auto")
    r = fetch_video(sample_meta.id, until=1800.0, metadata=lambda i: sample_meta,
                    captions=lambda i: Captions(auto=auto),
                    transcribers={**NO_ENGINES, "parakeet": lambda m: LONG})
    for path in (r.path, r.path.parent / "captions-auto.md"):
        text = path.read_text()
        assert "Edge." in text and "Past." not in text and "Late." not in text
        assert "until: '30:00'" in text


def test_without_until_nothing_is_trimmed(isolated_library, sample_meta):
    r = fetch_video(sample_meta.id, metadata=lambda i: sample_meta, captions=no_captions,
                    transcribers={**NO_ENGINES, "parakeet": lambda m: LONG})
    text = r.path.read_text()
    assert "Late." in text and "until:" not in text


def test_until_limits_the_audio_download(isolated_library, sample_meta, monkeypatch):
    seen = {}
    def fake_parakeet(video_id, language, download):
        seen["download"] = download
        return PARAKEET
    monkeypatch.setattr("ytlearn.fetch.transcribe_parakeet", fake_parakeet)
    fetch_video(sample_meta.id, until=1800.0, metadata=lambda i: sample_meta, captions=no_captions)
    assert seen["download"].keywords == {"until": 1800.0}


@pytest.mark.parametrize("until", [0.0, -5.0])
def test_until_must_be_positive(isolated_library, sample_meta, until):
    with pytest.raises(YttError, match="--until"):
        fetch_video(sample_meta.id, until=until, metadata=fail_if_called, captions=fail_if_called,
                    transcribers=NO_ENGINES)


@pytest.mark.parametrize("segments", [(), (Segment(0, "  "),)])
def test_empty_transcript_is_an_error_and_writes_nothing(isolated_library, sample_meta, segments):
    empty = Transcript(segments, "captions-manual")
    with pytest.raises(YttError, match="no text"):
        fetch_video(sample_meta.id, metadata=lambda i: sample_meta,
                    captions=lambda i: Captions(manual=empty), transcribers=NO_ENGINES)
    assert not isolated_library.exists()


def test_until_before_first_line_is_an_error(isolated_library, sample_meta):
    late = Transcript((Segment(120, "Hi."),), "captions-manual")
    with pytest.raises(YttError, match="--until"):
        fetch_video(sample_meta.id, until=60, metadata=lambda i: sample_meta,
                    captions=lambda i: Captions(manual=late), transcribers=NO_ENGINES)


def test_fast_with_blocked_captions_says_blocked(isolated_library, sample_meta):
    with pytest.raises(YttError, match="blocked"):
        fetch_video(sample_meta.id, fast=True, metadata=lambda i: sample_meta,
                    captions=lambda i: BLOCKED_CAPTIONS, transcribers=NO_ENGINES)
    assert not isolated_library.exists()


def test_blocked_captions_fall_back_to_local_with_a_notice(isolated_library, sample_meta):
    r = fetch_video(sample_meta.id, metadata=lambda i: sample_meta, captions=lambda i: BLOCKED_CAPTIONS,
                    transcribers={**NO_ENGINES, "parakeet": lambda m: PARAKEET})
    assert "source: parakeet" in r.path.read_text()
    assert "blocked" in r.notice


def test_unblocked_fetch_has_no_notice(isolated_library, sample_meta):
    assert fetch_video(sample_meta.id, **ok_fakes(sample_meta)).notice == ""


def test_partial_transcript_is_refetched_for_a_full_fetch(isolated_library, sample_meta):
    fetch_video(sample_meta.id, until=60.0, **ok_fakes(sample_meta))
    r = fetch_video(sample_meta.id, **ok_fakes(sample_meta))
    assert r.created and "until:" not in r.path.read_text()


def test_partial_transcript_is_refetched_for_a_longer_until(isolated_library, sample_meta):
    fetch_video(sample_meta.id, until=60.0, **ok_fakes(sample_meta))
    r = fetch_video(sample_meta.id, until=120.0, **ok_fakes(sample_meta))
    assert r.created and "until: '2:00'" in r.path.read_text()


@pytest.mark.parametrize("first, second", [(None, 60.0), (120.0, 60.0), (60.0, 60.0)])
def test_existing_transcript_covering_the_request_is_kept(isolated_library, sample_meta, first, second):
    fetch_video(sample_meta.id, until=first, **ok_fakes(sample_meta))
    assert not fetch_video(sample_meta.id, until=second, **ok_fakes(sample_meta)).created


def test_unreadable_saved_transcript_is_kept(isolated_library, sample_meta):
    path = transcript_path(isolated_library, sample_meta)
    path.parent.mkdir(parents=True)
    path.write_text("no front matter")
    assert not fetch_video(sample_meta.id, **ok_fakes(sample_meta)).created
