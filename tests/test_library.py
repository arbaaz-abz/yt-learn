import types

import pytest

from helpers import write_doc, write_video
from ytlearn.frontmatter import split_front_matter
from ytlearn.library import Library, find_videos, load_library

VID = "dQw4w9WgXcQ"
OTHER = "jNQXAC9IVRw"


def test_split_front_matter_returns_meta_and_body():
    meta, body = split_front_matter("---\ntitle: T\ncount: 2\n---\n## Body\ntext\n")
    assert meta == {"title": "T", "count": 2} and body == "## Body\ntext\n"


def test_split_front_matter_accepts_empty_front_matter_and_crlf():
    assert split_front_matter("---\n---\nbody") == ({}, "body")
    assert split_front_matter("---\r\ntitle: T\r\n---\r\nbody\r\n") == ({"title": "T"}, "body\n")


def test_split_front_matter_handles_closing_line_at_end_of_file():
    assert split_front_matter("---\ntitle: T\n---") == ({"title": "T"}, "")


@pytest.mark.parametrize("text,problem", [
    ("no front matter here", "missing"),
    ("---\ntitle: T\n", "not closed"),
    ("---\ntitle: [unclosed\n---\n", "not valid YAML"),
    ("---\n- a list\n---\n", "mapping"),
])
def test_split_front_matter_rejects_bad_input(text, problem):
    with pytest.raises(ValueError, match=problem):
        split_front_matter(text)


def test_load_library_collects_all_kinds(isolated_library):
    write_video(isolated_library, VID)
    write_doc(isolated_library / "videos" / VID / "sessions" / "2026-11-29-1200-q.md", {"mode": "understand"})
    write_doc(isolated_library / "topics" / "faith.md", {"title": "Faith"})
    write_doc(isolated_library / "sources" / "example-com-a.md", {"url": "https://example.com/a"})
    lib = load_library(isolated_library)
    assert (len(lib.videos), len(lib.topics), len(lib.sources), len(lib.sessions)) == (1, 1, 1, 1)
    assert lib.errors == () and lib.root == isolated_library
    assert lib.topics[0].meta["title"] == "Faith"


def test_doc_meta_is_read_only(isolated_library):
    write_doc(isolated_library / "topics" / "faith.md", {"title": "Faith"})
    doc = load_library(isolated_library).topics[0]
    assert isinstance(doc.meta, types.MappingProxyType)
    with pytest.raises(TypeError):
        doc.meta["title"] = "x"


def test_broken_front_matter_reported_not_raised(isolated_library):
    write_video(isolated_library, VID)
    broken = isolated_library / "topics" / "broken.md"
    broken.parent.mkdir(parents=True)
    broken.write_text("---\ntitle: [unclosed\n---\n")
    write_doc(isolated_library / "topics" / "fine.md", {"title": "Fine"})
    lib = load_library(isolated_library)
    assert [d.path.name for d in lib.topics] == ["fine.md"] and len(lib.videos) == 1
    assert len(lib.errors) == 1 and lib.errors[0].startswith("topics/broken.md: ")


def test_undecodable_file_reported(isolated_library):
    bad = isolated_library / "sources" / "bin.md"
    bad.parent.mkdir(parents=True)
    bad.write_bytes(b"\xff\xfe\x00garbage")
    lib = load_library(isolated_library)
    assert lib.sources == () and lib.errors[0].startswith("sources/bin.md: ")


def test_load_empty_or_missing_root_returns_empty_library(isolated_library):
    assert load_library(isolated_library) == Library(isolated_library, (), (), (), (), ())
    isolated_library.mkdir()
    assert load_library(isolated_library) == Library(isolated_library, (), (), (), (), ())


@pytest.fixture
def two_videos(isolated_library):
    write_video(isolated_library, VID, "Is Christian Nationalism Healthy?")
    write_video(isolated_library, OTHER, "Me at the zoo")
    return load_library(isolated_library)


def test_find_by_id(two_videos):
    assert [d.meta["id"] for d in find_videos(two_videos, VID)] == [VID]


def test_find_by_url(two_videos):
    found = find_videos(two_videos, f"https://www.youtube.com/watch?v={OTHER}&t=3")
    assert [d.meta["id"] for d in found] == [OTHER]


def test_find_requires_all_words_case_insensitive(two_videos):
    assert [d.meta["id"] for d in find_videos(two_videos, "christian HEALTHY")] == [VID]
    assert find_videos(two_videos, "christian buddhism") == ()


def test_find_eleven_letter_word_falls_back_to_title(two_videos):
    assert [d.meta["id"] for d in find_videos(two_videos, "nationalism")] == [VID]


def test_find_blank_query_matches_nothing(two_videos):
    assert find_videos(two_videos, "   ") == ()


def test_find_tolerates_missing_title(isolated_library):
    write_doc(isolated_library / "videos" / VID / "transcript.md", {"id": VID})
    assert find_videos(load_library(isolated_library), "zoo") == ()
