"""Turn raw CI output into structured failures.

Handles pytest (summary lines, tracebacks, collection errors), mypy and
ruff/flake8 style lint output. The parser is deliberately conservative: it
extracts what it can name with confidence and leaves the rest to the model.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

# Failure kinds. "environment" kinds are never patched by the agent.
ASSERTION = "assertion"
IMPORT = "import_error"
ATTRIBUTE = "attribute_error"
NAME = "name_error"
TYPE = "type_error"
SYNTAX = "syntax_error"
TIMEOUT = "timeout"
MISSING_ENV = "missing_env_var"
MISSING_DEPENDENCY = "missing_dependency"
NETWORK = "network"
LINT = "lint"
TYPECHECK = "typecheck"
OTHER = "other"

ENVIRONMENT_KINDS = {MISSING_ENV, MISSING_DEPENDENCY, NETWORK}


@dataclass
class Frame:
    path: str
    line: int


@dataclass
class Failure:
    kind: str
    test_id: str | None = None
    path: str | None = None
    line: int | None = None
    message: str = ""
    detail: str | None = None  # e.g. the missing env var name


@dataclass
class ParsedLog:
    failures: list[Failure] = field(default_factory=list)
    frames: list[Frame] = field(default_factory=list)
    summary: str | None = None

    @property
    def failing_tests(self) -> list[str]:
        seen: list[str] = []
        for f in self.failures:
            if f.test_id and f.test_id not in seen:
                seen.append(f.test_id)
        return seen

    @property
    def is_environment_only(self) -> bool:
        return bool(self.failures) and all(f.kind in ENVIRONMENT_KINDS for f in self.failures)


_SUMMARY_LINE = re.compile(r"^(FAILED|ERROR) (\S+?)(?: - (.*))?$")
_FINAL_SUMMARY = re.compile(r"^=+ (.*(?:passed|failed|error|errors).*) in [\d.]+s.*=+$")
_PYTEST_FRAME = re.compile(r"^([\w./-]+\.py):(\d+): (?:in \w+|\w+(?:Error|Exception)\b)")
_PY_FRAME = re.compile(r'File "([^"]+\.py)", line (\d+)')
_MYPY = re.compile(r"^([\w./-]+\.py):(\d+): error: (.+?)(?:\s+\[[\w-]+\])?$")
_LINT = re.compile(r"^([\w./-]+\.py):(\d+):(\d+): ([A-Z]+\d+) (.+)$")
_KEYERROR_ENV = re.compile(r"KeyError: '([A-Z][A-Z0-9_]{2,})'")
_ENV_PHRASE = re.compile(
    r"(?:environment variable|env var)\s+'?\"?([A-Z][A-Z0-9_]{2,})'?\"?\s+(?:is\s+)?(?:not set|missing|unset|required)",
    re.IGNORECASE,
)
_NO_MODULE = re.compile(r"ModuleNotFoundError: No module named '([\w.]+)'")
_NETWORK = re.compile(
    r"ConnectionRefusedError|Could not resolve host|Name or service not known|"
    r"Temporary failure in name resolution|NewConnectionError|network is unreachable",
    re.IGNORECASE,
)


def _classify(message: str, log: str, local_modules: set[str]) -> tuple[str, str | None]:
    m = _ENV_PHRASE.search(message) or _ENV_PHRASE.search(log)
    if m:
        return MISSING_ENV, m.group(1)
    m = _KEYERROR_ENV.search(message)
    if m and "environ" in log:
        return MISSING_ENV, m.group(1)
    m = _NO_MODULE.search(message) or (_NO_MODULE.search(log) if "ModuleNotFoundError" in message else None)
    if m:
        top = m.group(1).split(".")[0]
        if top not in local_modules:
            return MISSING_DEPENDENCY, top
        return IMPORT, top
    if _NETWORK.search(message):
        return NETWORK, None
    if "ImportError" in message or "ModuleNotFoundError" in message:
        return IMPORT, None
    if "AttributeError" in message:
        return ATTRIBUTE, None
    if "NameError" in message:
        return NAME, None
    if "TypeError" in message:
        return TYPE, None
    if "SyntaxError" in message or "IndentationError" in message:
        return SYNTAX, None
    if "TimeoutError" in message or "Timeout" in message or "timed out" in message:
        return TIMEOUT, None
    if "assert" in message.lower():
        return ASSERTION, None
    return OTHER, None


_ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
# `gh run view --log` prefixes every line with "<job>\t<step>\t<timestamp> ".
_GH_PREFIX = re.compile(r"^(?:[^\t\n]*\t[^\t\n]*\t)?(?:\ufeff)?(?:\d{4}-\d\d-\d\dT[\d:.]+Z ?)?", re.MULTILINE)


def normalize_log(log: str) -> str:
    """Strip ANSI colour codes and GitHub Actions job/step/timestamp prefixes."""
    return _GH_PREFIX.sub("", _ANSI.sub("", log))


def _collection_error(log: str, path: str) -> str:
    """For ``ERROR path`` lines with no message, take the first ``E`` line of
    that file's ``ERROR collecting`` section."""
    lines = log.splitlines()
    for i, line in enumerate(lines):
        if "ERROR collecting" in line and path in line:
            for follow in lines[i + 1 : i + 80]:
                stripped = follow.strip()
                if stripped.startswith("E "):
                    return stripped[1:].strip()
                if stripped.startswith(("___", "===")):
                    break
    return ""


def parse_log(log: str, local_modules: set[str] | None = None) -> ParsedLog:
    """Parse CI output. ``local_modules`` names top-level packages that live in
    the repo, so an import failure of one of them is a code bug, not a missing
    dependency."""
    local = local_modules or set()
    log = normalize_log(log)
    parsed = ParsedLog()
    for raw in log.splitlines():
        line = raw.rstrip()
        m = _SUMMARY_LINE.match(line)
        if m:
            target, message = m.group(2), (m.group(3) or "").strip()
            if not message:
                message = _collection_error(log, target)
            kind, detail = _classify(message, log, local)
            path = target.split("::", 1)[0]
            parsed.failures.append(
                Failure(
                    kind=kind,
                    test_id=target,
                    path=path,
                    message=message,
                    detail=detail,
                )
            )
            continue
        m = _FINAL_SUMMARY.match(line)
        if m:
            parsed.summary = m.group(1)
            continue
        m = _MYPY.match(line)
        if m:
            parsed.failures.append(Failure(kind=TYPECHECK, path=m.group(1), line=int(m.group(2)), message=m.group(3)))
            continue
        m = _LINT.match(line)
        if m:
            parsed.failures.append(
                Failure(
                    kind=LINT,
                    path=m.group(1),
                    line=int(m.group(2)),
                    message=f"{m.group(4)} {m.group(5)}",
                )
            )
            continue
        for rx in (_PYTEST_FRAME, _PY_FRAME):
            fm = rx.search(line)
            if fm:
                frame = Frame(path=fm.group(1), line=int(fm.group(2)))
                if frame not in parsed.frames:
                    parsed.frames.append(frame)
                break
    return parsed


def is_test_path(path: str) -> bool:
    p = path.replace("\\", "/")
    name = p.rsplit("/", 1)[-1]
    parts = p.split("/")
    return (
        name.startswith("test_")
        or name.endswith("_test.py")
        or name == "conftest.py"
        or "tests" in parts[:-1]
        or "test" in parts[:-1]
    )
