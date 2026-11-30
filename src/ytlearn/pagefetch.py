"""Fetch a web page and return its visible text, for quote checks."""

import http.client
import re
import ssl
from functools import cache
from html.parser import HTMLParser
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

import truststore

FETCH_TIMEOUT_SECONDS = 20
MAX_PAGE_BYTES = 5_000_000
MIN_PAGE_WORDS = 50
USER_AGENT = "Mozilla/5.0 (compatible; ytlearn-quote-check/0.1)"
HTML_TYPES = ("text/html", "application/xhtml+xml")
TEXT_TYPES = (*HTML_TYPES, "text/plain")
ALLOWED_SCHEMES = ("http://", "https://")
# Reserved URL characters plus "%", so encoding is idempotent and only spaces/non-ASCII change.
URL_SAFE_CHARS = ":/?#[]@!$&'()*+,;=%~"
HIDDEN_TAGS = frozenset({"script", "style", "noscript", "template", "svg"})
BLOCK_TAGS = frozenset({
    "address", "article", "aside", "blockquote", "br", "dd", "div", "dl", "dt", "figcaption",
    "footer", "h1", "h2", "h3", "h4", "h5", "h6", "header", "hr", "li", "main", "nav", "ol",
    "p", "pre", "section", "table", "td", "th", "tr", "ul",
})
_FOOTNOTE_RE = re.compile(r"\[\s*(?:\d+|[a-z]|citation needed|note \d+|nb \d+)\s*\]", re.IGNORECASE)
_SPACE_RE = re.compile(r"[ \t\r\n\f\v]+")
_SPACE_BEFORE_PUNCT_RE = re.compile(r" +([.,;:!?])")


class PageUnavailable(Exception):
    """The page could not be fetched or read as text; ``str(err)`` is the reason."""


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.hidden_depth = 0

    def handle_starttag(self, tag: str, attrs) -> None:
        if tag in HIDDEN_TAGS:
            self.hidden_depth += 1
        elif tag in BLOCK_TAGS:
            self.parts.append(" ")

    def handle_endtag(self, tag: str) -> None:
        if tag in HIDDEN_TAGS:
            self.hidden_depth = max(0, self.hidden_depth - 1)
        elif tag in BLOCK_TAGS:
            self.parts.append(" ")

    def handle_data(self, data: str) -> None:
        if not self.hidden_depth:
            self.parts.append(data)


def _tidy(text: str) -> str:
    without_notes = _FOOTNOTE_RE.sub("", text)
    return _SPACE_BEFORE_PUNCT_RE.sub(r"\1", _SPACE_RE.sub(" ", without_notes)).strip()


def html_to_text(html: str) -> str:
    """Visible text of an HTML page, with footnote markers like ``[12]`` removed."""
    parser = _TextExtractor()
    parser.feed(html)
    parser.close()
    return _tidy("".join(parser.parts))


@cache
def _ssl_context() -> ssl.SSLContext:
    """The OS trust store, which (unlike OpenSSL's) completes servers' missing intermediate certificates."""
    return truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)


def _read_limited(response) -> bytes:
    body = response.read(MAX_PAGE_BYTES + 1)
    if len(body) > MAX_PAGE_BYTES:
        raise PageUnavailable(f"page is larger than {MAX_PAGE_BYTES // 1_000_000} MB")
    return body


def _encode_url(url: str) -> str:
    """Percent-encode spaces and non-ASCII characters; leave existing escapes alone."""
    return quote(url, safe=URL_SAFE_CHARS)


def _download(url: str) -> tuple[str, bytes, str]:
    request = Request(_encode_url(url), headers={"User-Agent": USER_AGENT})
    try:
        with urlopen(request, timeout=FETCH_TIMEOUT_SECONDS, context=_ssl_context()) as response:
            content_type = response.headers.get_content_type()
            charset = response.headers.get_content_charset() or "utf-8"
            if content_type not in TEXT_TYPES:
                raise PageUnavailable(f"unsupported content type {content_type}")
            return content_type, _read_limited(response), charset
    except HTTPError as err:
        raise PageUnavailable(f"HTTP {err.code}") from err
    except URLError as err:
        raise PageUnavailable(f"network error: {err.reason}") from err
    except (TimeoutError, OSError) as err:
        raise PageUnavailable(f"network error: {err}") from err
    except (ValueError, http.client.HTTPException) as err:  # UnicodeEncodeError, InvalidURL, bad status line
        raise PageUnavailable(f"invalid URL or response: {err}") from err


def _decode(body: bytes, charset: str) -> str:
    try:
        return body.decode(charset, errors="replace")
    except LookupError:
        return body.decode("utf-8", errors="replace")


def fetch_page_text(url: str) -> str:
    """Download ``url`` (HTML or plain text) and return its visible text.

    Raises PageUnavailable for non-http(s) URLs, HTTP or network errors,
    other content types (such as PDF), pages over MAX_PAGE_BYTES, and pages
    with fewer than MIN_PAGE_WORDS words (usually pages built by JavaScript).
    """
    if not str(url).startswith(ALLOWED_SCHEMES):
        raise PageUnavailable("not an http(s) URL")
    content_type, body, charset = _download(url)
    raw = _decode(body, charset)
    text = html_to_text(raw) if content_type in HTML_TYPES else _tidy(raw)
    if len(text.split()) < MIN_PAGE_WORDS:
        raise PageUnavailable("page has almost no text (it may need JavaScript)")
    return text
