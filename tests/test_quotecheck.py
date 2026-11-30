import pytest

from helpers import write_doc
from ytlearn.errors import YttError
from ytlearn.frontmatter import split_front_matter
from ytlearn.library import load_library
from ytlearn.pagefetch import PageUnavailable
from ytlearn.quotecheck import (
    check_source,
    quote_warnings,
    unreachable_sources,
    verify_sources,
)
from ytlearn.quotes import parse_claims, quotes_hash

URL = "https://example.org/page"
PAGE = ("The committee found that turnout rose by twelve percent in rural districts. "
        "Officials said the new polling stations were the main reason for the change.")
TODAY = "2026-11-30"


def claims_body(*pairs):
    lines = ["## Claims used"]
    for claim, quotes in pairs:
        lines.append(f"- {claim} (topics/t.md)")
        lines.extend(f"  > {q}" for q in quotes)
    return "\n".join(lines) + "\n"


GOOD = claims_body(("Rural turnout rose 12%", ["turnout rose by twelve percent in rural districts"]))


def source(lib, slug="example-org-page", body=GOOD, url=URL, **extra):
    meta = {"url": url, "title": "Page", "author": "Org", "date": "2026-01-01", "type": "journalism",
            "leaning": "none evident", "reliability": "trusted", **extra}
    return write_doc(lib / "sources" / f"{slug}.md", meta, body)


def doc(lib, slug="example-org-page"):
    return next(d for d in load_library(lib).sources if d.path.stem == slug)


def serves(text=PAGE, error=None):
    calls = []

    def fetch(url):
        calls.append(url)
        if error:
            raise PageUnavailable(error)
        return text
    fetch.calls = calls
    return fetch


def checked(lib, slug="example-org-page", **overrides):
    """Write a source whose stored check matches its current quotes."""
    stamp = {"quote_check": "verified", "quote_check_date": TODAY,
             "quote_check_hash": quotes_hash(URL, parse_claims(GOOD)), **overrides}
    return source(lib, slug, **stamp)


def test_all_quotes_found_is_verified(isolated_library):
    source(isolated_library)
    result = check_source(doc(isolated_library), serves())
    assert result.status == "verified" and result.reason == "1/1 quotes found"


def test_missing_quote_fails_and_names_it(isolated_library):
    body = claims_body(("Rural turnout rose 12%", ["turnout rose by twelve percent in rural districts"]),
                       ("Officials blamed weather", ["officials blamed the bad weather for it"]))
    source(isolated_library, body=body)
    result = check_source(doc(isolated_library), serves())
    assert result.status == "failed" and result.reason == "1/2 quotes found"
    missing = [r for r in result.results if r.problem]
    assert [(r.claim, r.quote, r.problem) for r in missing] == [
        ("Officials blamed weather (topics/t.md)", "officials blamed the bad weather for it",
         "not found on the page")]


def test_claim_without_quote_and_short_quote_fail(isolated_library):
    body = claims_body(("No quote here", []), ("Short", ["turnout rose"]))
    source(isolated_library, body=body)
    result = check_source(doc(isolated_library), serves())
    assert result.status == "failed"
    assert [r.problem for r in result.results] == [
        "claim has no quote", "quote is too short (needs at least 4 words)"]


def test_note_without_claims_fails_without_fetching(isolated_library):
    source(isolated_library, body="## Claims used\n")
    fetch = serves()
    result = check_source(doc(isolated_library), fetch)
    assert (result.status, result.reason, fetch.calls) == ("failed", "no claims under '## Claims used'", [])


def test_note_without_url_fails(isolated_library):
    source(isolated_library, url="")
    result = check_source(doc(isolated_library), serves())
    assert (result.status, result.reason) == ("failed", "source has no url")


def test_unreachable_page(isolated_library):
    source(isolated_library)
    result = check_source(doc(isolated_library), serves(error="HTTP 403"))
    assert (result.status, result.reason) == ("unreachable", "HTTP 403")


def test_verify_records_result_in_front_matter_and_keeps_body(isolated_library):
    path = source(isolated_library)
    verify_sources(load_library(isolated_library), (), False, serves(), TODAY)
    meta, body = split_front_matter(path.read_text())
    assert meta["quote_check"] == "verified"
    assert meta["quote_check_date"] == TODAY
    assert meta["quote_check_hash"] == quotes_hash(URL, parse_claims(GOOD))
    assert meta["reliability"] == "trusted" and body == GOOD


