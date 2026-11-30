import pytest

from helpers import write_doc
from ytlearn.library import load_library
from ytlearn.outlets import host_of, outlet_for, outlet_slug, outlet_warnings

EVIDENCE = "## Evidence\n- Funded by the state broadcaster budget [en-wikipedia-org-rt-tv]\n"


def outlet(lib, slug="rt-com", body=EVIDENCE, **overrides):
    meta = {"domain": "rt.com", "name": "RT", "ownership": "state-controlled",
            "funder": "Russian government (ANO TV-Novosti)", "leaning": "pro-Kremlin",
            "reliability": "usable-with-caveat", "updated": "2026-11-30", **overrides}
    return write_doc(lib / "outlets" / f"{slug}.md", {k: v for k, v in meta.items() if v is not None}, body)


def source(lib, slug, url):
    return write_doc(lib / "sources" / f"{slug}.md", {"url": url, "title": slug}, "## Claims used\n")


def warnings(lib):
    return outlet_warnings(load_library(lib))


@pytest.mark.parametrize("url, host", [
    ("https://www.RT.com/news/1/", "rt.com"),
    ("http://news.yale.edu/2022/x", "news.yale.edu"),
    ("https://example.org:8080/a?b=c", "example.org"),
    ("not a url", ""),
])
def test_host_of(url, host):
    assert host_of(url) == host


def test_outlet_slug():
    assert outlet_slug("en.wikipedia.org") == "en-wikipedia-org"


def test_outlet_for_matches_domain_and_subdomains_most_specific_first(isolated_library):
    outlet(isolated_library, "yale-edu", domain="yale.edu", name="Yale")
    outlet(isolated_library, "news-yale-edu", domain="news.yale.edu", name="Yale News")
    outlets = load_library(isolated_library).outlets
    assert outlet_for("news.yale.edu", outlets).meta["name"] == "Yale News"
    assert outlet_for("law.yale.edu", outlets).meta["name"] == "Yale"
    assert outlet_for("notyale.edu", outlets) is None
    assert outlet_for("", outlets) is None


def test_complete_outlet_and_covered_source_give_no_warnings(isolated_library):
    outlet(isolated_library)
    source(isolated_library, "rt-com-story", "https://www.rt.com/news/1/")
    source(isolated_library, "en-wikipedia-org-rt-tv", "https://en.wikipedia.org/wiki/RT")
    outlet(isolated_library, "wikipedia-org", domain="wikipedia.org", name="Wikipedia", ownership="community",
           funder="Wikimedia Foundation (donations)", leaning="none evident", reliability="trusted")
    assert warnings(isolated_library) == ()


def test_source_without_outlet_note(isolated_library):
    source(isolated_library, "salon-com-x", "https://www.salon.com/2024/x/")
    assert warnings(isolated_library) == (
        "sources/salon-com-x.md: no outlet note for salon.com; add outlets/salon-com.md",)


def test_source_without_url_is_left_to_quote_checks(isolated_library):
    source(isolated_library, "nourl-x", "")
    assert warnings(isolated_library) == ()


@pytest.mark.parametrize("field", ["domain", "name", "ownership", "funder", "leaning", "reliability", "updated"])
def test_outlet_missing_field(isolated_library, field):
    outlet(isolated_library, **{field: None})
    assert f"outlets/rt-com.md: missing '{field}'" in warnings(isolated_library)


def test_outlet_bad_enums(isolated_library):
    outlet(isolated_library, ownership="propaganda", reliability="great")
    assert warnings(isolated_library) == (
        "outlets/rt-com.md: ownership 'propaganda' is not one of: " + ", ".join(
            ("state-controlled", "public-broadcaster", "government", "party", "private", "nonprofit",
             "academic", "community", "individual", "unknown")),
        "outlets/rt-com.md: reliability 'great' is not one of: trusted, usable-with-caveat, unconfirmed, refuted",
    )


def test_outlet_evidence_must_cite_a_source(isolated_library):
    outlet(isolated_library, body="## Evidence\n- Funded by the state, everyone knows.\n## Notes\n[x-y]\n")
    assert warnings(isolated_library) == ("outlets/rt-com.md: '## Evidence' cites no source",)


def test_duplicate_outlet_domain(isolated_library):
    outlet(isolated_library)
    outlet(isolated_library, "rt-com-2", domain="RT.com")
    assert warnings(isolated_library) == (
        "outlets/rt-com-2.md: domain rt.com is also used by outlets/rt-com.md",)


def test_outlet_without_evidence_section(isolated_library):
    outlet(isolated_library, body="## Notes\nCites [en-wikipedia-org-rt-tv] outside Evidence.\n")
    assert warnings(isolated_library) == ("outlets/rt-com.md: '## Evidence' cites no source",)
