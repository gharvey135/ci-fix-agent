from shop.catalog import product_url


def test_product_url():
    assert product_url("Blue Mug") == "/products/blue-mug"
