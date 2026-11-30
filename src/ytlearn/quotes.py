"""Parse the quoted claims in a source note and find quotes in page text.

A source note lists each claim the library relies on under ``## Claims used``,
with one or more verbatim quotes from the page on ``>`` lines below it::

    ## Claims used
    - Wolfe defines Christian nationalism as ... (topics/christian-nationalism.md)
      > a Christian nation acting as such and for itself

Matching ignores case, punctuation and typography (curly quotes, dashes,
ligatures) but not wording. ``...`` in a quote skips a short run of words.
"""

import hashlib
import re
import unicodedata
from dataclasses import dataclass

CLAIMS_HEADING = "Claims used"
MIN_QUOTE_WORDS = 4
MIN_FRAGMENT_WORDS = 3
MAX_GAP_CHARS = 300
HASH_CHARS = 16
_SECTION_RE = re.compile(rf"^## {CLAIMS_HEADING}\s*$", re.IGNORECASE | re.MULTILINE)
_NEXT_SECTION_RE = re.compile(r"^## ", re.MULTILINE)
_ELLIPSIS_RE = re.compile(r"\[\s*(?:\.\.\.|…)\s*\]|\.\.\.|…")
_NON_WORD_RE = re.compile(r"[\W_]+")
# One bracketed letter joined to the next word, as in "[t]he": an editorial change; keep the letter.
_ATTACHED_LETTER_RE = re.compile(r"\[([^\W\d_])\](?=[^\W\d_])")
# Any other single bracketed letter ("[I] said", "noted[a].") is dropped, as the page drops footnote marks.
_LONE_LETTER_RE = re.compile(r"\[[^\W\d_]\]")
# Bracketed words, as in "[the court]": keep the words, drop the brackets.
_EDITORIAL_RE = re.compile(r"\[([^\W\d_]+(?: [^\W\d_]+)*)\]")
FRAGMENT_SEPARATOR = " ... "
_QUOTE_MARKS = "\"“”"


@dataclass(frozen=True)
class Claim:
    text: str
    quotes: tuple[str, ...]


def _claims_section(body: str) -> str:
    match = _SECTION_RE.search(body)
    if not match:
        return ""
    rest = body[match.end():]
    end = _NEXT_SECTION_RE.search(rest)
    return rest[: end.start()] if end else rest


def _add_line(claims: tuple[Claim, ...], line: str) -> tuple[Claim, ...]:
    stripped = line.strip()
    if line.startswith("- "):
        return (*claims, Claim(stripped[2:].strip(), ()))
    if not stripped or not claims:
        return claims
    last = claims[-1]
    if stripped.startswith(">"):
        quote = stripped[1:].strip().strip(_QUOTE_MARKS).strip()
        return (*claims[:-1], Claim(last.text, (*last.quotes, quote))) if quote else claims
    if last.quotes:
        return claims
    return (*claims[:-1], Claim(f"{last.text} {stripped}", ()))


def parse_claims(body: str) -> tuple[Claim, ...]:
    """Return the claims under ``## Claims used``, each with its quotes."""
    claims: tuple[Claim, ...] = ()
    for line in _claims_section(body).split("\n"):
        claims = _add_line(claims, line)
    return claims


def normalize(text: str) -> str:
    """Lowercase words separated by single spaces; punctuation dropped."""
    folded = unicodedata.normalize("NFKC", text).casefold()
    return _NON_WORD_RE.sub(" ", folded).strip()


def unwrap_attached_letters(text: str) -> str:
    """``[t]he`` → ``the``. Shared by page and quote, so both read it the same way."""
    return _ATTACHED_LETTER_RE.sub(r"\1", text)


def _fragments(quote: str) -> tuple[str, ...]:
    marks_handled = _LONE_LETTER_RE.sub(" ", unwrap_attached_letters(quote))
    unbracketed = _EDITORIAL_RE.sub(r"\1", marks_handled)
    parts = (normalize(part) for part in _ELLIPSIS_RE.split(unbracketed))
    return tuple(part for part in parts if part)


def quote_problem(quote: str) -> str | None:
    """Return why a quote is too weak to check, or None if it is fine."""
    fragments = _fragments(quote)
    if sum(len(f.split()) for f in fragments) < MIN_QUOTE_WORDS:
        return f"quote is too short (needs at least {MIN_QUOTE_WORDS} words)"
    if len(fragments) > 1 and any(len(f.split()) < MIN_FRAGMENT_WORDS for f in fragments):
        return f"each part around '...' needs at least {MIN_FRAGMENT_WORDS} words"
    return None


def _match_from(padded: str, fragments: tuple[str, ...], start: int, limit: int | None) -> bool:
    if not fragments:
        return True
    needle = f" {fragments[0]} "
    pos = padded.find(needle, start)
    while pos != -1 and (limit is None or pos <= limit):
        end = pos + len(needle) - 1
        if _match_from(padded, fragments[1:], end, end + MAX_GAP_CHARS):
            return True
        pos = padded.find(needle, pos + 1)
    return False


def find_quote(quote: str, page: str) -> bool:
    """True if ``quote`` appears in ``page`` (already passed through ``normalize``).

    Whole words only. Parts around ``...`` must appear in order, each within
    MAX_GAP_CHARS of the previous one. A quote with a ``quote_problem`` is
    never found.
    """
    if quote_problem(quote):
        return False
    return _match_from(f" {page} ", _fragments(quote), 0, None)


def quotes_hash(url: str, claims: tuple[Claim, ...]) -> str:
    """Fingerprint of the URL and every quote; claim wording does not count."""
    quotes = (FRAGMENT_SEPARATOR.join(_fragments(q)) for claim in claims for q in claim.quotes)
    text = "\n".join((str(url).strip(), *quotes))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:HASH_CHARS]
