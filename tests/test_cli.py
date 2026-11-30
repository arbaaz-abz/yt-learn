import pytest

from helpers import write_doc, write_video
from ytlearn import cli
from ytlearn.errors import NonEnglishError
from ytlearn.fetch import FetchResult
from ytlearn.pagefetch import PageUnavailable

VID = "dQw4w9WgXcQ"


def fake_fetch(calls, created=True):
    def fetch(value, **kwargs):
        calls.append((value, kwargs))
        root = cli.library_root()
        path = root / "videos" / VID / "transcript.md"
        write_video(root, VID, "Saved video")
        return FetchResult(path, created)
    return fetch


def test_fetch_prints_path_and_rebuilds_index(monkeypatch, capsys, isolated_library):
    calls = []
    monkeypatch.setattr(cli, "fetch_video", fake_fetch(calls))
    assert cli.main(["fetch", VID]) == 0
    out = capsys.readouterr().out
    assert out.strip() == str(isolated_library / "videos" / VID / "transcript.md")
    assert f"| {VID} | Saved video |" in (isolated_library / "index.md").read_text()
    assert calls == [(VID, {"refresh": False, "force_local": False, "fast": False, "engine": "parakeet", "until": None})]


def test_fetch_passes_flags(monkeypatch, capsys):
    calls = []
    monkeypatch.setattr(cli, "fetch_video", fake_fetch(calls))
    cli.main(["fetch", VID, "--refresh", "--force-local", "--engine", "whisper"])
    assert calls[0][1] == {"refresh": True, "force_local": True, "fast": False, "engine": "whisper", "until": None}


def test_fetch_passes_fast_flag(monkeypatch, capsys):
    calls = []
    monkeypatch.setattr(cli, "fetch_video", fake_fetch(calls))
    cli.main(["fetch", VID, "--fast"])
    assert calls[0][1]["fast"] is True


def test_fetch_existing_video_notes_it_on_stderr(monkeypatch, capsys):
    monkeypatch.setattr(cli, "fetch_video", fake_fetch([], created=False))
    assert cli.main(["fetch", VID]) == 0
    captured = capsys.readouterr()
    assert captured.out.strip().endswith("transcript.md") and "--refresh" in captured.err


def test_unknown_engine_is_rejected_by_parser(capsys):
    with pytest.raises(SystemExit) as info:
        cli.main(["fetch", VID, "--engine", "vosk"])
    assert info.value.code == 2


def test_ytt_error_exit_code_and_stderr(monkeypatch, capsys):
    def boom(value, **kwargs): raise NonEnglishError("This video isn't in English")
    monkeypatch.setattr(cli, "fetch_video", boom)
    assert cli.main(["fetch", VID]) == 1
    captured = capsys.readouterr()
    assert "This video isn't in English" in captured.err
    assert "Traceback" not in captured.err and captured.out == ""


def test_unexpected_errors_are_not_swallowed(monkeypatch):
    def boom(value, **kwargs): raise RuntimeError("bug")
    monkeypatch.setattr(cli, "fetch_video", boom)
    with pytest.raises(RuntimeError, match="bug"):
        cli.main(["fetch", VID])


def test_find_prints_matches(capsys, isolated_library):
    write_video(isolated_library, VID, "Is Christian Nationalism Healthy?")
    write_video(isolated_library, "jNQXAC9IVRw", "Me at the zoo")
    assert cli.main(["find", "christian", "HEALTHY"]) == 0
    out = capsys.readouterr().out.strip().splitlines()
    path = isolated_library / "videos" / VID / "transcript.md"
    assert out == [f"{VID}\tIs Christian Nationalism Healthy?\t{path}"]


def test_find_no_match_exit_1(capsys, isolated_library):
    write_video(isolated_library, VID, "Something else")
    assert cli.main(["find", "zebra"]) == 1
    assert "No saved video matches 'zebra'" in capsys.readouterr().err


