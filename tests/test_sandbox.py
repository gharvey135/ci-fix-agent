from ci_fix_agent.sandbox import TestRunner, Workspace, parse_counts, truncate


def test_workspace_is_a_copy(pricing_repo):
    with Workspace.copy_of(pricing_repo) as ws:
        (ws.root / "shop/pricing.py").write_text("broken = True\n")
    assert "def discounted" in (pricing_repo / "shop/pricing.py").read_text()


def test_runs_targets_and_counts(pricing_repo):
    with Workspace.copy_of(pricing_repo) as ws:
        run = TestRunner().run(ws)
        assert not run.passed
        assert run.counts == {"failed": 1, "passed": 1}
        assert run.collected == 2
        assert TestRunner().run(ws, ["tests/test_pricing.py::test_bulk"]).passed


def test_environment_is_scrubbed(make_repo, monkeypatch):
    monkeypatch.setenv("SUPER_SECRET_TOKEN", "do-not-leak-1234")
    monkeypatch.setenv("VISIBLE_FLAG", "on")
    repo = make_repo(
        {
            "tests/test_env.py": (
                "import os\n\n\ndef test_env():\n"
                "    assert 'SUPER_SECRET_TOKEN' not in os.environ\n"
                "    assert os.environ.get('VISIBLE_FLAG') == 'on'\n"
            )
        }
    )
    with Workspace.copy_of(repo) as ws:
        assert not TestRunner().run(ws).passed  # VISIBLE_FLAG not allowed yet
        assert TestRunner(allow_env=["VISIBLE_FLAG"]).run(ws).passed


def test_network_is_blocked(make_repo):
    repo = make_repo(
        {
            "tests/test_net.py": (
                "import socket\nimport pytest\n\n\ndef test_no_network():\n"
                "    with pytest.raises(OSError, match='ci-fix-agent sandbox'):\n"
                "        socket.create_connection(('example.com', 80), timeout=1)\n"
            )
        }
    )
    with Workspace.copy_of(repo) as ws:
        run = TestRunner().run(ws)
        assert run.passed, run.output


def test_timeout_kills_run(make_repo):
    repo = make_repo({"tests/test_slow.py": "import time\n\n\ndef test_slow():\n    time.sleep(30)\n"})
    with Workspace.copy_of(repo) as ws:
        run = TestRunner(timeout_s=1).run(ws)
    assert run.timed_out and not run.passed
    assert "timeout" in run.output


def test_parse_counts_uses_final_line():
    out = "!!! Interrupted: 1 error during collection !!!\n1 error in 0.03s\n"
    assert parse_counts(out) == {"errors": 1}
    assert parse_counts("== 2 failed, 5 passed, 1 skipped in 0.10s ==") == {"failed": 2, "passed": 5, "skipped": 1}


def test_truncate_keeps_head_and_tail():
    text = "HEAD" + "x" * 10_000 + "TAIL"
    out = truncate(text, 1000)
    assert out.startswith("HEAD") and out.endswith("TAIL") and len(out) < 1100
