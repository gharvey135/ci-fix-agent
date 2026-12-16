import time


def wait_until_ready(check, timeout=0.5, interval=0.01):
    """Poll check() until it returns True or the timeout expires."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if not check():
            return True
        time.sleep(interval)
    raise TimeoutError(f"service not ready after {timeout}s")
