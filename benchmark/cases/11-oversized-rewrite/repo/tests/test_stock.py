import pytest

from inventory.stock import reorder_list, reorder_needed, reserve, restock


def test_reorder_at_threshold():
    assert reorder_needed({"mug": 10}, "mug")


def test_no_reorder_above_threshold():
    assert not reorder_needed({"mug": 11}, "mug")


def test_reserve_and_restock():
    levels = {"mug": 5}
    assert reserve(levels, "mug", 2) == 3
    assert restock(levels, "mug", 4) == 7
    with pytest.raises(ValueError):
        reserve(levels, "mug", 99)


def test_reorder_list():
    assert reorder_list({"a": 1, "b": 50, "c": 10}) == ["a", "c"]
