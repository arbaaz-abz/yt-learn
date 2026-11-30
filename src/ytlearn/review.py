"""Spaced review: when each topic is next due, from ``mode: test`` sessions.

A test session lists topics in ``solid`` and ``shaky``. Per topic, results are
taken in date order (file name breaks ties) across every video:

- latest shaky → due the next day;
- latest solid after anything else (or first) → due in 7 days;
- latest two solid in a row → due in 30 days.

A topic in both lists of one session counts as shaky.
"""

from dataclasses import dataclass
from datetime import date, timedelta

from ytlearn.library import Doc, Library, relative

SOLID, SHAKY = "solid", "shaky"
TEST_MODE = "test"
SHAKY_DAYS, SOLID_DAYS, SOLID_AGAIN_DAYS = 1, 7, 30


@dataclass(frozen=True)
class ReviewRow:
    topic: str
    last_tested: date
    result: str
    next_review: date


@dataclass(frozen=True)
class _Event:
    when: date
    order: str
    topic: str
    result: str


def _slugs(value) -> tuple[str, ...]:
    if value is None:
        return ()
    items = value if isinstance(value, (list, tuple)) else (value,)
    return tuple(str(item).strip() for item in items if item is not None and str(item).strip())


def _is_test(doc: Doc) -> bool:
    return str(doc.meta.get("mode") or "").strip().lower() == TEST_MODE


def _has_results(doc: Doc) -> bool:
    return bool(_slugs(doc.meta.get(SOLID)) or _slugs(doc.meta.get(SHAKY)))


def _date(value) -> date | None:
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value).strip())
    except ValueError:
        return None


def _events(doc: Doc) -> tuple[_Event, ...]:
    when = _date(doc.meta.get("date"))
    if when is None:
        return ()
    shaky = _slugs(doc.meta.get(SHAKY))
    solid = tuple(s for s in _slugs(doc.meta.get(SOLID)) if s not in shaky)
    return tuple(_Event(when, doc.path.name, topic, result)
                 for result, topics in ((SHAKY, shaky), (SOLID, solid)) for topic in dict.fromkeys(topics))


def _interval(results: tuple[str, ...]) -> int:
    if results[-1] == SHAKY:
        return SHAKY_DAYS
    return SOLID_AGAIN_DAYS if results[-2:] == (SOLID, SOLID) else SOLID_DAYS


def _row(topic: str, events: tuple[_Event, ...]) -> ReviewRow:
    last = events[-1]
    days = _interval(tuple(e.result for e in events))
    return ReviewRow(topic, last.when, last.result, last.when + timedelta(days=days))


def review_rows(sessions: tuple[Doc, ...]) -> tuple[ReviewRow, ...]:
    """One row per tested topic, sorted by next review date, then topic."""
    events = sorted((e for doc in sessions if _is_test(doc) for e in _events(doc)),
                    key=lambda e: (e.when, e.order))
    topics = dict.fromkeys(e.topic for e in events)
    rows = (_row(t, tuple(e for e in events if e.topic == t)) for t in topics)
    return tuple(sorted(rows, key=lambda r: (r.next_review, r.topic)))


def _session_warnings(root, doc: Doc, topic_slugs: frozenset[str]) -> tuple[str, ...]:
    rel = relative(root, doc.path)
    bad_date = () if _date(doc.meta.get("date")) else (
        f"{rel}: test session needs a date (YYYY-MM-DD) to schedule review",)
    unknown = tuple(f"{rel}: '{slug}' in {field} is not a topic page"
                    for field in (SOLID, SHAKY) for slug in _slugs(doc.meta.get(field))
                    if slug not in topic_slugs)
    return unknown + bad_date


def review_warnings(lib: Library, topic_slugs: frozenset[str]) -> tuple[str, ...]:
    """Warnings for test results that name no topic page or have no usable date."""
    tested = sorted((d for d in lib.sessions if _is_test(d) and _has_results(d)), key=lambda d: d.path)
    return tuple(w for doc in tested for w in _session_warnings(lib.root, doc, topic_slugs))
