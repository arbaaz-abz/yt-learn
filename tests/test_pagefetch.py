import http.client
import socket
from email.message import Message
from urllib.error import HTTPError, URLError

import pytest
import truststore

from ytlearn import pagefetch
from ytlearn.pagefetch import PageUnavailable, fetch_page_text, html_to_text

WORDS = " ".join(f"word{i}" for i in range(60))


class FakeResponse:
    def __init__(self, body: bytes, content_type: str):
        self.body = body
        self.headers = Message()
        self.headers["Content-Type"] = content_type

    def read(self, limit: int = -1) -> bytes:
        return self.body if limit < 0 else self.body[:limit]

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def serve(monkeypatch, body: bytes = b"", content_type: str = "text/html; charset=utf-8", error=None):
    seen = []

    def fake_urlopen(request, timeout, context):
        seen.append((request, timeout, context))
        if error:
            raise error
        return FakeResponse(body, content_type)

    monkeypatch.setattr(pagefetch, "urlopen", fake_urlopen)
    return seen


def test_html_to_text_keeps_visible_text_only():
    html = ("<html><head><title>T</title><style>p{color:red}</style>"
            "<script>var hidden = 1;</script></head><body><p>First&nbsp;para.</p>"
            "<p>Second <b>bold</b> para.</p><noscript>no js</noscript></body></html>")
    text = html_to_text(html)
    assert "First\xa0para." in text and "Second bold para." in text
    assert "hidden" not in text and "color" not in text and "no js" not in text


def test_block_tags_separate_words():
    assert html_to_text("<p>end</p><p>start</p><li>one</li><br>two") == "end start one two"


def test_footnote_markers_are_dropped():
    assert html_to_text("<p>The treaty<sup>[12]</sup> was signed[citation needed] in 1797[a].</p>") == \
        "The treaty was signed in 1797."


def test_fetch_returns_page_text_and_sends_generic_user_agent(monkeypatch):
    seen = serve(monkeypatch, f"<p>{WORDS}</p>".encode())
    assert fetch_page_text("https://example.org/a") == WORDS
    request, timeout, context = seen[0]
    assert request.full_url == "https://example.org/a"
    assert request.get_header("User-agent") == pagefetch.USER_AGENT
    assert timeout == pagefetch.FETCH_TIMEOUT_SECONDS
    assert isinstance(context, truststore.SSLContext)


def test_fetch_plain_text_and_charset(monkeypatch):
    serve(monkeypatch, f"café {WORDS}".encode("latin-1"), "text/plain; charset=latin-1")
    assert fetch_page_text("http://example.org/a.txt").startswith("café word0")


def test_fetch_rejects_non_http_urls(monkeypatch):
    serve(monkeypatch, b"secret")
    for url in ("file:///etc/passwd", "ftp://example.org/x", "example.org"):
        with pytest.raises(PageUnavailable, match="not an http"):
            fetch_page_text(url)


@pytest.mark.parametrize("error, reason", [
    (HTTPError("https://x.org", 403, "Forbidden", Message(), None), "HTTP 403"),
    (URLError("name not known"), "network error: name not known"),
    (socket.timeout("timed out"), "network error: timed out"),
])
def test_fetch_errors_become_page_unavailable(monkeypatch, error, reason):
    serve(monkeypatch, error=error)
    with pytest.raises(PageUnavailable, match=reason):
        fetch_page_text("https://x.org")


def test_fetch_rejects_unsupported_content(monkeypatch):
    serve(monkeypatch, b"%PDF-1.7", "application/pdf")
    with pytest.raises(PageUnavailable, match="unsupported content type application/pdf"):
        fetch_page_text("https://x.org/paper.pdf")


def test_fetch_rejects_huge_pages(monkeypatch):
    monkeypatch.setattr(pagefetch, "MAX_PAGE_BYTES", 10)
    serve(monkeypatch, b"<p>" + b"x" * 20 + b"</p>")
    with pytest.raises(PageUnavailable, match="larger than"):
        fetch_page_text("https://x.org")


def test_fetch_rejects_pages_with_almost_no_text(monkeypatch):
    serve(monkeypatch, b"<div id='app'></div><script>render()</script>")
    with pytest.raises(PageUnavailable, match="almost no text"):
        fetch_page_text("https://x.org")


def test_fetch_unknown_charset_falls_back_to_utf8(monkeypatch):
    serve(monkeypatch, f"<p>naïve {WORDS}</p>".encode(), "text/html; charset=x-made-up")
    assert fetch_page_text("https://x.org").startswith("naïve word0")


def test_unclosed_head_does_not_hide_the_body():
    assert html_to_text("<html><head><title>T</title><body><p>Body text here.</p>") == "T Body text here."


def test_non_ascii_and_space_urls_are_percent_encoded(monkeypatch):
    seen = serve(monkeypatch, f"<p>{WORDS}</p>".encode())
    fetch_page_text("https://en.wikipedia.org/wiki/Erwin_Schrödinger?q=a b")
    assert seen[0][0].full_url == "https://en.wikipedia.org/wiki/Erwin_Schr%C3%B6dinger?q=a%20b"


def test_already_encoded_url_is_not_encoded_twice(monkeypatch):
    seen = serve(monkeypatch, f"<p>{WORDS}</p>".encode())
    fetch_page_text("https://a.org/Schr%C3%B6dinger")
    assert seen[0][0].full_url == "https://a.org/Schr%C3%B6dinger"


@pytest.mark.parametrize("error", [UnicodeEncodeError("ascii", "x", 0, 1, "bad"), ValueError("bad"),
                                   http.client.InvalidURL("bad")])
def test_invalid_url_errors_become_page_unavailable(monkeypatch, error):
    serve(monkeypatch, error=error)
    with pytest.raises(PageUnavailable, match="invalid URL"):
        fetch_page_text("https://a.org/x")


@pytest.mark.parametrize("meta", ['<meta charset="windows-1252">',
                                  '<meta http-equiv="Content-Type" content="text/html; charset=windows-1252">'])
def test_meta_charset_is_used_when_header_has_none(monkeypatch, meta):
    body = f"<html><head>{meta}</head><body><p>caf\u00e9 {WORDS}</p></body></html>".encode("cp1252")
    serve(monkeypatch, body, "text/html")
    assert "caf\u00e9" in fetch_page_text("https://a.org/x")


def test_header_charset_wins_over_meta(monkeypatch):
    body = f'<meta charset="windows-1252"><p>caf\u00e9 {WORDS}</p>'.encode()
    serve(monkeypatch, body, "text/html; charset=utf-8")
    assert "caf\u00e9" in fetch_page_text("https://a.org/x")


def test_linked_numeric_superscripts_are_dropped():
    html = ('<p>was signed<sup><a href="#fn12">12</a></sup> in 1797'
            '<a href="#fn3"><sup>3, 4</sup></a>.</p>')
    assert html_to_text(html) == "was signed in 1797."


def test_unlinked_numeric_superscripts_are_exponents_and_kept():
    assert html_to_text("<p>an area of 5 km<sup>2</sup> and 10<sup>6</sup> people</p>") == \
        "an area of 5 km2 and 106 people"


def test_non_numeric_superscripts_are_kept():
    assert html_to_text("<p>the 1<sup>st</sup> of May and E = mc<sup>2a</sup></p>") == "the 1st of May and E = mc2a"


def test_unclosed_superscript_text_is_kept():
    assert html_to_text("<p>end note<sup>see below") == "end notesee below"
