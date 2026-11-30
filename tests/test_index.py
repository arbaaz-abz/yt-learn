import pytest

from helpers import write_doc, write_video
from ytlearn.index import check_library, render_index
from ytlearn.library import load_library
from ytlearn.quotes import parse_claims, quotes_hash

VID = "dQw4w9WgXcQ"
FIELDS = ("Who holds it", "Strongest case", "Primary voice", "Key evidence", "Endorsement test")


def viewpoint(name, voice, evidence, skip=()):
    values = {
        "Who holds it": "Some scholars.",
        "Strongest case": "A strong case.",
        "Primary voice": f"[{voice}]",
        "Genuine insight": "A real point.",
        "Load-bearing assumption": "An assumption.",
        "Key evidence": f"[{evidence}], [{voice}]",
        "Main criticisms": "Some criticisms.",
        "Endorsement test": "yes, a supporter would sign this.",
    }
    lines = "\n".join(f"- {k}: {v}" for k, v in values.items() if k not in skip)
    return f"### {name}\n{lines}\n"


def topic_body(first=None, second=None):
    first = first or viewpoint("Healthy", "alpha-org-a", "beta-org-b")
    second = second or viewpoint("Harmful", "gamma-org-c", "delta-org-d")
    return (f"## Definition and scope\nFacts [alpha-org-a].\n## Background\nHistory.\n"
            f"## Viewpoints\n{first}{second}## Open disputes\n- A crux (empirical)\n## Sources\n")


def write_topic(lib, slug="faith", body=None, **meta):
    fields = {"title": "Faith", "aliases": ["belief"], "summary": "Trust in the unseen.",
              "updated": "2026-11-29", "related": [], "videos": [VID], **meta}
    return write_doc(lib / "topics" / f"{slug}.md", fields, body if body is not None else topic_body())


SOURCE_BODY = "## Claims used\n- A claim (topics/faith.md)\n  > the exact words from the page\n"


def write_source(lib, slug, url=None):
    url = url or f"https://{slug}.example.com/page"
    meta = {"url": url, "title": slug, "author": "Org",
            "date": "2026-01-01", "type": "academic", "leaning": "none stated",
            "reliability": "trusted", "quote_check": "verified", "quote_check_date": "2026-11-30",
            "quote_check_hash": quotes_hash(url, parse_claims(SOURCE_BODY))}
    return write_doc(lib / "sources" / f"{slug}.md", meta, SOURCE_BODY)


def write_outlet(lib, slug="example-com", domain="example.com", evidence="[alpha-org-a]"):
    meta = {"domain": domain, "name": "Example", "ownership": "academic", "funder": "Tuition",
            "leaning": "none evident", "reliability": "trusted", "updated": "2026-11-30"}
    return write_doc(lib / "outlets" / f"{slug}.md", meta, f"## Evidence\n- A university {evidence}\n")


def write_session(lib, mode="debate", body=None, name="2026-11-29-1200-healthy.md"):
    meta = {"question": "Is faith healthy?", "mode": mode, "summary": "Asked; answered.",
            "date": "2026-11-29", "topics": ["faith"]}
    default = "## Question\n...\n## Where the disagreement really lies\n- Crux (values)\n"
    return write_doc(lib / "videos" / VID / "sessions" / name, meta, body if body is not None else default)


@pytest.fixture
def valid_library(isolated_library):
    write_video(isolated_library, VID, "Is Faith Healthy?")
    write_topic(isolated_library)
    for slug in ("alpha-org-a", "beta-org-b", "gamma-org-c", "delta-org-d"):
        write_source(isolated_library, slug)
    write_outlet(isolated_library)
    write_session(isolated_library)
    return isolated_library


def warnings(root):
    return check_library(load_library(root))


def test_valid_library_has_no_warnings(valid_library):
    assert warnings(valid_library) == ()


def test_missing_cited_source(valid_library):
    (valid_library / "sources" / "beta-org-b.md").unlink()
    assert warnings(valid_library) == ("topics/faith.md: viewpoint 'Healthy' cites missing source [beta-org-b]",)


def test_markdown_links_are_not_citations(valid_library):
    body = topic_body().replace("Facts [alpha-org-a].", "See [the report](https://x.org) [x].")
    write_topic(valid_library, body=body)
    assert warnings(valid_library) == ()


