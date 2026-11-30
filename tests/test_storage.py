import os

import pytest

from ytlearn.storage import agents_is_current, agents_template, ensure_library, update_agents, write_atomic


def test_write_atomic_writes_and_replaces(tmp_path):
    target = tmp_path / "a" / "file.md"
    write_atomic(target, "one")
    write_atomic(target, "two")
    assert target.read_text() == "two"
    assert sorted(p.name for p in target.parent.iterdir()) == ["file.md"]


def test_write_atomic_leaves_old_file_and_no_temp_on_failure(tmp_path, monkeypatch):
    target = tmp_path / "file.md"
    target.write_text("old")
    def fail(src, dst): raise OSError("disk full")
    monkeypatch.setattr(os, "replace", fail)
    with pytest.raises(OSError, match="disk full"):
        write_atomic(target, "new")
    assert target.read_text() == "old"
    assert [p.name for p in tmp_path.iterdir()] == ["file.md"]


def test_write_atomic_keeps_unicode(tmp_path):
    target = tmp_path / "u.md"
    write_atomic(target, "café — “quotes”")
    assert target.read_text(encoding="utf-8") == "café — “quotes”"


def test_ensure_library_creates_layout_and_agents_md(isolated_library):
    ensure_library(isolated_library)
    for name in ("videos", "topics", "sources", "outlets"):
        assert (isolated_library / name).is_dir()
    agents = (isolated_library / "AGENTS.md").read_text()
    assert "ytt index" in agents and "local-only" in agents


def test_ensure_library_keeps_existing_agents_md(isolated_library):
    isolated_library.mkdir()
    (isolated_library / "AGENTS.md").write_text("custom")
    ensure_library(isolated_library)
    assert (isolated_library / "AGENTS.md").read_text() == "custom"


def test_agents_md_is_current_and_update(isolated_library):
    ensure_library(isolated_library)
    agents = isolated_library / "AGENTS.md"
    assert agents_is_current(isolated_library) and not update_agents(isolated_library)
    agents.write_text("old schema")
    assert not agents_is_current(isolated_library)
    assert update_agents(isolated_library)
    assert agents.read_text() == agents_template()
    assert (isolated_library / "AGENTS.md.bak").read_text() == "old schema"
