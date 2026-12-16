from billing import invoice


def checkout_total(cart, shipping_cents=0):
    return invoice.compute_total(cart) + shipping_cents
