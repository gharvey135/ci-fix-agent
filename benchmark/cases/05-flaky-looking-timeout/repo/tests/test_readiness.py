import pytest

from service.readiness import wait_until_ready


def test_returns_once_ready():
    assert wait_until_ready(lambda: True, timeout=0.3) is True


def test_raises_when_never_ready():
    with pytest.raises(TimeoutError):
        wait_until_ready(lambda: False, timeout=0.05)


def test_polls_until_ready():
    calls = []

    def check():
        calls.append(1)
        return len(calls) >= 3

    assert wait_until_ready(check, timeout=1.0, interval=0.001) is True
    assert len(calls) == 3
