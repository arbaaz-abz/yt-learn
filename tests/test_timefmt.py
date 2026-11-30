from ytlearn.timefmt import format_ts


def test_format_ts():
    assert format_ts(5) == "0:05"
    assert format_ts(760.9) == "12:40"
    assert format_ts(3723) == "1:02:03"


def test_format_ts_boundaries():
    assert format_ts(0) == "0:00"
    assert format_ts(3599.99) == "59:59"
    assert format_ts(3600) == "1:00:00"
    assert format_ts(-3) == "0:00"
