from stats.metrics import average


def test_average_basic():
    assert average([1, 2, 3]) == 2


def test_average_fraction():
    assert average([1, 2]) == 1.5


def test_average_empty():
    assert average([]) is None
