import pytest

from helpers import write_video
from ytlearn import cli
from ytlearn.errors import NonEnglishError
from ytlearn.fetch import FetchResult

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
