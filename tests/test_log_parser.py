from ci_fix_agent import log_parser as lp

PYTEST_LOG = """\
============================= test session starts ==============================
collected 3 items

tests/test_orders.py F..                                                 [100%]

=================================== FAILURES ===================================
_________________________________ test_total __________________________________

    def test_total():
>       assert order_total([1, 2]) == 3
E       assert 4 == 3

tests/test_orders.py:5: AssertionError
    def order_total(items):
>       return sum(items) + 1
shop/orders.py:2: in order_total
=========================== short test summary info ============================
FAILED tests/test_orders.py::test_total - assert 4 == 3
========================= 1 failed, 2 passed in 0.05s ==========================
"""


def test_parses_failed_summary_line():
    parsed = lp.parse_log(PYTEST_LOG)
    assert parsed.failing_tests == ["tests/test_orders.py::test_total"]
    f = parsed.failures[0]
    assert f.kind == lp.ASSERTION
    assert f.path == "tests/test_orders.py"
    assert parsed.summary == "1 failed, 2 passed"


def test_extracts_traceback_frames():
    parsed = lp.parse_log(PYTEST_LOG)
    paths = [fr.path for fr in parsed.frames]
    assert "shop/orders.py" in paths
    assert "tests/test_orders.py" in paths


def test_python_style_frames():
    parsed = lp.parse_log('  File "app/core.py", line 12, in run\n')
    assert parsed.frames[0].path == "app/core.py"
    assert parsed.frames[0].line == 12


COLLECTION_LOG = """\
==================================== ERRORS ====================================
____________________ ERROR collecting tests/test_catalog.py ____________________
tests/test_catalog.py:1: in <module>
    from shop.catalog import product_url
E   ImportError: cannot import name 'slugfy' from 'shop.text'
=========================== short test summary info ============================
ERROR tests/test_catalog.py
1 error in 0.03s
"""


def test_collection_error_takes_message_from_section():
    parsed = lp.parse_log(COLLECTION_LOG, local_modules={"shop"})
    f = parsed.failures[0]
    assert f.test_id == "tests/test_catalog.py"
    assert f.kind == lp.IMPORT
    assert "slugfy" in f.message
    assert not parsed.is_environment_only


def test_missing_third_party_module_is_environmental():
    log = "FAILED tests/test_api.py::test_get - ModuleNotFoundError: No module named 'requests'\n"
    parsed = lp.parse_log(log, local_modules={"shop"})
    assert parsed.failures[0].kind == lp.MISSING_DEPENDENCY
    assert parsed.failures[0].detail == "requests"
    assert parsed.is_environment_only


def test_missing_local_module_is_a_code_bug():
    log = "FAILED tests/test_api.py::test_get - ModuleNotFoundError: No module named 'shop.utilz'\n"
    parsed = lp.parse_log(log, local_modules={"shop"})
    assert parsed.failures[0].kind == lp.IMPORT


def test_keyerror_on_environ_is_missing_env():
    log = (
        '>       return os.environ["PAYMENTS_API_URL"]\n'
        "E       KeyError: 'PAYMENTS_API_URL'\n"
        "FAILED tests/test_client.py::test_charge - KeyError: 'PAYMENTS_API_URL'\n"
    )
    parsed = lp.parse_log(log)
    assert parsed.failures[0].kind == lp.MISSING_ENV
    assert parsed.failures[0].detail == "PAYMENTS_API_URL"
    assert parsed.is_environment_only


def test_plain_keyerror_is_not_env():
    log = "FAILED tests/test_map.py::test_lookup - KeyError: 'SKU_123'\n"
    assert lp.parse_log(log).failures[0].kind != lp.MISSING_ENV


def test_env_phrase_detected():
    log = "FAILED tests/test_s3.py::test_upload - RuntimeError: environment variable AWS_REGION is not set\n"
    assert lp.parse_log(log).failures[0].kind == lp.MISSING_ENV


def test_network_failure_detected():
    log = "FAILED tests/test_http.py::test_fetch - ConnectionRefusedError: [Errno 111] Connection refused\n"
    parsed = lp.parse_log(log)
    assert parsed.failures[0].kind == lp.NETWORK


def test_type_attribute_timeout_kinds():
    log = (
        'FAILED t/test_a.py::test_1 - TypeError: can only concatenate str (not "int") to str\n'
        "FAILED t/test_a.py::test_2 - AttributeError: module 'x' has no attribute 'y'\n"
        "FAILED t/test_a.py::test_3 - TimeoutError: service not ready after 0.5s\n"
    )
    kinds = [f.kind for f in lp.parse_log(log).failures]
    assert kinds == [lp.TYPE, lp.ATTRIBUTE, lp.TIMEOUT]


def test_mypy_and_ruff_lines():
    log = (
        'app/core.py:10: error: Incompatible return value type (got "int", expected "str")  [return-value]\n'
        "app/util.py:3:1: F401 'os' imported but unused\n"
    )
    parsed = lp.parse_log(log)
    assert [f.kind for f in parsed.failures] == [lp.TYPECHECK, lp.LINT]
    assert parsed.failures[0].line == 10
    assert parsed.failures[1].message.startswith("F401")
    assert parsed.failing_tests == []


def test_is_test_path():
    assert lp.is_test_path("tests/test_x.py")
    assert lp.is_test_path("pkg/tests/helpers.py")
    assert lp.is_test_path("pkg/thing_test.py")
    assert lp.is_test_path("conftest.py")
    assert not lp.is_test_path("shop/testing_utils.py")
    assert not lp.is_test_path("shop/pricing.py")


def test_github_actions_log_prefixes_and_ansi_are_stripped():
    log = (
        "test\tRun tests\t2026-12-16T10:00:01.1234567Z \x1b[31mFAILED\x1b[0m tests/test_a.py::test_x - assert 1 == 2\n"
        "test\tRun tests\t2026-12-16T10:00:01.2234567Z ========= 1 failed in 0.10s =========\n"
    )
    parsed = lp.parse_log(log)
    assert parsed.failing_tests == ["tests/test_a.py::test_x"]
    assert parsed.summary == "1 failed"
