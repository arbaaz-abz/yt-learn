"""Check that every quote in a source note is really on the source's page.

``ytt verify`` records the result in three CLI-owned front-matter fields of
the source note. ``quote_check_hash`` fingerprints the URL and quotes, so a
later edit to either makes the stored result stale.
"""

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

import yaml

from ytlearn.errors import YttError
from ytlearn.frontmatter import split_front_matter
from ytlearn.library import Doc, Library, relative
from ytlearn.pagefetch import PageUnavailable, fetch_page_text
from ytlearn.quotes import CLAIMS_HEADING, find_quote, normalize, parse_claims, quote_problem, quotes_hash
from ytlearn.storage import write_atomic

VERIFIED, FAILED, UNREACHABLE = "verified", "failed", "unreachable"
MISSING, STALE = "missing", "stale"
STATUS_FIELD, DATE_FIELD, HASH_FIELD = "quote_check", "quote_check_date", "quote_check_hash"
CHECK_FIELDS = (STATUS_FIELD, DATE_FIELD, HASH_FIELD)
NOT_FOUND = "not found on the page"
NO_QUOTE = "claim has no quote"
SNIPPET_CHARS = 50
MAX_PARALLEL_FETCHES = 8

Fetcher = Callable[[str], str]


@dataclass(frozen=True)
class QuoteResult:
    claim: str
    quote: str
    problem: str | None  # None when the quote was found


@dataclass(frozen=True)
class SourceCheck:
    slug: str
    status: str
    reason: str
    results: tuple[QuoteResult, ...] = ()


def _slug(doc: Doc) -> str:
    return doc.path.stem


def _pairs(doc: Doc) -> tuple[tuple[str, str], ...]:
    return tuple((c.text, q) for c in parse_claims(doc.body) for q in (c.quotes or ("",)))


def _result(claim: str, quote: str, page: str) -> QuoteResult:
    if not quote:
        return QuoteResult(claim, quote, NO_QUOTE)
    problem = quote_problem(quote) or (None if find_quote(quote, page) else NOT_FOUND)
    return QuoteResult(claim, quote, problem)


def check_source(doc: Doc, fetch: Fetcher = fetch_page_text) -> SourceCheck:
    """Fetch the source's page and look for each of its quotes."""
    slug, url, pairs = _slug(doc), str(doc.meta.get("url") or "").strip(), _pairs(doc)
    if not pairs:
        return SourceCheck(slug, FAILED, f"no claims under '## {CLAIMS_HEADING}'")
    if not url:
        return SourceCheck(slug, FAILED, "source has no url")
    try:
        page = normalize(fetch(url))
    except PageUnavailable as err:
        return SourceCheck(slug, UNREACHABLE, str(err))
    results = tuple(_result(claim, quote, page) for claim, quote in pairs)
    found = sum(1 for r in results if r.problem is None)
    status = VERIFIED if found == len(results) else FAILED
    return SourceCheck(slug, status, f"{found}/{len(results)} quotes found", results)


def current_hash(doc: Doc) -> str:
    return quotes_hash(str(doc.meta.get("url") or ""), parse_claims(doc.body))


def check_state(doc: Doc) -> str:
    """``missing``, ``stale``, or the stored status when it is still current."""
    status = doc.meta.get(STATUS_FIELD)
    if status not in (VERIFIED, FAILED, UNREACHABLE):
        return MISSING
    if doc.meta.get(HASH_FIELD) != current_hash(doc):
        return STALE
    return str(status)


def _record(doc: Doc, check: SourceCheck, today: str) -> None:
    meta, body = split_front_matter(doc.path.read_text(encoding="utf-8"))
    kept = {k: v for k, v in meta.items() if k not in CHECK_FIELDS}
    stamp = {STATUS_FIELD: check.status, DATE_FIELD: today, HASH_FIELD: current_hash(doc)}
    front = yaml.safe_dump({**kept, **stamp}, sort_keys=False, allow_unicode=True, width=10_000)
    write_atomic(doc.path, f"---\n{front}---\n{body}")


def _needs_check(doc: Doc, today: str) -> bool:
    """New or changed quotes, or a page that was unreachable on an earlier day."""
    state = check_state(doc)
    if state == UNREACHABLE:
        return str(doc.meta.get(DATE_FIELD) or "") != today
    return state in (MISSING, STALE)


def _select(lib: Library, slugs: tuple[str, ...], check_all: bool, today: str) -> tuple[Doc, ...]:
    by_slug = {_slug(d): d for d in lib.sources}
    unknown = tuple(s for s in slugs if s not in by_slug)
    if unknown:
        raise YttError(f"no source note sources/{unknown[0]}.md")
    if slugs:
        return tuple(by_slug[s] for s in dict.fromkeys(slugs))
    ordered = tuple(sorted(lib.sources, key=_slug))
    return ordered if check_all else tuple(d for d in ordered if _needs_check(d, today))


def verify_sources(lib: Library, slugs: tuple[str, ...], check_all: bool,
                   fetch: Fetcher, today: str) -> tuple[SourceCheck, ...]:
    """Check the named sources, every source, or (default) those needing a check; record each result.

    Pages are fetched in parallel; results come back in slug order. A page
    found unreachable today is not retried by default, only when named or
    with ``check_all``.
    """
    docs = _select(lib, slugs, check_all, today)
    if not docs:
        return ()
    checks = []
    with ThreadPoolExecutor(max_workers=min(MAX_PARALLEL_FETCHES, len(docs))) as pool:
        # Record each result as it arrives (in order), so a run stopped part-way keeps what it checked.
        for doc, check in zip(docs, pool.map(lambda d: check_source(d, fetch), docs), strict=True):
            _record(doc, check, today)
            checks.append(check)
    return tuple(checks)


# ---------- library warnings (used by ``ytt index``) ----------

def _snippet(text: str) -> str:
    return text if len(text) <= SNIPPET_CHARS else text[:SNIPPET_CHARS].rstrip() + "…"


def _content_warnings(doc: Doc) -> tuple[str, ...]:
    claims = parse_claims(doc.body)
    if not claims:
        return (f"has no claims under '## {CLAIMS_HEADING}'",)
    no_quote = tuple(f"claim '{_snippet(c.text)}' has no quote" for c in claims if not c.quotes)
    weak = tuple(f"quote '{_snippet(q)}': {quote_problem(q)}"
                 for c in claims for q in c.quotes if quote_problem(q))
    return no_quote + weak


def _state_warning(doc: Doc) -> tuple[str, ...]:
    slug, state = _slug(doc), check_state(doc)
    messages = {
        MISSING: f"quotes not checked; run `ytt verify {slug}`",
        STALE: f"quotes or URL changed since the last check; run `ytt verify {slug}`",
        FAILED: f"quote check failed; run `ytt verify {slug}` for details",
    }
    return (messages[state],) if state in messages else ()


def quote_warnings(lib: Library) -> tuple[str, ...]:
    """Warnings for missing or weak quotes and for missing, stale or failed checks."""
    return tuple(
        f"{relative(lib.root, doc.path)}: {problem}"
        for doc in sorted(lib.sources, key=_slug)
        for problem in (*_content_warnings(doc), *_state_warning(doc))
    )


def unreachable_sources(lib: Library) -> tuple[str, ...]:
    """Slugs whose current quotes could not be checked because the page could not be read."""
    return tuple(_slug(d) for d in sorted(lib.sources, key=_slug) if check_state(d) == UNREACHABLE)
