import yaml

from ytlearn.models import Chapter, Segment, Transcript, VideoMeta
from ytlearn.transcript_md import group_by_chapter, merge_segments, render_transcript


def test_merge_cleans_markup():
    segs = (Segment(0, "hello &amp; "), Segment(1, ""), Segment(2, "[Music]\nwelcome back."))
    merged = merge_segments(segs)
    assert merged[0].start == 0
    assert merged[0].text == "hello & [Music] welcome back."


def test_merge_drops_whitespace_only_fragments_and_collapses_spaces():
    segs = (Segment(0, "   \n "), Segment(3, "it&#39;s   a\ttest."), Segment(4, " "))
    assert merge_segments(segs) == (Segment(3, "it's a test."),)


def test_merge_of_nothing_is_empty():
    assert merge_segments(()) == ()


def test_merge_splits_at_sentence_end_and_caps_length():
    segs = tuple(Segment(i, f"word{i}.") for i in range(3))
    assert [s.text for s in merge_segments(segs)] == ["word0.", "word1.", "word2."]
    long = tuple(Segment(i, "lorem ipsum dolor") for i in range(40))
    merged = merge_segments(long)
    assert all(len(s.text) <= 300 for s in merged)
    assert " ".join(s.text for s in merged) == " ".join(["lorem ipsum dolor"] * 40)


def test_merge_treats_question_and_exclamation_as_sentence_end():
    segs = (Segment(0, "why?"), Segment(1, "because!"), Segment(2, "ok"))
    assert [s.text for s in merge_segments(segs)] == ["why?", "because!", "ok"]


def test_group_by_chapters_with_leading_start_group():
    chapters = (Chapter(30, "Intro"), Chapter(90, "Main"))
    segs = (Segment(5, "a."), Segment(40, "b."), Segment(100, "c."))
    groups = group_by_chapter(segs, chapters)
    assert [(c.title, [s.text for s in ss]) for c, ss in groups] == [
        ("Start", ["a."]), ("Intro", ["b."]), ("Main", ["c."])]


def test_no_start_group_when_first_chapter_covers_beginning():
    chapters = (Chapter(0, "Intro"), Chapter(60, "Main"))
    groups = group_by_chapter((Segment(0, "a."), Segment(61, "b.")), chapters)
    assert [c.title for c, _ in groups] == ["Intro", "Main"]


def test_empty_chapters_are_dropped_and_unsorted_chapters_handled():
    chapters = (Chapter(90, "Main"), Chapter(0, "Intro"), Chapter(30, "Empty"))
    groups = group_by_chapter((Segment(5, "a."), Segment(95, "b.")), chapters)
    assert [c.title for c, _ in groups] == ["Intro", "Main"]


def test_group_without_chapters_uses_five_minute_blocks():
    segs = (Segment(10, "a."), Segment(310, "b."))
    assert [c.title for c, _ in group_by_chapter(segs, ())] == ["0:00", "5:00"]


def test_five_minute_blocks_skip_silent_gaps():
    segs = (Segment(10, "a."), Segment(910, "b."))
    groups = group_by_chapter(segs, ())
    assert [(c.start, c.title) for c, _ in groups] == [(0, "0:00"), (900, "15:00")]


def _front_and_body(md):
    front, _, body = md.partition("\n---\n")
    return yaml.safe_load(front.removeprefix("---\n")), body


def test_render_transcript_layout(sample_meta):
    md = render_transcript(sample_meta, Transcript((Segment(5, "Hi."),), "captions-manual"), "2026-11-29")
    meta, body = _front_and_body(md)
    assert meta["source"] == "captions-manual"
    assert "## Description\n" in body and "## Chapters\n" in body
    assert "## [0:00] Opening\n" in body and "[0:05] Hi." in body


def test_render_front_matter_fields_in_spec_order(sample_meta):
    md = render_transcript(sample_meta, Transcript((), "captions-auto"), "2026-11-29")
    meta, _ = _front_and_body(md)
    assert list(meta) == ["id", "title", "channel", "url", "published", "duration", "source", "fetched"]
    assert meta["title"] == sample_meta.title
    assert meta["duration"] == "1:32:10"
    assert meta["published"] == "2026-10-02" and meta["fetched"] == "2026-11-29"


def test_render_lists_chapters_and_handles_missing_ones(sample_meta):
    with_chapters = render_transcript(sample_meta, Transcript((), "captions-auto"), "2026-11-29")
    assert "## Chapters\n- [0:00] Opening\n" in with_chapters
    bare = VideoMeta("dQw4w9WgXcQ", "T", "", "u", "", 0, "", ())
    md = render_transcript(bare, Transcript((Segment(301, "Late."),), "captions-auto"), "2026-11-29")
    assert "## Chapters\nNone.\n" in md and "## Description\nNone.\n" in md
    assert "## [5:00] 5:00\n[5:01] Late." in md
