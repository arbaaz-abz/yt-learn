"""Spaced review: when each topic is next due, from ``mode: test`` sessions.

A test session lists topics in ``solid`` and ``shaky``. Per topic, results are
taken in date order (file name breaks ties) across every video:

- latest shaky → due the next day;
- latest solid → due in 7 days;
- latest solid, in a run of solids that started at least 7 days earlier
  (so it held across a gap) → due in 30 days.

A topic in both lists of one session counts as shaky.
"""

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from itertools import takewhile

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
    if isinstance(value, datetime):  # YAML reads "2026-11-08 10:00:00" as a datetime
        return value.date()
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


def _interval(events: tuple[_Event, ...]) -> int:
    last = events[-1]
    if last.result == SHAKY:
        return SHAKY_DAYS
    run = tuple(takewhile(lambda e: e.result == SOLID, reversed(events)))
    held = any((last.when - e.when).days >= SOLID_DAYS for e in run[1:])
    return SOLID_AGAIN_DAYS if held else SOLID_DAYS


def _row(topic: str, events: tuple[_Event, ...]) -> ReviewRow:
    last = events[-1]
    days = _interval(events)
    return ReviewRow(topic, last.when, last.result, last.when + timedelta(days=days))


def review_rows(sessions: tuple[Doc, ...]) -> tuple[ReviewRow, ...]:
    """One row per tested topic, sorted by next review date, then topic."""
    events = sorted((e for doc in sessions if _is_test(doc) for e in _events(doc)),
                    key=lambda e: (e.when, e.order))
    topics = dict.fromkeys(e.topic for e in events)
    rows = (_row(t, tuple(e for e in events if e.topic == t)) for t in topics)
    return tuple(sorted(rows, key=lambda r: (r.next_review, r.topic)))


def _ago(days: int) -> str:
    if days == 0:
        return "today"
    return "1 day ago" if days == 1 else f"{days} days ago"


def due_lines(rows: tuple[ReviewRow, ...], today: date) -> tuple[str, ...]:
    """``"<topic> (<result>, tested <N> days ago)"`` for topics due by ``today``, shaky first, oldest first."""
    due = sorted((r for r in rows if r.next_review <= today),
                 key=lambda r: (r.result != SHAKY, r.last_tested, r.topic))
    return tuple(f"{r.topic} ({r.result}, tested {_ago((today - r.last_tested).days)})" for r in due)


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
