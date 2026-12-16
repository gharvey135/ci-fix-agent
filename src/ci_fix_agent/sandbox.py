"""Isolated working copies and test runs.

Every patch attempt gets a fresh copy of the repository in a temp directory,
so a rejected patch never has to be reverted and the caller's checkout is never
touched. Test runs use a scrubbed environment (no inherited secrets), a hard
timeout, and an in-process socket guard that refuses non-loopback connections.

The socket guard is a seatbelt, not a jail. In CI, run the agent inside a
container with ``--network none`` for real isolation (see the Dockerfile).
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

IGNORE = shutil.ignore_patterns(
    ".git", ".venv", "venv", "node_modules", "__pycache__", ".pytest_cache", "*.pyc", ".mypy_cache"
)

_NETWORK_GUARD = """\
import socket as _socket

_ALLOWED = {"127.0.0.1", "::1", "localhost"}
_orig_connect = _socket.socket.connect
_orig_getaddrinfo = _socket.getaddrinfo


def _host(address):
    if isinstance(address, tuple) and address:
        return str(address[0])
    return None


def _guarded_connect(self, address):
    host = _host(address)
    if host is not None and host not in _ALLOWED:
        raise ConnectionRefusedError(f"ci-fix-agent sandbox: network access to {host} is blocked")
    return _orig_connect(self, address)


def _guarded_getaddrinfo(host, *args, **kwargs):
    if host not in _ALLOWED and host is not None:
        raise OSError(f"ci-fix-agent sandbox: DNS lookup for {host} is blocked")
    return _orig_getaddrinfo(host, *args, **kwargs)


_socket.socket.connect = _guarded_connect
_socket.getaddrinfo = _guarded_getaddrinfo
"""

_COUNTS = re.compile(r"(\d+) (passed|failed|errors?|skipped|xfailed|xpassed|deselected)")

PASS_THROUGH_ENV = ("PATH", "LANG", "LC_ALL", "SYSTEMROOT", "TMPDIR")


@dataclass
class TestRun:
    __test__ = False  # not a pytest test class

    command: list[str]
    exit_code: int | None
    output: str
    timed_out: bool
    counts: dict[str, int]

    @property
    def passed(self) -> bool:
        return self.exit_code == 0 and not self.timed_out

    @property
    def collected(self) -> int:
        """Tests that ran. Collection errors are not tests, so they are excluded."""
        return sum(v for k, v in self.counts.items() if k not in ("deselected", "errors"))


def parse_counts(output: str) -> dict[str, int]:
    """Counts from pytest's final summary line, e.g. ``2 failed, 5 passed in 0.12s``."""
    counts: dict[str, int] = {}
    summary = ""
    for line in reversed(output.strip().splitlines()):
        if re.search(r"\bin [\d.]+s\b", line) and _COUNTS.search(line):
            summary = line
            break
    for n, label in _COUNTS.findall(summary):
        key = "errors" if label.startswith("error") else label
        counts[key] = counts.get(key, 0) + int(n)
    return counts


class Workspace:
    """A disposable copy of a repository."""

    def __init__(self, root: Path, owner: tempfile.TemporaryDirectory[str] | None = None):
        self.root = root
        self._owner = owner

    @classmethod
    def copy_of(cls, source: Path) -> Workspace:
        tmp = tempfile.TemporaryDirectory(prefix="ci-fix-")
        dest = Path(tmp.name) / "repo"
        shutil.copytree(source, dest, ignore=IGNORE, symlinks=False)
        return cls(dest, tmp)

    def fork(self) -> Workspace:
        return Workspace.copy_of(self.root)

    def cleanup(self) -> None:
        if self._owner is not None:
            self._owner.cleanup()
            self._owner = None

    def __enter__(self) -> Workspace:
        return self

    def __exit__(self, *exc: object) -> None:
        self.cleanup()


@dataclass
class TestRunner:
    """Runs pytest inside a workspace with a scrubbed env and a timeout."""

    __test__ = False

    timeout_s: float = 120.0
    allow_env: Sequence[str] = ()
    block_network: bool = True
    python: str = sys.executable
    extra_args: Sequence[str] = ("-q", "-p", "no:cacheprovider", "-o", "addopts=")

    def _env(self, root: Path, guard_dir: Path | None) -> dict[str, str]:
        env = {k: os.environ[k] for k in PASS_THROUGH_ENV if k in os.environ}
        for k in self.allow_env:
            if k in os.environ:
                env[k] = os.environ[k]
        env["HOME"] = str(root.parent)
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        env["NO_PROXY"] = "*"
        paths = [str(root)]
        if guard_dir is not None:
            paths.insert(0, str(guard_dir))
        env["PYTHONPATH"] = os.pathsep.join(paths)
        return env

    def run(self, workspace: Workspace, targets: Sequence[str] = ()) -> TestRun:
        root = workspace.root
        cmd = [self.python, "-m", "pytest", *self.extra_args, *targets]
        with tempfile.TemporaryDirectory(prefix="ci-fix-guard-") as guard:
            guard_dir = None
            if self.block_network:
                guard_dir = Path(guard)
                (guard_dir / "sitecustomize.py").write_text(_NETWORK_GUARD)
            try:
                proc = subprocess.run(
                    cmd,
                    check=False,
                    cwd=root,
                    env=self._env(root, guard_dir),
                    capture_output=True,
                    text=True,
                    timeout=self.timeout_s,
                )
            except subprocess.TimeoutExpired as exc:
                out = exc.stdout if isinstance(exc.stdout, str) else (exc.stdout or b"").decode(errors="replace")
                return TestRun(
                    cmd,
                    None,
                    out + f"\n[ci-fix-agent] test run killed after {self.timeout_s:.0f}s timeout\n",
                    True,
                    {},
                )
        output = proc.stdout + (("\n" + proc.stderr) if proc.stderr.strip() else "")
        return TestRun(cmd, proc.returncode, output, False, parse_counts(proc.stdout))


def truncate(text: str, limit: int = 6000) -> str:
    """Keep the head and the tail of long output; the tail has the summary."""
    if len(text) <= limit:
        return text
    head = limit // 3
    tail = limit - head
    return text[:head] + f"\n... [{len(text) - limit} characters truncated] ...\n" + text[-tail:]