def test_index_prints_warning_count(capsys, isolated_library):
    assert cli.main(["index"]) == 0
    assert capsys.readouterr().out.strip() == "0 warnings"
    assert (isolated_library / "index.md").exists()


def test_index_prints_each_warning(capsys, isolated_library):
    broken = isolated_library / "topics" / "broken.md"
    broken.parent.mkdir(parents=True)
    broken.write_text("---\ntitle: [unclosed\n---\n")
    assert cli.main(["index"]) == 0
    lines = capsys.readouterr().out.strip().splitlines()
    assert lines[0].startswith("warning: topics/broken.md: ") and lines[-1] == "1 warning"


def test_init_creates_agents_md(capsys, isolated_library):
    assert cli.main(["init"]) == 0
    assert (isolated_library / "AGENTS.md").exists()
    assert str(isolated_library) in capsys.readouterr().out


def test_init_reports_and_updates_old_agents_md(capsys, isolated_library):
    cli.main(["init"])
    (isolated_library / "AGENTS.md").write_text("old schema")
    capsys.readouterr()
    assert cli.main(["init"]) == 0
    assert "AGENTS.md is out of date; run `ytt init --update`" in capsys.readouterr().out
    assert cli.main(["init", "--update"]) == 0
    assert "Updated AGENTS.md to the current schema (old copy: AGENTS.md.bak)" in capsys.readouterr().out
    assert (isolated_library / "AGENTS.md.bak").read_text() == "old schema"


def test_no_command_shows_usage(capsys):
    with pytest.raises(SystemExit) as info:
        cli.main([])
    assert info.value.code == 2


def test_network_failure_mid_fetch_exits_1_and_writes_nothing(monkeypatch, capsys, isolated_library,
                                                              sample_meta):
    from functools import partial

    from ytlearn.fetch import fetch_video

    def boom(video_id): raise ConnectionError("Connection reset by peer")
    monkeypatch.setattr(cli, "fetch_video", partial(fetch_video, metadata=lambda i: sample_meta, captions=boom))
    assert cli.main(["fetch", sample_meta.id]) == 1
    captured = capsys.readouterr()
    assert captured.err.strip().splitlines() == [
        f"ytt: Network error while fetching {sample_meta.id}: Connection reset by peer"]
    assert captured.out == "" and not isolated_library.exists()


def test_fetch_passes_until_in_seconds(monkeypatch, capsys):
    calls = []
    monkeypatch.setattr(cli, "fetch_video", fake_fetch(calls))
    cli.main(["fetch", VID, "--until", "30:00"])
    assert calls[0][1]["until"] == 1800


def test_fetch_rejects_bad_until(capsys):
    with pytest.raises(SystemExit) as info:
        cli.main(["fetch", VID, "--until", "soon"])
    assert info.value.code == 2 and "time" in capsys.readouterr().err


# ---------- verify ----------

PAGE = "Officials said that turnout rose by twelve percent in rural districts last year."


def quoted_source(lib, slug, quote="turnout rose by twelve percent in rural districts", **extra):
    meta = {"url": f"https://{slug}.org/page", "title": slug, **extra}
    body = f"## Claims used\n- Rural turnout rose 12% (topics/t.md)\n  > {quote}\n"
    return write_doc(lib / "sources" / f"{slug}.md", meta, body)


def fake_page(blocked=()):
    def fetch(url):
        if any(slug in url for slug in blocked):
            raise PageUnavailable("HTTP 403")
        return PAGE
    return fetch


