"""Unified-diff parsing and application, with no dependency on ``patch`` or ``git``.

Hunks are located by their context, not trusted line numbers: model-written
diffs often have slightly wrong ``@@`` headers. The header line number is used
only as the starting point of the search.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

_HUNK = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")


class PatchError(ValueError):
    """The diff is malformed or does not apply."""


@dataclass
class Hunk:
    old_start: int
    lines: list[str] = field(default_factory=list)  # each starts with ' ', '+', '-'

    @property
    def old_lines(self) -> list[str]:
        return [ln[1:] for ln in self.lines if ln[:1] in (" ", "-")]

    @property
    def new_lines(self) -> list[str]:
        return [ln[1:] for ln in self.lines if ln[:1] in (" ", "+")]


@dataclass
class FilePatch:
    old_path: str | None  # None for new files
    new_path: str | None  # None for deleted files
    hunks: list[Hunk] = field(default_factory=list)

    @property
    def path(self) -> str:
        return self.new_path or self.old_path or ""

    @property
    def is_new(self) -> bool:
        return self.old_path is None

    @property
    def is_deleted(self) -> bool:
        return self.new_path is None

    @property
    def added(self) -> list[str]:
        return [ln[1:] for h in self.hunks for ln in h.lines if ln.startswith("+")]

    @property
    def removed(self) -> list[str]:
        return [ln[1:] for h in self.hunks for ln in h.lines if ln.startswith("-")]


@dataclass
class Patch:
    files: list[FilePatch]
    text: str

    @property
    def paths(self) -> list[str]:
        out: list[str] = []
        for f in self.files:
            for p in (f.old_path, f.new_path):
                if p and p not in out:
                    out.append(p)
        return out

    @property
    def changed_lines(self) -> int:
        return sum(len(f.added) + len(f.removed) for f in self.files)


def _strip_prefix(raw: str) -> str | None:
    path = raw.split("\t", 1)[0].strip()
    if path == "/dev/null":
        return None
    if path.startswith(("a/", "b/")):
        path = path[2:]
    return path


def parse_patch(text: str) -> Patch:
    lines = text.splitlines()
    files: list[FilePatch] = []
    i = 0
    current: FilePatch | None = None
    while i < len(lines):
        line = lines[i]
        if line.startswith("--- ") and i + 1 < len(lines) and lines[i + 1].startswith("+++ "):
            current = FilePatch(_strip_prefix(line[4:]), _strip_prefix(lines[i + 1][4:]))
            if current.old_path is None and current.new_path is None:
                raise PatchError("diff header has /dev/null on both sides")
            files.append(current)
            i += 2
            continue
        m = _HUNK.match(line)
        if m:
            if current is None:
                raise PatchError("hunk before file header")
            old_count = int(m.group(2)) if m.group(2) is not None else 1
            new_count = int(m.group(4)) if m.group(4) is not None else 1
            hunk = Hunk(old_start=int(m.group(1)))
            i += 1
            seen_old = seen_new = 0
            while i < len(lines) and (seen_old < old_count or seen_new < new_count):
                body = lines[i]
                if body.startswith("\\"):  # "\ No newline at end of file"
                    i += 1
                    continue
                tag = body[:1] if body else " "
                if tag not in (" ", "+", "-"):
                    break
                hunk.lines.append(body if body else " ")
                if tag in (" ", "-"):
                    seen_old += 1
                if tag in (" ", "+"):
                    seen_new += 1
                i += 1
            if seen_old != old_count or seen_new != new_count:
                raise PatchError(
                    f"hunk at -{hunk.old_start} declares {old_count}/{new_count} lines but has {seen_old}/{seen_new}"
                )
            current.hunks.append(hunk)
            continue
        i += 1
    if not files:
        raise PatchError("no file headers found; expected a unified diff with ---/+++ lines")
    for f in files:
        if not f.hunks and not f.is_deleted:
            raise PatchError(f"{f.path}: no hunks")
    return Patch(files=files, text=text)


def _find(haystack: list[str], needle: list[str], hint: int) -> int:
    if not needle:
        return min(max(hint, 0), len(haystack))
    candidates = range(len(haystack) - len(needle) + 1)
    for start in sorted(candidates, key=lambda s: abs(s - hint)):
        if haystack[start : start + len(needle)] == needle:
            return start
    return -1


def apply_to_text(original: str, fp: FilePatch) -> str:
    had_trailing_newline = original.endswith("\n") or original == ""
    src = original.splitlines()
    offset = 0
    for hunk in fp.hunks:
        hint = hunk.old_start - 1 + offset
        pos = _find(src, hunk.old_lines, hint)
        if pos < 0:
            preview = "\n".join(hunk.old_lines[:3])
            raise PatchError(f"{fp.path}: hunk does not match file contents near:\n{preview}")
        src[pos : pos + len(hunk.old_lines)] = hunk.new_lines
        offset += len(hunk.new_lines) - len(hunk.old_lines)
    out = "\n".join(src)
    if src and had_trailing_newline:
        out += "\n"
    return out


def safe_join(root: Path, rel: str) -> Path:
    """Resolve ``rel`` under ``root``; refuse anything that escapes it."""
    if not rel or rel.startswith("/") or re.match(r"^[A-Za-z]:", rel):
        raise PatchError(f"absolute or empty path not allowed: {rel!r}")
    target = (root / rel).resolve()
    root_resolved = root.resolve()
    if target != root_resolved and root_resolved not in target.parents:
        raise PatchError(f"path escapes the workspace: {rel!r}")
    return target


def apply_patch(root: Path, patch: Patch) -> list[str]:
    """Apply ``patch`` under ``root``. All-or-nothing: computes every new file
    body first, then writes. Returns the touched paths."""
    staged: list[tuple[Path, str | None]] = []
    for fp in patch.files:
        if fp.is_new:
            target = safe_join(root, fp.new_path or "")
            if target.exists():
                raise PatchError(f"{fp.new_path}: file already exists")
            staged.append((target, apply_to_text("", fp)))
        elif fp.is_deleted:
            target = safe_join(root, fp.old_path or "")
            if not target.exists():
                raise PatchError(f"{fp.old_path}: cannot delete, file not found")
            staged.append((target, None))
        else:
            src = safe_join(root, fp.old_path or "")
            if not src.exists():
                raise PatchError(f"{fp.old_path}: file not found")
            body = apply_to_text(src.read_text(), fp)
            dest = safe_join(root, fp.new_path or "")
            if dest != src:
                staged.append((src, None))
            staged.append((dest, body))
    for target, body in staged:
        if body is None:
            target.unlink()
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(body)
    return patch.paths
