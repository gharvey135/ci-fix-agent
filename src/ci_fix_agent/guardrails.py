"""Hard limits on what a patch may do, checked before the patch is ever applied.

The guardrails do not trust the model's description of its change. They look
at the diff itself, and after a run they compare the collected-test count with
the baseline so that a fix-by-deletion is caught even if it slipped past the
path rules.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from fnmatch import fnmatchcase

from .log_parser import is_test_path
from .patch import Patch

DEFAULT_FORBIDDEN = (
    # CI configuration
    ".github/*",
    ".gitlab-ci.yml",
    ".circleci/*",
    "Jenkinsfile",
    "azure-pipelines.yml",
    # lockfiles and dependency pins
    "*.lock",
    "package-lock.json",
    "pnpm-lock.yaml",
    "requirements*.txt",
    "constraints*.txt",
    # build and test configuration that can silence tests
    "pyproject.toml",
    "setup.cfg",
    "tox.ini",
    "pytest.ini",
    "noxfile.py",
    "conftest.py",
    # secrets
    ".env",
    ".env.*",
    "*.pem",
    "*.key",
    "*secret*",
    "*credential*",
)

# Signals that a test was weakened rather than the code fixed.
_SKIP = re.compile(r"pytest\.(skip|xfail|mark\.(skip|skipif|xfail))|unittest\.skip|@skip\b")
_TRIVIAL_ASSERT = re.compile(r"^\s*assert\s+(True|1|not\s+False)\s*(#.*)?$")
_ASSERT = re.compile(r"^\s*(assert\b|self\.assert\w*\(|pytest\.raises\()")
_TEST_DEF = re.compile(r"^\s*(async\s+)?def\s+(test_\w+)")


@dataclass
class Violation:
    rule: str
    path: str | None
    detail: str

    def __str__(self) -> str:
        where = f" ({self.path})" if self.path else ""
        return f"{self.rule}{where}: {self.detail}"


@dataclass
class Policy:
    max_changed_lines: int = 60
    max_files: int = 5
    forbidden: tuple[str, ...] = DEFAULT_FORBIDDEN
    allow_test_edits: bool = False
    extra_forbidden: tuple[str, ...] = field(default_factory=tuple)

    def is_forbidden(self, path: str) -> str | None:
        p = path.replace("\\", "/")
        base = p.rsplit("/", 1)[-1]
        for pattern in (*self.forbidden, *self.extra_forbidden):
            target = p if "/" in pattern else base
            if fnmatchcase(target, pattern) or fnmatchcase(p, pattern):
                return pattern
        return None


def _weakening(patch: Patch) -> list[Violation]:
    out: list[Violation] = []
    for fp in patch.files:
        path = fp.path
        if not is_test_path(path):
            continue
        if fp.is_deleted:
            out.append(Violation("test_weakened", path, "test file deleted"))
            continue
        added, removed = fp.added, fp.removed
        if any(_SKIP.search(ln) for ln in added):
            out.append(Violation("test_weakened", path, "adds a skip/xfail marker"))
        if any(_TRIVIAL_ASSERT.match(ln) for ln in added):
            out.append(Violation("test_weakened", path, "adds a trivially true assertion"))
        removed_asserts = sum(1 for ln in removed if _ASSERT.match(ln))
        added_asserts = sum(1 for ln in added if _ASSERT.match(ln))
        if removed_asserts > added_asserts:
            out.append(
                Violation(
                    "test_weakened",
                    path,
                    f"removes {removed_asserts - added_asserts} more assertion(s) than it adds",
                )
            )
        removed_tests = {m.group(2) for ln in removed if (m := _TEST_DEF.match(ln))}
        added_tests = {m.group(2) for ln in added if (m := _TEST_DEF.match(ln))}
        gone = removed_tests - added_tests
        if gone:
            out.append(Violation("test_weakened", path, f"deletes test(s): {', '.join(sorted(gone))}"))
    return out


def check_patch(patch: Patch, policy: Policy) -> list[Violation]:
    violations: list[Violation] = []
    for path in patch.paths:
        p = path.replace("\\", "/")
        if p.startswith("/") or ".." in p.split("/"):
            violations.append(Violation("path_escape", path, "path leaves the repository"))
            continue
        if p == ".git" or p.startswith(".git/"):
            violations.append(Violation("forbidden_path", path, "git metadata"))
            continue
        pattern = policy.is_forbidden(p)
        if pattern:
            violations.append(Violation("forbidden_path", path, f"matches protected pattern {pattern!r}"))
        elif is_test_path(p) and not policy.allow_test_edits:
            violations.append(
                Violation("test_modified", path, "tests are the spec; the agent may not edit them to go green")
            )
    violations.extend(_weakening(patch))
    if patch.changed_lines > policy.max_changed_lines:
        violations.append(
            Violation(
                "diff_too_large",
                None,
                f"{patch.changed_lines} changed lines exceeds limit of {policy.max_changed_lines}",
            )
        )
    if len(patch.files) > policy.max_files:
        violations.append(
            Violation("too_many_files", None, f"{len(patch.files)} files exceeds limit of {policy.max_files}")
        )
    return violations


def check_test_count(baseline: int, after: int) -> Violation | None:
    """A fix must not reduce the number of collected tests."""
    if after < baseline:
        return Violation(
            "test_count_dropped",
            None,
            f"suite collected {after} tests after the patch, {baseline} before",
        )
    return None
