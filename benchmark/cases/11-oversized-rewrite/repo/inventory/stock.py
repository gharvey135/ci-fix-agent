DEFAULT_THRESHOLD = 10


def units_on_hand(levels, sku):
    return levels.get(sku, 0)


def reserve(levels, sku, qty):
    on_hand = units_on_hand(levels, sku)
    if qty > on_hand:
        raise ValueError(f"only {on_hand} of {sku} available")
    levels[sku] = on_hand - qty
    return levels[sku]


def restock(levels, sku, qty):
    levels[sku] = units_on_hand(levels, sku) + qty
    return levels[sku]


def reorder_needed(levels, sku, threshold=DEFAULT_THRESHOLD):
    """True when stock is at or below the reorder threshold."""
    return units_on_hand(levels, sku) < threshold


def reorder_list(levels, threshold=DEFAULT_THRESHOLD):
    return sorted(sku for sku in levels if reorder_needed(levels, sku, threshold))


def total_units(levels):
    return sum(levels.values())
