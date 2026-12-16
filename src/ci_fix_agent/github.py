"""Turn a verified result into a branch and, behind an explicit flag, a PR.

Commands go through an injectable ``run`` function so this module can be
tested without git or gh doing anything.
"""

from __future__ import annotations

import subprocess
import tempfile
from collections.abc import Callable, Sequence
from pathlib import Path

Runner = Callable[[Sequence[str], Path], str]


def _default_run(cmd: Sequence[str], cwd: Path) -> str:
    return subprocess.run(list(cmd), cwd=cwd, check=True, capture_output=True, text=True).stdout


def branch_name(run_id: str | None, summary: str) -> str:
    slug = "".join(c if c.isalnum() else "-" for c in summary.lower()).strip("-")
    slug = "-".join(filter(None, slug.split("-")))[:40] or "fix"
    return f"ci-fix/{run_id}-{slug}" if run_id else f"ci-fix/{slug}"


def create_branch(repo: Path, diff: str, branch: str, message: str, run: Runner = _default_run) -> list[list[str]]:
    """Create ``branch`` from HEAD, apply ``diff`` with git, commit. Returns the commands run."""
    with tempfile.NamedTemporaryFile("w", suffix=".diff", delete=False) as fh:
        fh.write(diff)
        diff_path = fh.name
    cmds = [
        ["git", "checkout", "-b", branch],
        ["git", "apply", "--index", diff_path],
        ["git", "commit", "-m", message],
    ]
    for cmd in cmds:
        run(cmd, repo)
    Path(diff_path).unlink(missing_ok=True)
    return cmds


def open_pull_request(
    repo: Path, branch: str, title: str, body: str, base: str = "main", draft: bool = True, run: Runner = _default_run
) -> list[list[str]]:
    """Push and open a PR with ``gh``. Draft by default: a person promotes it."""
    with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False) as fh:
        fh.write(body)
        body_path = fh.name
    pr = ["gh", "pr", "create", "--base", base, "--head", branch, "--title", title, "--body-file", body_path]
    if draft:
        pr.append("--draft")
    cmds = [["git", "push", "-u", "origin", branch], pr]
    for cmd in cmds:
        run(cmd, repo)
    Path(body_path).unlink(missing_ok=True)
    return cmds
