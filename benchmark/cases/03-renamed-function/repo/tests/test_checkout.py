from billing.checkout import checkout_total


def test_cart_total_includes_shipping():
    cart = [{"unit_cents": 500, "qty": 2}, {"unit_cents": 250, "qty": 1}]
    assert checkout_total(cart, shipping_cents=399) == 1649
