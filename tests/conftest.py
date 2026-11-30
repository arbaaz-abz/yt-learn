import pytest

from ytlearn.models import Chapter, VideoMeta


@pytest.fixture(autouse=True)
def isolated_library(tmp_path, monkeypatch):
    lib = tmp_path / "library"
    monkeypatch.setenv("YTLEARN_LIBRARY", str(lib))
    return lib


@pytest.fixture
def sample_meta():
    return VideoMeta(
        id="dQw4w9WgXcQ",
        title='Is "Faith" Healthy: A Debate',
        channel="Debate Channel",
        url="https://www.youtube.com/watch?v=dQw4w9WgXcQ",
        published="2026-10-02",
        duration=5530.0,
        description="A debate about faith.\nSecond line.",
        chapters=(Chapter(0.0, "Opening"),),
    )
