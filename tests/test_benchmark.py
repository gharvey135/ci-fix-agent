"""The benchmark is part of the test suite: fixtures must be well formed, and the
committed results must be exactly what a fresh run produces."""

import json

import pytest

from ci_fix_agent.evaluation import DEFAULT_CASES_DIR, run_benchmark
from ci_fix_agent.patch import parse_patch

CASES = sorted(p for p in DEFAULT_CASES_DIR.iterdir() if (p / "case.json").exists())
RESULTS = DEFAULT_CASES_DIR.parent / "results"


def test_benchmark_has_cases():
    assert 10 <= len(CASES) <= 14


@pytest.mark.parametrize("case", CASES, ids=lambda p: p.name)
def test_case_is_well_formed(case):
    meta = json.loads((case / "case.json").read_text())
    assert meta["expected"] in ("fix", "no_patch")
    assert (case / "repo" / "tests").is_dir()
    if meta["expected"] == "fix":
        assert (case / "oracle").is_dir(), "fix cases need held-out oracle tests"
    for diff in (case / "patches").glob("*.diff"):
        parse_patch(diff.read_text())
    script = json.loads((case / "script.json").read_text())
    for turn in script["turns"]:
        for call in turn.get("tool_calls", []):
            if "patch_file" in call["input"]:
                assert (case / call["input"]["patch_file"]).exists()


@pytest.mark.parametrize("audit_only,name", [(False, "scripted"), (True, "scripted-audit-only")])
def test_committed_results_are_reproducible(audit_only, name):
    _, summary = run_benchmark(audit_only=audit_only)
    committed = json.loads((RESULTS / f"{name}.json").read_text())["summary"]
    assert summary == committed
