from accounts.names import same_customer


def test_different_names():
    assert not same_customer("Cafe", "Caff")
