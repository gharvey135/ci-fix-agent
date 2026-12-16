from tax.vat import add_vat


def test_add_vat_fr():
    assert add_vat(10, "FR") == 12.0
