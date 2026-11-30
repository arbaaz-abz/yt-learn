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

from ytlearn.captions import BLOCKED_CAPTIONS, NO_CAPTIONS, fetch_captions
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


def test_manual_english_returned_alone_without_fetching_auto():
    auto = track("en", generated=True, text="auto", fetch_raises=AssertionError("auto fetched"))
    api = FakeApi([auto, track("en-GB", generated=False, text="manual")])
    result = fetch_captions(VID, api)
    assert result.auto is None
    assert result.manual.source == "captions-manual" and result.manual.segments[0].text == "manual"
    assert api.calls == 1


def test_auto_english_returned_as_auto_when_no_manual():
    result = fetch_captions(VID, FakeApi([track("en", True)]))
    assert result.manual is None and result.auto.source == "captions-auto"


def test_segments_keep_start_and_raw_text():
    result = fetch_captions(VID, FakeApi([track("en", False, text="a &amp; b")]))
    assert result.manual.segments == (Segment(1.0, "a &amp; b"),)


def test_english_manual_wins_over_non_english_generated():
    api = FakeApi([track("de", True), track("en", False, text="manual")])
    assert fetch_captions(VID, api).manual.source == "captions-manual"


def test_non_english_generated_track_raises():
    with pytest.raises(NonEnglishError, match="English"):
        fetch_captions(VID, FakeApi([track("de", True), track("fr", False)]))


def test_only_manual_non_english_gives_no_captions():   # no ASR track -> language unknown -> local engine
    assert fetch_captions(VID, FakeApi([track("fr", False)])) == NO_CAPTIONS


def test_no_tracks_gives_no_captions():
    assert fetch_captions(VID, FakeApi([])) == NO_CAPTIONS


def test_disabled_captions_give_no_captions():
    assert fetch_captions(VID, FakeApi(raises=make(TranscriptsDisabled))) == NO_CAPTIONS


@pytest.mark.parametrize("exc", [RequestBlocked, IpBlocked, PoTokenRequired])
def test_blocked_requests_are_reported_as_blocked(exc):
    assert fetch_captions(VID, FakeApi(raises=make(exc))) == BLOCKED_CAPTIONS


@pytest.mark.parametrize("generated", [False, True])
@pytest.mark.parametrize("exc", [RequestBlocked, PoTokenRequired])
def test_blocked_track_fetch_is_reported_as_blocked(exc, generated):
    api = FakeApi([track("en", generated, fetch_raises=make(exc))])
    assert fetch_captions(VID, api) == BLOCKED_CAPTIONS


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
