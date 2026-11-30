"""Network tests: hit YouTube and download models. Run with:

    uv run pytest -m network -o addopts=""
"""

import tempfile
from pathlib import Path

import pytest

from ytlearn.fetch import fetch_video
from ytlearn.frontmatter import split_front_matter

pytestmark = pytest.mark.network

ZOO = "jNQXAC9IVRw"  # "Me at the zoo", 19 s, captioned, English


def leftover_audio(video_id: str) -> list[Path]:
    tmp = Path(tempfile.gettempdir())
    return [p for p in (*tmp.glob("*"), *tmp.glob("ytlearn-audio-*/*")) if video_id in p.name]


def read_meta(path: Path) -> tuple[dict, str]:
    return split_front_matter(path.read_text(encoding="utf-8"))


def test_fast_fetch_uses_captions(isolated_library):
    result = fetch_video(ZOO, fast=True)
    meta, body = read_meta(result.path)
    assert result.created and meta["source"].startswith("captions-")
    assert meta["id"] == ZOO and meta["title"] and meta["duration"] == "0:19"
    assert "## Description" in body and "\n[0:0" in body


def test_default_fetch_follows_source_order(isolated_library):
    result = fetch_video(ZOO)
    meta, _ = read_meta(result.path)
    secondary = result.path.parent / "captions-auto.md"
    if meta["source"] == "captions-manual":
        assert not secondary.exists()
    else:
        assert meta["source"].startswith("parakeet:")
        if secondary.exists():
            assert read_meta(secondary)[0]["source"] == "captions-auto"
    assert leftover_audio(ZOO) == []


@pytest.mark.parametrize("engine,prefix", [("whisper", "whisper:"), ("parakeet", "parakeet:")])
def test_local_engine_transcribes_and_cleans_up(isolated_library, engine, prefix):
    result = fetch_video(ZOO, force_local=True, engine=engine)
    meta, body = read_meta(result.path)
    assert meta["source"].startswith(prefix)
    assert "elephant" in body.lower()
    assert leftover_audio(ZOO) == []
