from inventory.stock import reorder_needed


def test_custom_threshold_boundary():
    assert reorder_needed({"x": 3}, "x", threshold=3)
    assert not reorder_needed({"x": 4}, "x", threshold=3)