def test_missing_source_cited_in_topic_prose(valid_library):
    body = topic_body().replace("Facts [alpha-org-a].", "Facts [alpha-org-a] [ghost-org-x].")
    write_topic(valid_library, body=body)
    assert warnings(valid_library) == ("topics/faith.md: cites missing source [ghost-org-x]",)


def test_missing_source_cited_in_session(valid_library):
    write_session(valid_library, mode="understand", body="## Answer\nSee [ghost-org-x] at [0:05].\n")
    assert warnings(valid_library) == (
        f"videos/{VID}/sessions/2026-11-29-1200-healthy.md: cites missing source [ghost-org-x]",)


def test_unhyphenated_brackets_are_not_citations(valid_library):
    write_session(valid_library, mode="understand", body="## Answer\nPoint [1], note [x], time [12:40].\n")
    assert warnings(valid_library) == ()


def test_duplicate_source_url(valid_library):
    write_source(valid_library, "zeta-org-z", url="https://alpha-org-a.example.com/page/")
    assert warnings(valid_library) == (
        "sources/zeta-org-z.md: duplicate source URL https://alpha-org-a.example.com/page "
        "(also in sources/alpha-org-a.md)",)


def test_duplicate_topic_alias(valid_library):
    write_topic(valid_library, slug="trust", title="Trust", aliases=["BELIEF"], videos=[])
    assert warnings(valid_library) == (
        "topics/trust.md: name 'belief' is also used by topics/faith.md",)


def test_alias_matching_another_topics_slug_is_duplicate(valid_library):
    write_topic(valid_library, slug="trust", title="Trust", aliases=["Faith"], videos=[])
    assert warnings(valid_library) == ("topics/trust.md: name 'faith' is also used by topics/faith.md",)


def test_topic_links_unknown_video(valid_library):
    write_topic(valid_library, videos=[VID, "jNQXAC9IVRw"])
    assert warnings(valid_library) == ("topics/faith.md: links unknown video jNQXAC9IVRw",)


@pytest.mark.parametrize("field", FIELDS)
def test_viewpoint_missing_required_field(valid_library, field):
    first = viewpoint("Healthy", "alpha-org-a", "beta-org-b", skip=(field,))
    write_topic(valid_library, body=topic_body(first=first))
    found = warnings(valid_library)
    assert f"topics/faith.md: viewpoint 'Healthy' is missing '{field}'" in found


def test_viewpoint_field_with_empty_value_counts_as_missing(valid_library):
    first = viewpoint("Healthy", "alpha-org-a", "beta-org-b").replace(
        "- Who holds it: Some scholars.", "- Who holds it:   ")
    write_topic(valid_library, body=topic_body(first=first))
    assert warnings(valid_library) == ("topics/faith.md: viewpoint 'Healthy' is missing 'Who holds it'",)


def test_viewpoint_with_one_source(valid_library):
    first = viewpoint("Healthy", "alpha-org-a", "alpha-org-a")
    write_topic(valid_library, body=topic_body(first=first))
    assert warnings(valid_library) == ("topics/faith.md: viewpoint 'Healthy' cites 1 source; needs at least 2",)


def test_uncontested_topic_needs_no_viewpoints(valid_library):
    write_topic(valid_library, body="## Definition and scope\nFacts.\n## Background\nHistory.\n## Sources\n")
    assert warnings(valid_library) == ()


def test_debate_session_without_cruxes(valid_library):
    path = write_session(valid_library, body="## Question\n...\n## Answer\n...\n")
    rel = path.relative_to(valid_library).as_posix()
    assert warnings(valid_library) == (f"{rel}: debate session has no '## Where the disagreement really lies' section",)


def test_cruxes_heading_is_case_insensitive(valid_library):
    write_session(valid_library, body="## where the Disagreement really lies\n- x\n")
    assert warnings(valid_library) == ()


def test_understand_session_needs_no_cruxes(valid_library):
    write_session(valid_library, mode="understand", body="## Answer\n...\n")
    assert warnings(valid_library) == ()


