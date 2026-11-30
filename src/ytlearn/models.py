"""Immutable data shared across modules."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Segment:
    start: float
    text: str


@dataclass(frozen=True)
class Chapter:
    start: float
    title: str


@dataclass(frozen=True)
class VideoMeta:
    id: str
    title: str
    channel: str
    url: str
    published: str  # YYYY-MM-DD or ""
    duration: float
    description: str
    chapters: tuple[Chapter, ...]
    language: str = ""  # yt-dlp's `language` field or ""


@dataclass(frozen=True)
class Transcript:
    segments: tuple[Segment, ...]
    source: str
