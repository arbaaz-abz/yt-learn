from datetime import date, datetime

from helpers import write_doc
from ytlearn.library import load_library
from ytlearn.review import ReviewRow, due_lines, review_rows, review_warnings

VID, OTHER = "dQw4w9WgXcQ", "LXvv6CbGg8A"


def write_session(lib, name, when, vid=VID, mode="test", **results):
    meta = {"question": "Test", "mode": mode, "summary": "s", "date": when, "topics": [], **results}
    return write_doc(lib / "videos" / vid / "sessions" / f"{name}.md", meta, "## Question\nTest\n")


def rows(lib):
    return review_rows(load_library(lib).sessions)


def row_for(lib, topic):
    return next(r for r in rows(lib) if r.topic == topic)


def test_shaky_is_due_next_day(isolated_library):
    write_session(isolated_library, "2026-11-01-1000-a", "2026-11-01", shaky=["faith"])
    assert rows(isolated_library) == (ReviewRow("faith", date(2026, 11, 1), "shaky", date(2026, 11, 2)),)


def test_first_solid_is_due_in_7_days(isolated_library):
    write_session(isolated_library, "2026-11-01-1000-a", "2026-11-01", solid=["faith"])
    assert row_for(isolated_library, "faith").next_review == date(2026, 11, 8)


def test_two_solids_in_a_row_are_due_in_30_days(isolated_library):
    write_session(isolated_library, "2026-11-01-1000-a", "2026-11-01", solid=["faith"])
    write_session(isolated_library, "2026-11-08-1000-b", "2026-11-08", solid=["faith"])
    assert row_for(isolated_library, "faith") == ReviewRow("faith", date(2026, 11, 8), "solid", date(2026, 12, 8))


def test_solid_after_shaky_is_due_in_7_days(isolated_library):
    write_session(isolated_library, "2026-11-01-1000-a", "2026-11-01", shaky=["faith"])
    write_session(isolated_library, "2026-11-02-1000-b", "2026-11-02", solid=["faith"])
    assert row_for(isolated_library, "faith").next_review == date(2026, 11, 9)


def test_shaky_after_solid_resets_to_next_day(isolated_library):
    write_session(isolated_library, "2026-11-01-1000-a", "2026-11-01", solid=["faith"])
    write_session(isolated_library, "2026-11-08-1000-b", "2026-11-08", solid=["faith"])
    write_session(isolated_library, "2026-12-08-1000-c", "2026-12-08", shaky=["faith"])
    assert row_for(isolated_library, "faith") == ReviewRow("faith", date(2026, 12, 8), "shaky", date(2026, 12, 9))


def test_both_lists_counts_as_shaky(isolated_library):
    write_session(isolated_library, "2026-11-01-1000-a", "2026-11-01", solid=["faith"], shaky=["faith"])
    assert row_for(isolated_library, "faith").result == "shaky"


def test_string_and_date_values_both_parse(isolated_library):
    write_session(isolated_library, "2026-11-01-1000-a", date(2026, 11, 1), solid="faith")
    write_session(isolated_library, "2026-11-01-1100-b", "2026-11-01", shaky=["hope"])
    assert {r.topic: r.last_tested for r in rows(isolated_library)} == \
        {"faith": date(2026, 11, 1), "hope": date(2026, 11, 1)}


def test_same_day_later_file_wins(isolated_library):
    write_session(isolated_library, "2026-11-01-0900-a", "2026-11-01", shaky=["faith"])
    write_session(isolated_library, "2026-11-01-1700-b", "2026-11-01", solid=["faith"])
    assert row_for(isolated_library, "faith").result == "solid"


def test_results_merge_across_videos(isolated_library):
    write_session(isolated_library, "2026-11-01-1000-a", "2026-11-01", solid=["faith"])
    write_session(isolated_library, "2026-11-08-1000-b", "2026-11-08", vid=OTHER, solid=["faith"])
    assert row_for(isolated_library, "faith").next_review == date(2026, 12, 8)


def test_rows_are_sorted_by_next_review_then_topic(isolated_library):
    write_session(isolated_library, "2026-11-01-1000-a", "2026-11-01", solid=["zeal"], shaky=["hope", "faith"])
    assert [r.topic for r in rows(isolated_library)] == ["faith", "hope", "zeal"]


def test_non_test_sessions_and_sessions_without_results_are_ignored(isolated_library):
    write_session(isolated_library, "2026-11-01-1000-a", "2026-11-01", mode="understand", shaky=["faith"])
    write_session(isolated_library, "2026-11-01-1100-b", "2026-11-01")
    assert rows(isolated_library) == ()


def test_warnings_for_unknown_topic_and_bad_date(isolated_library):
    write_session(isolated_library, "2026-11-01-1000-a", "2026-11-01", shaky=["ghost"])
    write_session(isolated_library, "2026-11-01-1100-b", "soon", solid=["faith"])
    warnings = review_warnings(load_library(isolated_library), frozenset({"faith"}))
    assert warnings == (
        f"videos/{VID}/sessions/2026-11-01-1000-a.md: 'ghost' in shaky is not a topic page",
        f"videos/{VID}/sessions/2026-11-01-1100-b.md: test session needs a date (YYYY-MM-DD) to schedule review",
    )
    assert [r.topic for r in rows(isolated_library)] == ["ghost"]


def test_two_solids_close_together_stay_at_7_days(isolated_library):
    write_session(isolated_library, "2026-11-01-1000-a", "2026-11-01", shaky=["faith"])
    write_session(isolated_library, "2026-11-02-1000-b", "2026-11-02", solid=["faith"])
    write_session(isolated_library, "2026-11-02-1100-c", "2026-11-02", solid=["faith"])
    assert row_for(isolated_library, "faith").next_review == date(2026, 11, 9)


def test_solid_run_spanning_7_days_earns_30(isolated_library):
    write_session(isolated_library, "2026-11-01-1000-a", "2026-11-01", solid=["faith"])
    write_session(isolated_library, "2026-11-03-1000-b", "2026-11-03", solid=["faith"])
    write_session(isolated_library, "2026-11-08-1000-c", "2026-11-08", solid=["faith"])
    assert row_for(isolated_library, "faith").next_review == date(2026, 12, 8)


def test_date_with_time_is_read_as_its_day(isolated_library):
    write_session(isolated_library, "2026-11-01-1000-a", datetime(2026, 11, 1, 10, 0), solid=["faith"])
    write_session(isolated_library, "2026-11-02-1000-b", date(2026, 11, 2), shaky=["hope"])
    assert {r.topic: r.last_tested for r in rows(isolated_library)} == \
        {"faith": date(2026, 11, 1), "hope": date(2026, 11, 2)}


def test_due_lines_list_due_topics_shaky_first_with_age():
    table = (ReviewRow("zeal", date(2026, 11, 1), "solid", date(2026, 11, 8)),
             ReviewRow("faith", date(2026, 11, 20), "shaky", date(2026, 11, 21)),
             ReviewRow("hope", date(2026, 11, 29), "shaky", date(2026, 11, 30)),
             ReviewRow("later", date(2026, 11, 29), "solid", date(2026, 12, 6)))
    assert due_lines(table, date(2026, 11, 30)) == (
        "faith (shaky, tested 10 days ago)",
        "hope (shaky, tested 1 day ago)",
        "zeal (solid, tested 29 days ago)",
    )
