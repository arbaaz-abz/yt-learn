from dataclasses import dataclass

import pytest
from youtube_transcript_api import (
    AgeRestricted,
    IpBlocked,
    PoTokenRequired,
    RequestBlocked,
    TranscriptsDisabled,
    VideoUnavailable,
    VideoUnplayable,
    YouTubeDataUnparsable,
)

from ytlearn.captions import fetch_captions
from ytlearn.errors import NonEnglishError, VideoUnavailableError, YttError
from ytlearn.models import Segment

VID = "x" * 11


@dataclass(frozen=True)
class FakeSnippet:
    text: str
    start: float


@dataclass(frozen=True)
class FakeTrack:
    language_code: str
    is_generated: bool
    text: str = "hello"
    fetch_raises: Exception | None = None

    def fetch(self):
        if self.fetch_raises:
            raise self.fetch_raises
        return [FakeSnippet(self.text, 1.0)]


def track(code, generated, text="hello", fetch_raises=None):
    return FakeTrack(code, generated, text, fetch_raises)


class FakeApi:
    def __init__(self, tracks=(), raises=None):
        self.tracks = tuple(tracks)
        self.raises = raises
        self.calls = 0

    def list(self, video_id):
        self.calls += 1
        if self.raises:
            raise self.raises
        return iter(self.tracks)


def make(exc):
    if exc is VideoUnplayable:
        return exc(VID, "Video unplayable", [])
    return exc(VID)


def test_prefers_manual_english_over_auto():
    api = FakeApi([track("en", generated=True, text="auto"), track("en-GB", generated=False, text="manual")])
    result = fetch_captions(VID, api)
    assert result.source == "captions-manual" and result.segments[0].text == "manual"
    assert api.calls == 1


def test_uses_auto_english_when_no_manual():
    assert fetch_captions(VID, FakeApi([track("en", True)])).source == "captions-auto"


def test_segments_keep_start_and_raw_text():
    result = fetch_captions(VID, FakeApi([track("en", False, text="a &amp; b")]))
    assert result.segments == (Segment(1.0, "a &amp; b"),)


def test_english_manual_wins_over_non_english_generated():
    api = FakeApi([track("de", True), track("en", False, text="manual")])
    assert fetch_captions(VID, api).source == "captions-manual"


def test_non_english_generated_track_raises():
    with pytest.raises(NonEnglishError, match="English"):
        fetch_captions(VID, FakeApi([track("de", True), track("fr", False)]))


def test_only_manual_non_english_falls_back():   # no ASR track -> language unknown -> Whisper decides
    assert fetch_captions(VID, FakeApi([track("fr", False)])) is None


def test_no_tracks_falls_back():
    assert fetch_captions(VID, FakeApi([])) is None


@pytest.mark.parametrize("exc", [TranscriptsDisabled, RequestBlocked, IpBlocked, PoTokenRequired])
def test_fallback_errors_return_none(exc):
    assert fetch_captions(VID, FakeApi(raises=make(exc))) is None


@pytest.mark.parametrize("exc", [RequestBlocked, PoTokenRequired])
def test_fallback_errors_during_track_fetch_return_none(exc):
    api = FakeApi([track("en", False, fetch_raises=make(exc))])
    assert fetch_captions(VID, api) is None


@pytest.mark.parametrize("exc", [AgeRestricted, VideoUnavailable, VideoUnplayable])
def test_fatal_errors_raise_unavailable(exc):
    with pytest.raises(VideoUnavailableError):
        fetch_captions(VID, FakeApi(raises=make(exc)))


def test_other_library_errors_become_readable_ytt_error():
    with pytest.raises(YttError, match="Could not read captions") as info:
        fetch_captions(VID, FakeApi(raises=make(YouTubeDataUnparsable)))
    assert "github" not in str(info.value).lower()


def test_generic_network_errors_propagate():
    with pytest.raises(ConnectionError):
        fetch_captions(VID, FakeApi(raises=ConnectionError("reset")))
