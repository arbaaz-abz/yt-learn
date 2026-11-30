"""Network test: check quotes against a real, stable page. Run with:

    uv run pytest -m network -o addopts=""
"""

import pytest

from helpers import write_doc
from ytlearn.library import load_library
from ytlearn.pagefetch import fetch_page_text
from ytlearn.quotecheck import verify_sources

pytestmark = pytest.mark.network

FEDERALIST_2 = "https://avalon.law.yale.edu/18th_century/fed02.asp"
BODY = (
    "## Claims used\n"
    "- Jay says Americans share one religion (topics/x.md)\n"
    "  > a people descended from the same ancestors, speaking the same language, professing the same religion\n"
    "- Invented (topics/x.md)\n"
    "  > the Constitution establishes Christianity as the national church\n"
)


def test_real_quote_found_and_invented_quote_rejected(isolated_library):
    write_doc(isolated_library / "sources" / "avalon-law-yale-edu-fed02.md", {"url": FEDERALIST_2}, BODY)
    (check,) = verify_sources(load_library(isolated_library), (), False, fetch_page_text, "2026-11-30")
    assert check.status == "failed" and check.reason == "1/2 quotes found"
    assert [r.problem for r in check.results] == [None, "not found on the page"]
