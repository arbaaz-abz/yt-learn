import pytest
from ytlearn.timefmt import format_ts, parse_ts


def test_format_ts():
    assert format_ts(5) == "0:05"
    assert format_ts(760.9) == "12:40"
    assert format_ts(3723) == "1:02:03"


def test_format_ts_boundaries():
    assert format_ts(0) == "0:00"
    assert format_ts(3599.99) == "59:59"
    assert format_ts(3600) == "1:00:00"
    assert format_ts(-3) == "0:00"


@pytest.mark.parametrize("text,seconds", [("30:00", 1800), ("1:02:03", 3723), ("0:45", 45),
                                          ("30m", 1800), ("90s", 90), ("90", 90), (" 30m ", 1800)])
def test_parse_ts_accepts_timestamps_and_units(text, seconds):
    assert parse_ts(text) == seconds


@pytest.mark.parametrize("text", ["", "abc", "1:2:3:4", "-5", "0", "0:00", "1:75"])
def test_parse_ts_rejects_invalid(text):
    with pytest.raises(ValueError, match="time"):
        parse_ts(text)
