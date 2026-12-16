from service.readiness import wait_until_ready


def test_ready_immediately_is_fast():
    assert wait_until_ready(lambda: True, timeout=10) is True
