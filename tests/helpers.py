"""Shared helpers for building library files in tests."""

from pathlib import Path

import yaml


def write_doc(path: Path, meta: dict, body: str = "") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    front = yaml.safe_dump(meta, sort_keys=False, allow_unicode=True)
    path.write_text(f"---\n{front}---\n{body}", encoding="utf-8")
    return path


def write_video(lib: Path, video_id: str, title: str = "A video", **extra) -> Path:
    meta = {"id": video_id, "title": title, "published": "2026-10-02", **extra}
    return write_doc(lib / "videos" / video_id / "transcript.md", meta, "## Description\nNone.\n")
