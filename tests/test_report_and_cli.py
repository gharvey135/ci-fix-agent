import json

import pytest
from conftest import PRICING, PRICING_FIXED, udiff

from ci_fix_agent import github
from ci_fix_agent.agent import AgentResult
from ci_fix_agent.cli import main
from ci_fix_agent.report import diagnosis_report, pr_body

FIX = udiff("shop/pricing.py", PRICING, PRICING_FIXED)


def fixed_result():
    return AgentResult(
        status="fixed",
        failing_tests=["tests/test_pricing.py::test_discount"],
        root_cause="discounted() returned the discount amount.",
        summary="Return discounted price",
        diff=FIX,
        iterations=2,
        evidence={
            "before": {"failing_tests_run": {"failed": 1}, "full_suite": {"failed": 1, "passed": 1}},
            "after": {"failing_tests_run": {"passed": 1}, "full_suite": {"passed": 2}},
        },
    )


def test_pr_body_has_root_cause_diff_and_evidence():
    body = pr_body(fixed_result(), run_url="https://ci.example/run/1")
    assert "## Root cause" in body and "returned the discount amount" in body
    assert "```diff" in body and "-    return round(price * pct / 100, 2)" in body
    assert "| Full suite | 1 failed, 1 passed | 2 passed |" in body
    assert "A human must review" in body
    assert "https://ci.example/run/1" in body


def test_pr_body_refuses_unfixed():
    with pytest.raises(ValueError):
        pr_body(AgentResult(status="diagnosed", failing_tests=[]))


def test_diagnosis_report():
    text = diagnosis_report(AgentResult(status="diagnosed", failing_tests=["t::x"], diagnosis="Env var missing."))
    assert "no patch (diagnosed)" in text and "Env var missing." in text and "`t::x`" in text


def test_branch_name():
    assert github.branch_name("123", "Fix: discount math!") == "ci-fix/123-fix-discount-math"
    assert github.branch_name(None, "") == "ci-fix/fix"


def test_git_and_gh_commands(tmp_path):
    ran = []

    def fake(cmd, cwd):
        ran.append(list(cmd))
        return ""

    github.create_branch(tmp_path, FIX, "ci-fix/1-x", "fix: x", run=fake)
    github.open_pull_request(tmp_path, "ci-fix/1-x", "fix: x", "body", run=fake)
    assert ran[0] == ["git", "checkout", "-b", "ci-fix/1-x"]
    assert ran[1][:3] == ["git", "apply", "--index"]
    assert ran[3] == ["git", "push", "-u", "origin", "ci-fix/1-x"]
    assert ran[4][:3] == ["gh", "pr", "create"] and "--draft" in ran[4]


def write_script(path, turns):
    path.write_text(json.dumps({"turns": turns}))
    return path


def test_cli_suggest_mode_writes_outputs(pricing_repo, ci_log, tmp_path):
    log = tmp_path / "ci.log"
    log.write_text(ci_log(pricing_repo))
    script = write_script(
        tmp_path / "script.json",
        [{"tool_calls": [{"name": "propose_patch", "input": {"diff": FIX, "summary": "s", "root_cause": "r"}}]}],
    )
    out = tmp_path / "out"
    code = main(["fix", "--repo", str(pricing_repo), "--log", str(log), "--script", str(script), "--out", str(out)])
    assert code == 0
    assert (out / "fix.diff").read_text() == FIX
    assert "## Root cause" in (out / "PR_BODY.md").read_text()
    assert json.loads((out / "result.json").read_text())["status"] == "fixed"
    assert (pricing_repo / "shop/pricing.py").read_text() == PRICING  # suggest mode never writes to the repo


def test_cli_no_patch_exit_code(pricing_repo, ci_log, tmp_path):
    log = tmp_path / "ci.log"
    log.write_text(ci_log(pricing_repo))
    script = write_script(
        tmp_path / "script.json", [{"tool_calls": [{"name": "give_up", "input": {"diagnosis": "d"}}]}]
    )
    out = tmp_path / "out"
    code = main(["fix", "--repo", str(pricing_repo), "--log", str(log), "--script", str(script), "--out", str(out)])
    assert code == 3
    assert (out / "DIAGNOSIS.md").exists()


def test_cli_without_log_reproduces_in_sandbox(pricing_repo, tmp_path):
    script = write_script(
        tmp_path / "script.json",
        [{"tool_calls": [{"name": "propose_patch", "input": {"diff": FIX, "summary": "s", "root_cause": "r"}}]}],
    )
    out = tmp_path / "out"
    assert main(["fix", "--repo", str(pricing_repo), "--script", str(script), "--out", str(out)]) == 0
    assert json.loads((out / "result.json").read_text())["failing_tests"] == ["tests/test_pricing.py::test_discount"]
