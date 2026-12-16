from ci_fix_agent.redact import REDACTED, redact


def test_known_token_shapes():
    text = (
        "token ghp_aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa\n"
        "key sk-ant-api03-abcdefghijklmnop\n"
        "aws AKIAIOSFODNN7EXAMPLE\n"
        "slack xoxb-1234567890-abcdef\n"
    )
    out = redact(text, env={})
    assert "ghp_" not in out
    assert "sk-ant-" not in out
    assert "AKIA" not in out
    assert "xoxb-" not in out
    assert out.count(REDACTED) == 4


def test_authorization_header_keeps_scheme():
    out = redact("Authorization: Bearer abc.def.ghi", env={})
    assert out == f"Authorization: Bearer {REDACTED}"


def test_secret_looking_assignments():
    out = redact("DB_PASSWORD=hunter2hunter2\nexport STRIPE_API_KEY='abcd1234'\nDEBUG=true", env={})
    assert "hunter2" not in out
    assert "abcd1234" not in out
    assert "DEBUG=true" in out


def test_env_values_redacted_even_without_known_shape():
    env = {"INTERNAL_SIGNING_SECRET": "q7Vt2Lr9Pz4Kw8Nc", "HOME": "/home/ci"}
    out = redact("signing with q7Vt2Lr9Pz4Kw8Nc in /home/ci", env=env)
    assert "q7Vt2Lr9Pz4Kw8Nc" not in out
    assert "/home/ci" in out  # non-secret env values are left alone


def test_private_key_block():
    pem = "-----BEGIN RSA PRIVATE KEY-----\nMIIEow\nabc\n-----END RSA PRIVATE KEY-----"
    assert redact(f"key:\n{pem}\nend", env={}) == f"key:\n{REDACTED}\nend"


def test_ordinary_text_untouched():
    text = "FAILED tests/test_x.py::test_tokenize - assert 'a' == 'b'"
    assert redact(text, env={}) == text
