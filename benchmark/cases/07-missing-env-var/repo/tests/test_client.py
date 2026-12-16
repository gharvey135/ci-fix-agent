from payments.client import charge_url


def test_charge_url():
    assert charge_url("ord_1").endswith("/v1/charges/ord_1")
