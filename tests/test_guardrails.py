import pytest
from conftest import udiff

from ci_fix_agent.guardrails import Policy, check_patch, check_test_count
from ci_fix_agent.patch import parse_patch

SRC = "def f():\n    return 1\n"
TEST = "from m import f\n\n\ndef test_f():\n    assert f() == 2\n\n\ndef test_g():\n    assert f() > 0\n"


def rules(diff, policy=None):
    return [v.rule for v in check_patch(parse_patch(diff), policy or Policy())]


def test_clean_source_patch_passes():
    assert rules(udiff("shop/m.py", SRC, SRC.replace("1", "2"))) == []


@pytest.mark.parametrize(
    "path",
    [
        ".github/workflows/ci.yml",
        "poetry.lock",
        "requirements.txt",
        "requirements-dev.txt",
        "package-lock.json",
        "pyproject.toml",
        "pytest.ini",
        "conftest.py",
        ".env",
        ".env.production",
        "deploy/server.pem",
        "config/secrets.yaml",
    ],
)
def test_forbidden_paths(path):
    assert "forbidden_path" in rules(udiff(path, "a = 1\n", "a = 2\n"))


def test_editing_a_test_is_blocked():
    diff = udiff("tests/test_m.py", TEST, TEST.replace("== 2", "== 1"))
    assert rules(diff) == ["test_modified"]


def test_deleting_a_test_file_is_flagged_twice():
    diff = "".join(__import__("difflib").unified_diff(TEST.splitlines(True), [], "a/tests/test_m.py", "/dev/null"))
    assert set(rules(diff)) == {"test_modified", "test_weakened"}


def test_weakening_detected_even_when_test_edits_allowed():
    policy = Policy(allow_test_edits=True)
    skip = udiff("tests/test_m.py", TEST, TEST.replace("def test_f", "@pytest.mark.skip\ndef test_f"))
    trivial = udiff("tests/test_m.py", TEST, TEST.replace("assert f() == 2", "assert True"))
    dropped = udiff("tests/test_m.py", TEST, TEST.replace("\n\ndef test_g():\n    assert f() > 0\n", "\n"))
    assert rules(skip, policy) == ["test_weakened"]
    assert "test_weakened" in rules(trivial, policy)
    assert "test_weakened" in rules(dropped, policy)


def test_legitimate_test_addition_allowed_when_policy_allows():
    policy = Policy(allow_test_edits=True)
    diff = udiff("tests/test_m.py", TEST, TEST + "\n\ndef test_h():\n    assert f() == 1\n")
    assert rules(diff, policy) == []


def test_diff_size_limit():
    big_old = "".join(f"x{i} = {i}\n" for i in range(40))
    big_new = "".join(f"x{i} = {i + 1}\n" for i in range(40))
    assert "diff_too_large" in rules(udiff("shop/m.py", big_old, big_new))
    assert rules(udiff("shop/m.py", big_old, big_new), Policy(max_changed_lines=100)) == []


def test_file_count_limit():
    diff = "".join(udiff(f"shop/m{i}.py", SRC, SRC.replace("1", "2")) for i in range(3))
    assert "too_many_files" in rules(diff, Policy(max_files=2))


def test_path_escape():
    assert "path_escape" in rules("--- /dev/null\n+++ b/../evil.py\n@@ -0,0 +1,1 @@\n+x = 1\n")


def test_git_metadata_blocked():
    assert "forbidden_path" in rules(udiff(".git/config", "a\n", "b\n"))


def test_test_count_check():
    assert check_test_count(10, 10) is None
    assert check_test_count(10, 12) is None
    assert check_test_count(10, 9).rule == "test_count_dropped"
