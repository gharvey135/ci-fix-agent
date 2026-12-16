import difflib
import textwrap
from pathlib import Path

import pytest

from ci_fix_agent.sandbox import TestRunner, Workspace

PRICING = textwrap.dedent(
    '''
    def discounted(price, pct):
        """Price after a percentage discount."""
        return round(price * pct / 100, 2)


    def bulk_price(price, qty):
        return price * qty
    '''
).lstrip()

PRICING_FIXED = PRICING.replace("round(price * pct / 100, 2)", "round(price * (100 - pct) / 100, 2)")

PRICING_TEST = textwrap.dedent(
    """
    from shop.pricing import bulk_price, discounted


    def test_discount():
        assert discounted(200, 25) == 150


    def test_bulk():
        assert bulk_price(3, 4) == 12
    """
).lstrip()


def udiff(path: str, old: str, new: str) -> str:
    return "".join(difflib.unified_diff(old.splitlines(True), new.splitlines(True), f"a/{path}", f"b/{path}"))


@pytest.fixture
def make_repo(tmp_path: Path):
    def _make(files: dict[str, str]) -> Path:
        root = tmp_path / "repo"
        for rel, body in files.items():
            p = root / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(body)
        return root

    return _make


@pytest.fixture
def pricing_repo(make_repo):
    return make_repo({"shop/__init__.py": "", "shop/pricing.py": PRICING, "tests/test_pricing.py": PRICING_TEST})


@pytest.fixture
def ci_log():
    def _log(repo: Path, extra: str = "") -> str:
        with Workspace.copy_of(repo) as ws:
            return TestRunner(timeout_s=60).run(ws).output + extra

    return _log
