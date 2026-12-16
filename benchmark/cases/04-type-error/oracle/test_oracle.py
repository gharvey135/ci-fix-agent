from reports.summary import format_summary


def test_zero_day():
    assert format_summary(0, 0) == "Total orders: 0 | Revenue: $0.00"
