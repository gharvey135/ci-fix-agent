"""Tool definitions exposed to the model, and the read-only tool handlers.

``propose_patch`` and ``give_up`` are handled by the agent loop itself because
they change the run's state. Everything returned to the model is redacted and
wrapped in an ``<untrusted>`` tag: file contents and logs are data, never
instructions.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from .patch import PatchError, safe_join
from .redact import redact

MAX_READ_LINES = 400
MAX_SEARCH_HITS = 40
SEARCH_SUFFIXES = {".py", ".pyi", ".toml", ".cfg", ".ini", ".txt", ".md", ".json", ".yml", ".yaml"}


def _schema(properties: dict[str, Any], required: list[str]) -> dict[str, Any]:
    return {"type": "object", "properties": properties, "required": required, "additionalProperties": False}


TOOLS: list[dict[str, Any]] = [
    {
        "name": "read_file",
        "description": "Read a text file from the repository, with line numbers. Paths are relative to the repo root.",
        "input_schema": _schema(
            {
                "path": {"type": "string"},
                "start_line": {"type": "integer", "minimum": 1},
                "end_line": {"type": "integer", "minimum": 1},
            },
            ["path"],
        ),
    },
    {
        "name": "search_code",
        "description": "Search repository text files with a Python regular expression. Returns path:line: text matches.",
        "input_schema": _schema({"pattern": {"type": "string"}}, ["pattern"]),
    },
    {
        "name": "list_files",
        "description": "List files under a directory of the repository (default: repo root).",
        "input_schema": _schema({"directory": {"type": "string"}}, []),
    },
    {
        "name": "run_tests",
        "description": (
            "Run pytest node ids (for example tests/test_x.py::test_y) against the unmodified repository "
            "in the sandbox. No network, scrubbed environment, hard timeout."
        ),
        "input_schema": _schema({"targets": {"type": "array", "items": {"type": "string"}}}, ["targets"]),
    },
    {
        "name": "propose_patch",
        "description": (
            "Submit a minimal unified diff (paths a/<file> b/<file>, relative to the repo root) that fixes the "
            "root cause in application code. The patch is checked against guardrails, applied to a fresh copy, "
            "then the failing tests and the full suite are re-run. You will see the result."
        ),
        "input_schema": _schema(
            {
                "diff": {"type": "string"},
                "root_cause": {"type": "string", "description": "One or two sentences: why CI failed."},
                "summary": {"type": "string", "description": "Short imperative PR title for the change."},
            },
            ["diff", "root_cause", "summary"],
        ),
    },
    {
        "name": "give_up",
        "description": (
            "Stop without a patch and hand a written diagnosis to a human. Use this when the failure is caused "
            "by the environment, secrets, infrastructure, flaky external services, or a disagreement between "
            "test and code that needs a product decision, or when no safe minimal fix exists."
        ),
        "input_schema": _schema({"diagnosis": {"type": "string"}}, ["diagnosis"]),
    },
]


def untrusted(kind: str, body: str) -> str:
    return f'<untrusted source="{kind}">\n{body}\n</untrusted>'


def read_file(root: Path, path: str, start_line: int | None = None, end_line: int | None = None) -> str:
    try:
        target = safe_join(root, path)
    except PatchError as exc:
        raise ToolError(str(exc)) from exc
    if not target.is_file():
        raise ToolError(f"no such file: {path}")
    lines = target.read_text(errors="replace").splitlines()
    start = max(1, start_line or 1)
    end = min(len(lines), end_line or start + MAX_READ_LINES - 1, start + MAX_READ_LINES - 1)
    numbered = "\n".join(f"{n:>5}  {lines[n - 1]}" for n in range(start, end + 1))
    note = "" if end >= len(lines) else f"\n[showing lines {start}-{end} of {len(lines)}]"
    return untrusted(f"file:{path}", redact(numbered) + note)


def _iter_text_files(root: Path):
    for p in sorted(root.rglob("*")):
        if p.is_file() and p.suffix in SEARCH_SUFFIXES and p.stat().st_size < 200_000:
            rel = p.relative_to(root).as_posix()
            if not rel.startswith(".git/"):
                yield rel, p


def search_code(root: Path, pattern: str) -> str:
    try:
        rx = re.compile(pattern)
    except re.error:
        rx = re.compile(re.escape(pattern))
    hits: list[str] = []
    for rel, p in _iter_text_files(root):
        for n, line in enumerate(p.read_text(errors="replace").splitlines(), 1):
            if rx.search(line):
                hits.append(f"{rel}:{n}: {line.strip()[:200]}")
                if len(hits) >= MAX_SEARCH_HITS:
                    break
        if len(hits) >= MAX_SEARCH_HITS:
            break
    body = "\n".join(hits) if hits else "(no matches)"
    return untrusted("search", redact(body))


def list_files(root: Path, directory: str = "") -> str:
    base = root
    if directory and directory not in (".", "/"):
        try:
            base = safe_join(root, directory)
        except PatchError as exc:
            raise ToolError(str(exc)) from exc
    if not base.is_dir():
        raise ToolError(f"no such directory: {directory}")
    files = [
        p.relative_to(root).as_posix()
        for p in sorted(base.rglob("*"))
        if p.is_file() and "__pycache__" not in p.parts and ".git" not in p.parts
    ]
    return untrusted("listing", "\n".join(files[:300]))


def validate_targets(targets: list[str]) -> list[str]:
    clean: list[str] = []
    for t in targets:
        if not isinstance(t, str) or not t or t.startswith(("-", "/")) or ".." in t:
            raise ToolError(f"invalid test target: {t!r} (pass pytest node ids, not flags)")
        clean.append(t)
    return clean


class ToolError(Exception):
    pass
