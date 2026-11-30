"""Render a transcript as chapter-grouped Markdown with YAML front matter."""

import html
import re

import yaml

from ytlearn.models import Chapter, Segment, Transcript, VideoMeta
from ytlearn.timefmt import format_ts

MAX_LINE_CHARS = 300
BLOCK_SECONDS = 300
SENTENCE_ENDINGS = (".", "?", "!")
START_TITLE = "Start"
NONE_TEXT = "None."
_WHITESPACE = re.compile(r"\s+")


def _clean(text: str) -> str:
    return _WHITESPACE.sub(" ", html.unescape(text)).strip()


def _append(lines: tuple[Segment, ...], seg: Segment) -> tuple[Segment, ...]:
    if not lines:
        return (seg,)
    last = lines[-1]
    joined = f"{last.text} {seg.text}"
    if last.text.endswith(SENTENCE_ENDINGS) or len(joined) > MAX_LINE_CHARS:
        return (*lines, seg)
    return (*lines[:-1], Segment(last.start, joined))


def merge_segments(segments: tuple[Segment, ...]) -> tuple[Segment, ...]:
    """Clean caption fragments and merge them into ~sentence-sized lines.

    HTML entities are unescaped, whitespace collapsed and empty fragments
    dropped. A new line starts after a sentence end or when appending would
    pass MAX_LINE_CHARS.
    """
    lines: tuple[Segment, ...] = ()
    for seg in segments:
        text = _clean(seg.text)
        if text:
            lines = _append(lines, Segment(seg.start, text))
    return lines


def _chapter_for(seg: Segment, chapters: tuple[Chapter, ...]) -> Chapter:
    current = Chapter(0, START_TITLE)
    for chapter in chapters:
        if chapter.start <= seg.start:
            current = chapter
    return current


def _blocks_for(segments: tuple[Segment, ...], block_seconds: int) -> tuple[Chapter, ...]:
    starts = sorted({int(seg.start // block_seconds) * block_seconds for seg in segments})
    return tuple(Chapter(start, format_ts(start)) for start in starts)


def group_by_chapter(
    segments: tuple[Segment, ...],
    chapters: tuple[Chapter, ...],
    block_seconds: int = BLOCK_SECONDS,
) -> tuple[tuple[Chapter, tuple[Segment, ...]], ...]:
    """Group segments under chapters, or fixed time blocks when there are none.

    Segments before the first chapter go in a leading ``Start`` group.
    Groups without segments are dropped.
    """
    ordered = tuple(sorted(chapters, key=lambda c: c.start))
    if not ordered:
        ordered = _blocks_for(segments, block_seconds)
    groups: dict[Chapter, tuple[Segment, ...]] = {}
    for seg in segments:
        chapter = _chapter_for(seg, ordered)
        groups = {**groups, chapter: (*groups.get(chapter, ()), seg)}
    return tuple(sorted(groups.items(), key=lambda item: item[0].start))


def _front_matter(meta: VideoMeta, source: str, fetched: str, until: float | None) -> str:
    fields = {
        "id": meta.id,
        "title": meta.title,
        "channel": meta.channel,
        "url": meta.url,
        "published": meta.published,
        "duration": format_ts(meta.duration),
        **({} if until is None else {"until": format_ts(until)}),
        "source": source,
        "fetched": fetched,
    }
    dumped = yaml.safe_dump(fields, sort_keys=False, allow_unicode=True, width=10_000)
    return f"---\n{dumped}---\n"


def _chapter_list(chapters: tuple[Chapter, ...]) -> str:
    if not chapters:
        return NONE_TEXT
    ordered = sorted(chapters, key=lambda c: c.start)
    return "\n".join(f"- [{format_ts(c.start)}] {c.title}" for c in ordered)


def _group_text(chapter: Chapter, segments: tuple[Segment, ...]) -> str:
    lines = "\n".join(f"[{format_ts(s.start)}] {s.text}" for s in segments)
    return f"## [{format_ts(chapter.start)}] {chapter.title}\n{lines}"


def render_transcript(meta: VideoMeta, transcript: Transcript, fetched: str, until: float | None = None) -> str:
    """Return the full ``transcript.md`` text; ``until`` marks a transcript cut at that time."""
    lines = merge_segments(transcript.segments)
    groups = group_by_chapter(lines, meta.chapters)
    sections = (
        f"## Description\n{meta.description.strip() or NONE_TEXT}",
        f"## Chapters\n{_chapter_list(meta.chapters)}",
        *(_group_text(chapter, segs) for chapter, segs in groups),
    )
    return _front_matter(meta, transcript.source, fetched, until) + "\n\n".join(sections) + "\n"
