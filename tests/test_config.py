from pathlib import Path

from ytlearn.config import library_root


def test_library_root_uses_env(isolated_library):
    assert library_root() == isolated_library


def test_library_root_default_when_env_unset(monkeypatch):
    monkeypatch.delenv("YTLEARN_LIBRARY")
    assert library_root() == Path.home() / "Documents/YTTranscript/library"


def test_library_root_ignores_blank_env(monkeypatch):
    monkeypatch.setenv("YTLEARN_LIBRARY", "   ")
    assert library_root() == Path.home() / "Documents/YTTranscript/library"


def test_library_root_expands_user(monkeypatch):
    monkeypatch.setenv("YTLEARN_LIBRARY", "~/somewhere")
    assert library_root() == Path.home() / "somewhere"
