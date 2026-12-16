from shop.catalog import product_url


def test_punctuation_collapses():
    assert product_url("  Tea & Coffee!! ") == "/products/tea-coffee"
