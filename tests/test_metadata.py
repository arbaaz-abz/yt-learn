import pytest
import yt_dlp

from ytlearn.errors import BlockedError, VideoUnavailableError, YttError
from ytlearn.metadata import YDL_BASE, download_error, fetch_metadata, to_meta, ydl_params
from ytlearn.models import Chapter

INFO = {"id": "dQw4w9WgXcQ", "title": "T", "channel": "C", "upload_date": "20261002",
        "duration": 5530, "description": "D", "live_status": "not_live", "language": "en",
        "chapters": [{"start_time": 0.0, "end_time": 60, "title": "Opening"}]}


def test_ydl_base_enables_node_runtime():
    assert YDL_BASE == {"quiet": True, "no_warnings": True, "js_runtimes": {"node": {}}}


def test_ydl_params_extends_base_with_silent_logger():
    params = ydl_params(skip_download=True)
    assert params["js_runtimes"] == {"node": {}} and params["skip_download"] is True
    params["logger"].error("ignored")
    params["logger"].warning("ignored")
    params["logger"].debug("ignored")


def test_to_meta_maps_fields():
    m = to_meta(INFO)
    assert m.published == "2026-10-02" and m.chapters == (Chapter(0.0, "Opening"),)
    assert m.url == "https://www.youtube.com/watch?v=dQw4w9WgXcQ"
    assert m.title == "T" and m.channel == "C" and m.duration == 5530
    assert m.description == "D" and m.language == "en"


def test_to_meta_tolerates_missing_optional_fields():
    m = to_meta({"id": "dQw4w9WgXcQ", "title": "T"})
    assert m.channel == "" and m.chapters == () and m.published == ""
    assert m.duration == 0 and m.description == "" and m.language == ""


def test_to_meta_tolerates_null_fields():
    m = to_meta({"id": "dQw4w9WgXcQ", "title": "T", "chapters": None, "duration": None,
                 "description": None, "language": None, "upload_date": None})
    assert m.chapters == () and m.duration == 0 and m.language == ""


def test_uses_uploader_when_channel_missing():
    assert to_meta({**INFO, "channel": None, "uploader": "U"}).channel == "U"


def test_fetch_metadata_passes_watch_url():
    seen = []
    meta = fetch_metadata("dQw4w9WgXcQ", lambda url: seen.append(url) or INFO)
    assert seen == ["https://www.youtube.com/watch?v=dQw4w9WgXcQ"] and meta.title == "T"


@pytest.mark.parametrize("status", ["is_live", "is_upcoming"])
def test_live_videos_rejected(status):
    with pytest.raises(VideoUnavailableError, match="live"):
        fetch_metadata("dQw4w9WgXcQ", lambda url: {**INFO, "live_status": status})


def test_download_error_becomes_unavailable():
    def boom(url): raise yt_dlp.utils.DownloadError("Private video")
    with pytest.raises(VideoUnavailableError, match="Private video"):
        fetch_metadata("dQw4w9WgXcQ", boom)


def test_download_error_message_is_cleaned():
    err = download_error("dQw4w9WgXcQ", yt_dlp.utils.DownloadError(
        "ERROR: [youtube] dQw4w9WgXcQ: Private video. Sign in if you've been granted access to this video"))
    assert isinstance(err, VideoUnavailableError)
    assert str(err) == ("Video dQw4w9WgXcQ is unavailable: Private video. "
                        "Sign in if you've been granted access to this video")


@pytest.mark.parametrize("message", [
    "ERROR: [youtube] x: Sign in to confirm you’re not a bot",
    "ERROR: unable to download video data: HTTP Error 403: Forbidden",
    "ERROR: HTTP Error 429: Too Many Requests",
])
def test_block_messages_become_blocked_error(message):
    err = download_error("dQw4w9WgXcQ", yt_dlp.utils.DownloadError(message))
    assert isinstance(err, BlockedError)
    assert str(err) == "YouTube is blocking requests; try again later"


def test_network_failure_message_becomes_network_error():
    err = download_error("dQw4w9WgXcQ", yt_dlp.utils.DownloadError(
        "ERROR: [youtube] x: Unable to download webpage: <urlopen error [Errno 8] nodename nor servname>"))
    assert type(err) is YttError and str(err).startswith("Network error while fetching dQw4w9WgXcQ")
