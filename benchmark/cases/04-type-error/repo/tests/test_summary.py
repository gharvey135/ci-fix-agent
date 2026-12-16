from reports.summary import format_summary


def test_summary_line():
    assert format_summary(3, 129.5) == "Total orders: 3 | Revenue: $129.50"