def test_broken_front_matter_warns(valid_library):
    (valid_library / "topics" / "broken.md").write_text("---\ntitle: [unclosed\n---\n")
    found = warnings(valid_library)
    assert len(found) == 1 and found[0].startswith("topics/broken.md: front matter is not valid YAML")


def test_index_derives_video_topics(valid_library):
    index = render_index(load_library(valid_library))
    assert f"| {VID} | Is Faith Healthy? | 2026-10-02 | faith | 1 |" in index


def test_index_lists_topics(valid_library):
    index = render_index(load_library(valid_library))
    assert "| faith | Faith | belief | Trust in the unseen. | " + VID + " |" in index


def test_index_rows_are_sorted_and_cells_escaped(valid_library):
    write_video(valid_library, "aaaaaaaaaaa", "Pipes | and\nnewlines")
    write_topic(valid_library, slug="aardvark", title="Aardvark", aliases=[], videos=[])
    index = render_index(load_library(valid_library))
    assert index.index("| aaaaaaaaaaa |") < index.index(f"| {VID} |")
    topics = index.partition("## Topics")[2]
    assert topics.index("| aardvark |") < topics.index("| faith |")
    assert "Pipes \\| and newlines" in index


def test_index_for_empty_library(isolated_library):
    index = render_index(load_library(isolated_library))
    assert "## Videos\nNone yet.\n" in index and "## Topics\nNone yet.\n" in index


def test_index_still_renders_with_broken_file(valid_library):
    (valid_library / "topics" / "broken.md").write_text("---\ntitle: [unclosed\n---\n")
    index = render_index(load_library(valid_library))
    assert f"| {VID} |" in index and "| faith |" in index


def test_scalar_aliases_and_null_videos_are_tolerated(valid_library):
    write_topic(valid_library, slug="hope", title="Hope", aliases="optimism", videos=None,
                body="## Definition and scope\nFacts.\n")
    lib = load_library(valid_library)
    assert check_library(lib) == ()
    assert "| hope | Hope | optimism | Trust in the unseen. |  |" in render_index(lib)


def test_source_quote_problems_are_library_warnings(valid_library):
    path = valid_library / "sources" / "beta-org-b.md"
    path.write_text(path.read_text().replace("the exact words from the page", "other words on the page"))
    assert warnings(valid_library) == (
        "sources/beta-org-b.md: quotes or URL changed since the last check; run `ytt verify beta-org-b`",)


def test_outlet_problems_are_library_warnings(valid_library):
    (valid_library / "outlets" / "example-com.md").unlink()
    assert warnings(valid_library)[0] == (
        "sources/alpha-org-a.md: no outlet note for alpha-org-a.example.com; add outlets/alpha-org-a-example-com.md")


def test_missing_source_cited_in_outlet_note(valid_library):
    write_outlet(valid_library, evidence="[ghost-org-x]")
    assert warnings(valid_library) == ("outlets/example-com.md: cites missing source [ghost-org-x]",)


def write_test_session(lib, name="2026-11-01-1000-quiz", **results):
    meta = {"question": "Test", "mode": "test", "summary": "s", "date": "2026-11-01", "topics": ["faith"],
            **results}
    return write_doc(lib / "videos" / VID / "sessions" / f"{name}.md", meta, "## Question\nTest\n")


def test_index_has_review_table_from_test_sessions(isolated_library):
    write_video(isolated_library, VID)
    write_topic(isolated_library)
    write_test_session(isolated_library, shaky=["faith"])
    text = render_index(load_library(isolated_library))
    assert "## Review\n| topic | last tested | result | next review |" in text
    assert "| faith | 2026-11-01 | shaky | 2026-11-02 |" in text


def test_index_has_no_review_section_without_test_results(isolated_library):
    write_video(isolated_library, VID)
    write_test_session(isolated_library)
    assert "## Review" not in render_index(load_library(isolated_library))


def test_review_warnings_are_library_warnings(isolated_library):
    write_video(isolated_library, VID)
    write_topic(isolated_library)
    write_test_session(isolated_library, solid=["faith", "ghost"])
    assert f"videos/{VID}/sessions/2026-11-01-1000-quiz.md: 'ghost' in solid is not a topic page" in \
        check_library(load_library(isolated_library))