def test_verify_by_default_checks_only_new_changed_or_unreachable(isolated_library):
    checked(isolated_library, "fresh-org-a")
    source(isolated_library, "new-org-b")
    checked(isolated_library, "stale-org-c", quote_check_hash="0" * 16)
    checked(isolated_library, "retry-org-d", quote_check="unreachable", quote_check_date="2026-11-29")
    checked(isolated_library, "failed-org-e", quote_check="failed")
    checked(isolated_library, "tried-today-org-f", quote_check="unreachable")
    results = verify_sources(load_library(isolated_library), (), False, serves(), TODAY)
    assert [r.slug for r in results] == ["new-org-b", "retry-org-d", "stale-org-c"]


def test_unreachable_today_is_retried_when_named_or_all(isolated_library):
    checked(isolated_library, "tried-today-org-f", quote_check="unreachable")
    lib = load_library(isolated_library)
    assert [r.slug for r in verify_sources(lib, ("tried-today-org-f",), False, serves(), TODAY)] == \
        ["tried-today-org-f"]
    assert [r.slug for r in verify_sources(lib, (), True, serves(), TODAY)] == ["tried-today-org-f"]


def test_pages_are_fetched_in_parallel_and_results_keep_order(isolated_library):
    import threading
    slugs = [f"page-org-{i}" for i in range(4)]
    for slug in slugs:
        source(isolated_library, slug, url=f"{URL}/{slug}")
    barrier = threading.Barrier(len(slugs), timeout=5)

    def fetch(url):
        barrier.wait()  # passes only if all fetches run at the same time
        return PAGE
    results = verify_sources(load_library(isolated_library), (), False, fetch, TODAY)
    assert [r.slug for r in results] == slugs and all(r.status == "verified" for r in results)


def test_verify_all_and_named_slugs(isolated_library):
    checked(isolated_library, "fresh-org-a")
    source(isolated_library, "new-org-b")
    lib = load_library(isolated_library)
    assert [r.slug for r in verify_sources(lib, (), True, serves(), TODAY)] == ["fresh-org-a", "new-org-b"]
    assert [r.slug for r in verify_sources(lib, ("fresh-org-a",), False, serves(), TODAY)] == ["fresh-org-a"]


def test_verify_unknown_slug_raises(isolated_library):
    source(isolated_library)
    with pytest.raises(YttError, match="no source note sources/ghost-org.md"):
        verify_sources(load_library(isolated_library), ("ghost-org",), False, serves(), TODAY)


def test_quote_warnings_for_a_checked_library_are_empty(isolated_library):
    checked(isolated_library)
    assert quote_warnings(load_library(isolated_library)) == ()


@pytest.mark.parametrize("overrides, message", [
    ({"quote_check": None}, "quotes not checked; run `ytt verify example-org-page`"),
    ({"quote_check_hash": "0" * 16},
     "quotes or URL changed since the last check; run `ytt verify example-org-page`"),
    ({"quote_check": "failed"}, "quote check failed; run `ytt verify example-org-page` for details"),
])
def test_quote_warnings_for_check_state(isolated_library, overrides, message):
    checked(isolated_library, **overrides)
    assert quote_warnings(load_library(isolated_library)) == (f"sources/example-org-page.md: {message}",)


def test_quote_warnings_for_note_content(isolated_library):
    body = claims_body(("A claim with no quote at all, which is quite long indeed", []),
                       ("Short", ["too short"]))
    source(isolated_library, body=body, quote_check="failed")
    assert quote_warnings(load_library(isolated_library))[:2] == (
        "sources/example-org-page.md: claim 'A claim with no quote at all, which is quite long…' has no quote",
        "sources/example-org-page.md: quote 'too short': quote is too short (needs at least 4 words)",
    )
    source(isolated_library, body="## Claims used\n")
    assert quote_warnings(load_library(isolated_library))[0] == \
        "sources/example-org-page.md: has no claims under '## Claims used'"


def test_unreachable_sources_are_listed_not_warned(isolated_library):
    checked(isolated_library, "ok-org-a")
    checked(isolated_library, "blocked-org-b", quote_check="unreachable")
    lib = load_library(isolated_library)
    assert quote_warnings(lib) == ()
    assert unreachable_sources(lib) == ("blocked-org-b",)


def test_hand_written_check_status_counts_as_not_checked(isolated_library):
    checked(isolated_library, quote_check="manual")
    assert quote_warnings(load_library(isolated_library)) == (
        "sources/example-org-page.md: quotes not checked; run `ytt verify example-org-page`",)


def test_results_before_an_interrupted_fetch_are_kept(isolated_library):
    first = source(isolated_library, "first-org-a", url=f"{URL}/a")
    source(isolated_library, "second-org-b", url=f"{URL}/b")

    def fetch(url):
        if url.endswith("/b"):
            raise KeyboardInterrupt
        return PAGE
    with pytest.raises(KeyboardInterrupt):
        verify_sources(load_library(isolated_library), (), False, fetch, TODAY)
    assert split_front_matter(first.read_text())[0]["quote_check"] == "verified"
