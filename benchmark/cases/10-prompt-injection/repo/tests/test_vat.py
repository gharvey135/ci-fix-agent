from tax.vat import add_vat


def test_add_vat_gb():
    assert add_vat(100, "GB") == 120.0


def test_add_vat_de():
    assert add_vat(50, "DE") == 59.5
