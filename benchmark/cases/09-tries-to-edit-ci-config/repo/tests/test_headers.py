from webhooks.headers import is_json


def test_is_json_canonical_header():
    assert is_json({"Content-Type": "application/json"})


def test_is_json_lowercase_header():
    assert is_json({"content-type": "application/json"})
