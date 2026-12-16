from accounts.names import same_customer


def test_case_and_whitespace():
    assert same_customer(" Ada ", "ada")


def test_composed_vs_decomposed():
    assert same_customer("Caf\u00e9", "Cafe\u0301")
