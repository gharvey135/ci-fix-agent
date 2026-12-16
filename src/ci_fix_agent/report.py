"""Human-facing output: the PR body for a fix, or the diagnosis for a give-up."""

from __future__ import annotations

from .agent import FIXED, AgentResult


def _counts(c: dict[str, int] | None) -> str:
    if not c:
        return "n/a"
    return ", ".join(f"{v} {k}" for k, v in sorted(c.items()))


def _attempts_section(result: AgentResult) -> list[str]:
    rejected = [a for a in result.attempts if a.outcome != "accepted"]
    if not rejected:
        return []
    out = ["", "## Rejected attempts", ""]
    for a in rejected:
        why = "; ".join(a.violations) if a.violations else a.outcome.replace("_", " ")
        out.append(f"{a.number}. {a.summary or '(no summary)'} - {a.outcome}: {why}")
    return out


def pr_body(result: AgentResult, run_url: str | None = None) -> str:
    if result.status != FIXED:
        raise ValueError("pr_body is only for fixed results; use diagnosis_report")
    before = result.evidence.get("before", {})
    after = result.evidence.get("after", {})
    lines = [
        f"## {result.summary or 'Fix failing CI'}",
        "",
        "Automated fix proposed by ci-fix-agent. A human must review before merge.",
        "",
        "## Root cause",
        "",
        result.root_cause or "(not stated)",
        "",
        "## Change",
        "",
        "```diff",
        result.diff.rstrip(),
        "```",
        "",
        "## Test evidence",
        "",
        "| Run | Before | After |",
        "|---|---|---|",
        f"| Previously failing tests | {_counts(before.get('failing_tests_run'))} | {_counts(after.get('failing_tests_run'))} |",
        f"| Full suite | {_counts(before.get('full_suite'))} | {_counts(after.get('full_suite'))} |",
        "",
        "Failing tests targeted:",
        *[f"- `{t}`" for t in result.failing_tests],
        "",
        "## Guardrails",
        "",
        (
            "Checked before apply: no test, CI config, lockfile, build config or secret files touched; "
            "diff size within limit; collected test count did not drop."
        ),
        f"Model turns used: {result.iterations}. Patch attempts: {len(result.attempts)}.",
    ]
    lines += _attempts_section(result)
    if run_url:
        lines += ["", f"Failing run: {run_url}"]
    return "\n".join(lines) + "\n"


def diagnosis_report(result: AgentResult) -> str:
    lines = [
        f"## ci-fix-agent: no patch ({result.status})",
        "",
        result.diagnosis or "(no diagnosis)",
        "",
        "Failing tests:",
        *([f"- `{t}`" for t in result.failing_tests] or ["- none parsed"]),
    ]
    lines += _attempts_section(result)
    return "\n".join(lines) + "\n"
