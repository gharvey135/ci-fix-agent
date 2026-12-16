from stats.metrics import average


def test_negative_values():
    assert average([-1, -2]) == -1.5
