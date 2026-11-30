import dataclasses

import pytest

from ytlearn.errors import InvalidUrlError, YttError
from ytlearn.models import Segment
from ytlearn.video_id import parse_video_id


@pytest.mark.parametrize("value", [
    "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
    "https://youtube.com/watch?v=dQw4w9WgXcQ&t=42s&list=PL1",
    "https://m.youtube.com/watch?v=dQw4w9WgXcQ",
    "https://youtu.be/dQw4w9WgXcQ?si=abc",
    "https://www.youtube.com/shorts/dQw4w9WgXcQ",
    "https://www.youtube.com/embed/dQw4w9WgXcQ",
    "https://www.youtube.com/live/dQw4w9WgXcQ",
    "www.youtube.com/watch?v=dQw4w9WgXcQ",
    "dQw4w9WgXcQ",
    "  dQw4w9WgXcQ  ",
])
def test_parse_video_id_accepts_known_forms(value):
    assert parse_video_id(value) == "dQw4w9WgXcQ"


@pytest.mark.parametrize("value", [
    "", "hello", "https://vimeo.com/123",
    "https://www.youtube.com/watch?v=short", "https://www.youtube.com/@channel",
    "https://youtu.be/", "https://www.youtube.com/watch",
    "https://evil.com/watch?v=dQw4w9WgXcQ",
])
def test_parse_video_id_rejects_invalid(value):
    with pytest.raises(InvalidUrlError, match="YouTube"):
        parse_video_id(value)


def test_invalid_url_error_is_ytt_error_with_message():
    err = InvalidUrlError("Not a YouTube video URL or ID: x")
    assert isinstance(err, YttError)
    assert str(err) == "Not a YouTube video URL or ID: x"


def test_models_are_frozen():
    with pytest.raises(dataclasses.FrozenInstanceError):
        Segment(0.0, "a").text = "b"
