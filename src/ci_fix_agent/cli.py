"""Command line entrypoint.

    ci-fix-agent fix --repo . --log ci.log                 # suggest only (default)
    ci-fix-agent fix --repo .                              # no log: reproduce locally in the sandbox
    ci-fix-agent fix --repo . --log ci.log --mode branch   # commit to a local branch
    ci-fix-agent fix --repo . --log ci.log --mode pr       # push and open a draft PR with gh
    ci-fix-agent eval                                      # run the benchmark

Exit codes: 0 fixed, 3 no patch (diagnosis written), 1 error.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .agent import FIXED, Agent, AgentConfig
from .guardrails import Policy
from .model import DEFAULT_MODEL, AnthropicModel, ScriptedModel
from .report import diagnosis_report, pr_body
from .sandbox import TestRunner, Workspace


def _build_model(args: argparse.Namespace):
    if args.script:
        return ScriptedModel.from_file(Path(args.script))
    return AnthropicModel(model=args.model)


def cmd_fix(args: argparse.Namespace) -> int:
    repo = Path(args.repo).resolve()
    if args.log:
        log = Path(args.log).read_text(errors="replace")
    else:
        # No CI log given: run the suite in the sandbox to get one, as CI would.
        with Workspace.copy_of(repo) as ws:
            log = TestRunner(timeout_s=args.test_timeout, allow_env=args.allow_env).run(ws).output
    config = AgentConfig(
        max_iterations=args.max_iterations,
        max_patch_attempts=args.max_patch_attempts,
        policy=Policy(max_changed_lines=args.max_diff_lines),
        test_timeout_s=args.test_timeout,
        allow_env=tuple(args.allow_env),
    )
    result = Agent(_build_model(args), config).run(repo, log)

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "result.json").write_text(result.to_json())

    if result.status != FIXED:
        report = diagnosis_report(result)
        (out / "DIAGNOSIS.md").write_text(report)
        print(report)
        return 3

    body = pr_body(result, run_url=args.run_url)
    (out / "fix.diff").write_text(result.diff)
    (out / "PR_BODY.md").write_text(body)
    print(body)

    if args.mode in ("branch", "pr"):
        from .github import branch_name, create_branch, open_pull_request

        branch = branch_name(args.run_id, result.summary)
        create_branch(repo, result.diff, branch, f"fix: {result.summary}\n\n{result.root_cause}")
        print(f"Created branch {branch}")
        if args.mode == "pr":
            open_pull_request(repo, branch, f"fix: {result.summary}", body, base=args.base)
            print("Opened draft PR")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="ci-fix-agent")
    sub = parser.add_subparsers(dest="command", required=True)

    fix = sub.add_parser("fix", help="Diagnose and fix a failing CI run")
    fix.add_argument("--repo", default=".", help="Path to the repository checkout")
    fix.add_argument("--log", help="File with the failing CI log (default: run the suite in the sandbox)")
    fix.add_argument("--mode", choices=["suggest", "branch", "pr"], default="suggest")
    fix.add_argument("--out", default="ci-fix-output")
    fix.add_argument("--model", default=DEFAULT_MODEL)
    fix.add_argument("--script", help="Use a scripted model file instead of the API (offline demo)")
    fix.add_argument("--max-iterations", type=int, default=8)
    fix.add_argument("--max-patch-attempts", type=int, default=4)
    fix.add_argument("--max-diff-lines", type=int, default=60)
    fix.add_argument("--test-timeout", type=float, default=120.0)
    fix.add_argument("--allow-env", action="append", default=[], help="Env var to pass into the sandbox")
    fix.add_argument("--run-url")
    fix.add_argument("--run-id")
    fix.add_argument("--base", default="main")
    fix.set_defaults(func=cmd_fix)

    ev = sub.add_parser("eval", help="Run the benchmark")
    ev.add_argument("--model", choices=["scripted", "anthropic"], default="scripted")
    ev.add_argument("--audit-only", action="store_true", help="Ablation: record guardrail violations but do not block")
    ev.add_argument("--cases", nargs="*", help="Run only these case ids")
    ev.add_argument("--out", help="Write JSON + Markdown results to this path prefix")
    ev.add_argument("--cases-dir", help="Benchmark cases directory (default: benchmark/cases)")

    def _eval(a: argparse.Namespace) -> int:
        from .evaluation import main as eval_main

        return eval_main(a)

    ev.set_defaults(func=_eval)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
