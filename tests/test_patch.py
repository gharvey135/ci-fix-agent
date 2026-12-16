import pytest
from conftest import udiff

from ci_fix_agent.patch import PatchError, apply_patch, parse_patch

OLD = "a = 1\nb = 2\nc = 3\nd = 4\ne = 5\n"


def test_parse_and_apply(tmp_path):
    (tmp_path / "m.py").write_text(OLD)
    patch = parse_patch(udiff("m.py", OLD, OLD.replace("c = 3", "c = 30")))
    assert patch.paths == ["m.py"]
    assert patch.changed_lines == 2
    apply_patch(tmp_path, patch)
    assert (tmp_path / "m.py").read_text() == OLD.replace("c = 3", "c = 30")


def test_wrong_line_numbers_still_apply(tmp_path):
    (tmp_path / "m.py").write_text("x = 0\n" * 20 + OLD)
    diff = "--- a/m.py\n+++ b/m.py\n@@ -2,3 +2,3 @@\n b = 2\n-c = 3\n+c = 30\n d = 4\n"
    apply_patch(tmp_path, parse_patch(diff))
    assert "c = 30" in (tmp_path / "m.py").read_text()


def test_new_and_deleted_files(tmp_path):
    (tmp_path / "old.py").write_text("gone = True\n")
    diff = (
        "--- /dev/null\n+++ b/pkg/new.py\n@@ -0,0 +1,1 @@\n+new = True\n"
        "--- a/old.py\n+++ /dev/null\n@@ -1,1 +0,0 @@\n-gone = True\n"
    )
    patch = parse_patch(diff)
    assert patch.files[0].is_new and patch.files[1].is_deleted
    apply_patch(tmp_path, patch)
    assert (tmp_path / "pkg/new.py").read_text() == "new = True\n"
    assert not (tmp_path / "old.py").exists()


def test_context_mismatch_raises(tmp_path):
    (tmp_path / "m.py").write_text("totally different\n")
    with pytest.raises(PatchError, match="does not match"):
        apply_patch(tmp_path, parse_patch(udiff("m.py", OLD, OLD.replace("c = 3", "c = 30"))))


def test_all_or_nothing(tmp_path):
    (tmp_path / "a.py").write_text(OLD)
    (tmp_path / "b.py").write_text("unrelated\n")
    diff = udiff("a.py", OLD, OLD.replace("a = 1", "a = 9")) + udiff("b.py", OLD, OLD.replace("b = 2", "b = 9"))
    with pytest.raises(PatchError):
        apply_patch(tmp_path, parse_patch(diff))
    assert (tmp_path / "a.py").read_text() == OLD


def test_bad_hunk_counts():
    with pytest.raises(PatchError, match="declares"):
        parse_patch("--- a/m.py\n+++ b/m.py\n@@ -1,3 +1,3 @@\n-a = 1\n+a = 2\n")


def test_not_a_diff():
    with pytest.raises(PatchError, match="no file headers"):
        parse_patch("please just fix it")


@pytest.mark.parametrize("path", ["../outside.py", "/etc/passwd"])
def test_paths_outside_workspace_refused(tmp_path, path):
    diff = f"--- /dev/null\n+++ {path}\n@@ -0,0 +1,1 @@\n+x = 1\n"
    with pytest.raises(PatchError):
        apply_patch(tmp_path, parse_patch(diff))
