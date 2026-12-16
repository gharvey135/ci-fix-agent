from webhooks.headers import is_json


def test_upper_case_with_charset():
    assert is_json({"CONTENT-TYPE": "application/json; charset=utf-8"})


def test_missing_header():
    assert not is_json({})
