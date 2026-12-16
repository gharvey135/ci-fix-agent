"""Strip secrets from anything before it is sent to the model.

Two layers:
1. Known token shapes (GitHub, AWS, Anthropic, Slack, JWT, private keys,
   bearer headers, ``NAME=value`` where NAME looks secret).
2. Literal values of the current process's secret-looking environment
   variables, so a token echoed by a build step is removed even if its shape
   is unknown.
"""

from __future__ import annotations

import os
import re
from collections.abc import Mapping

REDACTED = "[REDACTED]"

_SECRET_NAME = re.compile(r"(?i)(token|secret|passw(or)?d|api[_-]?key|private[_-]?key|credential|auth)")

_PATTERNS: list[re.Pattern[str]] = [
    re.compile(r"gh[pousr]_[A-Za-z0-9]{20,}"),
    re.compile(r"github_pat_[A-Za-z0-9_]{20,}"),
    re.compile(r"sk-ant-[A-Za-z0-9_-]{10,}"),
    re.compile(r"sk-[A-Za-z0-9]{20,}"),
    re.compile(r"AKIA[0-9A-Z]{16}"),
    re.compile(r"xox[abpr]-[A-Za-z0-9-]{10,}"),
    re.compile(r"eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z ]*PRIVATE KEY-----"),
    re.compile(r"(?i)(authorization:\s*(?:bearer|token|basic)\s+)\S+"),
]

# NAME=value or NAME: value where NAME looks like a secret.
_ASSIGNMENT = re.compile(
    r"(?P<name>\b[A-Za-z_][A-Za-z0-9_]*(?:TOKEN|SECRET|PASSWORD|PASSWD|API_KEY|APIKEY|PRIVATE_KEY|CREDENTIALS?)[A-Za-z0-9_]*)"
    r"(?P<sep>\s*[=:]\s*)(?P<q>['\"]?)(?P<value>[^\s'\"]{4,})(?P=q)",
    re.IGNORECASE,
)


def _env_secret_values(env: Mapping[str, str]) -> list[str]:
    values = [v for k, v in env.items() if _SECRET_NAME.search(k) and v and len(v) >= 8]
    return sorted(set(values), key=len, reverse=True)


def redact(text: str, env: Mapping[str, str] | None = None) -> str:
    """Return ``text`` with secrets replaced by ``[REDACTED]``."""
    if not text:
        return text
    for value in _env_secret_values(os.environ if env is None else env):
        text = text.replace(value, REDACTED)
    for rx in _PATTERNS:
        if rx.groups:
            text = rx.sub(lambda m: m.group(1) + REDACTED, text)
        else:
            text = rx.sub(REDACTED, text)
    text = _ASSIGNMENT.sub(
        lambda m: (
            f"{m.group('name')}{m.group('sep')}{m.group('q')}{REDACTED}{m.group('q')}"
            if m.group("value") != REDACTED
            else m.group(0)
        ),
        text,
    )
    return text
