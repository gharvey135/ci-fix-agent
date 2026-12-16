from billing.checkout import checkout_total


def test_empty_cart():
    assert checkout_total([]) == 0