def test_verify_reports_each_source_and_exits_1_on_failure(monkeypatch, capsys, isolated_library):
    monkeypatch.setattr(cli, "fetch_page_text", fake_page(blocked=("gamma",)))
    quoted_source(isolated_library, "alpha-src")
    quoted_source(isolated_library, "beta-src", quote="turnout fell sharply in every rural district")
    quoted_source(isolated_library, "gamma-src")
    assert cli.main(["verify"]) == 1
    out = capsys.readouterr().out.splitlines()
    assert out == [
        "verified     alpha-src  1/1 quotes found",
        "FAILED       beta-src  0/1 quotes found",
        '  - not found on the page: "turnout fell sharply in every rural district"',
        "    claim: Rural turnout rose 12% (topics/t.md)",
        "unreachable  gamma-src  HTTP 403",
        "3 checked: 1 verified, 1 failed, 1 unreachable",
    ]
    assert "quote_check: verified" in (isolated_library / "sources" / "alpha-src.md").read_text()


def test_verify_with_nothing_to_check(monkeypatch, capsys, isolated_library):
    monkeypatch.setattr(cli, "fetch_page_text", fake_page())
    quoted_source(isolated_library, "alpha-src")
    assert cli.main(["verify"]) == 0
    capsys.readouterr()
    assert cli.main(["verify"]) == 0
    assert capsys.readouterr().out.strip() == "Nothing to check: every source's current quotes were checked."


def test_verify_named_slugs_and_all(monkeypatch, capsys, isolated_library):
    monkeypatch.setattr(cli, "fetch_page_text", fake_page())
    quoted_source(isolated_library, "alpha-src")
    quoted_source(isolated_library, "beta-src")
    assert cli.main(["verify", "beta-src"]) == 0
    assert capsys.readouterr().out.splitlines()[-1] == "1 checked: 1 verified, 0 failed, 0 unreachable"
    assert cli.main(["verify", "--all"]) == 0
    assert capsys.readouterr().out.splitlines()[-1] == "2 checked: 2 verified, 0 failed, 0 unreachable"


def test_verify_unknown_slug_is_an_error(capsys, isolated_library):
    assert cli.main(["verify", "ghost"]) == 1
    assert "no source note sources/ghost.md" in capsys.readouterr().err


def test_index_notes_unreachable_sources(monkeypatch, capsys, isolated_library):
    monkeypatch.setattr(cli, "fetch_page_text", fake_page(blocked=("gamma",)))
    quoted_source(isolated_library, "gamma-src")
    cli.main(["verify"])
    capsys.readouterr()
    cli.main(["index"])
    out = capsys.readouterr().out
    assert "note: page unreadable, quotes not machine-checked: gamma-src" in out


def test_fetch_prints_notice_to_stderr(monkeypatch, capsys, isolated_library):
    def fetch(value, **kwargs):
        write_video(cli.library_root(), VID, "Saved video")
        return FetchResult(isolated_library / "videos" / VID / "transcript.md", True, "captions were blocked")
    monkeypatch.setattr(cli, "fetch_video", fetch)
    assert cli.main(["fetch", VID]) == 0
    assert "captions were blocked" in capsys.readouterr().err


def test_sigterm_exits_through_cleanup_handlers():
    import signal
    previous = signal.getsignal(signal.SIGTERM)
    try:
        cli.install_signal_handlers()
        with pytest.raises(SystemExit):
            signal.raise_signal(signal.SIGTERM)
    finally:
        signal.signal(signal.SIGTERM, previous)


def test_index_prints_topics_due_today(isolated_library, capsys, monkeypatch):
    write_video(isolated_library, VID)
    write_doc(isolated_library / "topics" / "faith.md",
              {"title": "Faith", "aliases": [], "summary": "s", "updated": "2026-11-01", "related": [],
               "videos": [VID]}, "## Definition and scope\nx\n## Viewpoints\n## Sources\n")
    write_doc(isolated_library / "videos" / VID / "sessions" / "2026-11-01-1000-quiz.md",
              {"question": "q", "mode": "test", "summary": "s", "date": "2026-11-01", "topics": ["faith"],
               "shaky": ["faith"]}, "## Question\nq\n")
    monkeypatch.setattr(cli, "_today", lambda: __import__("datetime").date(2026, 11, 30))
    cli.main(["index"])
    assert "due for review: faith (shaky, tested 29 days ago)" in capsys.readouterr().out
