"""Auto-fix of the 日報's 懸念 (2026-12-19): concern extraction, the file policy, the decision queue, Discord routing
and the human-clicked merge of a pinned commit."""
from __future__ import annotations

import json
import subprocess

import pytest

from botterter.agent import fixer
from botterter.ops import autofix_watch as af
from botterter.ops.discord_bot import route

REPORT = """# 日報

## 学び
- なにか

## 懸念
- **`funding_extreme` の z が -3e18**: MAD ≒ 0 で割っている。
  - 再現: NOT
- 手数料プランを変えるか判断してほしい。

## 次の候補
- x
"""


def test_extract_concerns():
    c = fixer.extract_concerns(REPORT)
    assert c.startswith("- **`funding_extreme`")
    assert "手数料" in c and "次の候補" not in c and "学び" not in c


def test_extract_concerns_heading_variants_and_missing():
    assert "見て" in fixer.extract_concerns("## 懸念（見てほしい点）\n- 見て\n")
    assert fixer.extract_concerns("## 学び\n- x\n") == ""
    # a sub-heading inside the section stays in it
    assert "sub" in fixer.extract_concerns("## 懸念\n### sub\n- a\n## 次\n- b\n")


@pytest.mark.parametrize("path,ok", [
    ("src/botterter/scanners/funding.py", True),
    ("src/botterter/equity/data.py", True),
    ("tests/test_scanners.py", True),
    ("wiki/methods/scanners.md", True),
    ("src/botterter/backtest/gate.py", False),
    ("src/botterter/fx/gate.py", False),
    ("src/botterter/discovery/queue.py", False),
    ("src/botterter/ops/live.py", False),
    ("src/botterter/equity/broker.py", False),
    ("src/botterter/adapters/hyperliquid.py", False),
    ("src/botterter/agent/fixer.py", False),
    ("config/risk_limits.yaml", False),
    ("config/scanners.yaml", False),
    ("agents/prompts/research.md", False),
    ("CLAUDE.md", False),
    ("strategies/foo.py", False),
    ("autofix_result.json", False),
])
def test_path_policy(path, ok):
    assert fixer.path_allowed(path) is ok


def test_decision_queue_dedupes_and_respects_closes(tmp_path):
    p = tmp_path / "decisions.json"
    q = {"kind": "decision", "key": "eq-commission-plan", "question": "手数料プランを変えますか？"}
    assert fixer.merge_decisions([q], "eq", "r1", path=p) == ["eq-commission-plan"]
    assert fixer.merge_decisions([q], "hl", "r2", path=p) == []           # same question again: no new item
    item = fixer.load_decisions(p)["items"]["eq-commission-plan"]
    assert item["times"] == 2 and item["domains"] == ["eq", "hl"]
    # the human closed it on Discord: the next run does not reopen it unless it says so
    fixer.merge_decisions([], "eq", "r3", path=p, closed={"eq-commission-plan": "dismissed"})
    assert fixer.merge_decisions([q], "eq", "r4", path=p) == []
    assert fixer.open_decisions(p) == {}
    assert fixer.merge_decisions([{**q, "reopen": True}], "eq", "r5", path=p) == ["eq-commission-plan"]
    out = fixer.render_decisions_md(p, tmp_path / "decisions.md")
    assert "eq-commission-plan" in out.read_text(encoding="utf-8")


def test_routes_by_domain():
    ch = {"alerts": 1, "approvals": 2, "daily": 3, "equity": 4, "fx": 5}
    assert route({"kind": "autofix", "text": ""}, ch) == "approvals"
    assert route({"kind": "decision", "text": ""}, ch) == "approvals"
    assert route({"kind": "autofix", "text": "", "domain": "moomoo"}, ch) == "equity"
    assert route({"kind": "decision", "text": "", "domain": "mt5"}, ch) == "fx"


def test_restart_hints():
    assert af.restart_hints(["src/botterter/collectors/hl_stream.py"]) == ["collector"]
    assert af.restart_hints(["src/botterter/scanners/x.py", "tests/t.py"]) == ["signals"]
    assert af.restart_hints(["wiki/a.md"]) == []
    assert af.restart_hints(["src/botterter/fx/bars.py"]) == ["fx", "signals"]
    assert af.restart_hints(["src/botterter/config.py"]) == ["collector", "fx", "ops", "signals"]
    assert af.restart_hints(["src/botterter/ops/live.py"]) == ["ops", "signals"]
    assert af.restart_hints(["src/botterter/agent/report.py"]) == []
    # a module the ops process has imported keeps its old code there too
    assert af.restart_hints(["src/botterter/agent/fixer.py"], {"botterter.agent.fixer"}) == ["ops"]
    assert af.restart_hints(["src/botterter/discovery/__init__.py"], {"botterter.discovery"}) == ["ops", "signals"]


def _git(cwd, *args):
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


@pytest.fixture
def repo(tmp_path, monkeypatch):
    r = tmp_path / "repo"
    (r / "src").mkdir(parents=True)
    _git(tmp_path, "init", "-q", "-b", "main", str(r))
    _git(r, "config", "user.email", "t@t")
    _git(r, "config", "user.name", "t")
    (r / "src" / "a.py").write_text("x = 1\n")
    _git(r, "add", ".")
    _git(r, "commit", "-q", "-m", "base")
    monkeypatch.setattr(af, "PROJECT_ROOT", r)
    monkeypatch.setattr(af, "LOCK", r / "state" / "agent.lock")
    monkeypatch.setattr(fixer, "AUTOFIX_DIR", tmp_path / "autofix")
    monkeypatch.setattr(fixer, "OUTCOMES", tmp_path / "autofix" / "outcomes.jsonl")
    return r


def _branch(r, name, rel, text):
    base = _git(r, "rev-parse", "HEAD")
    _git(r, "checkout", "-q", "-b", f"autofix/{name}")
    p = r / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text)
    _git(r, "add", ".")
    _git(r, "commit", "-q", "-m", "fix")
    sha = _git(r, "rev-parse", "HEAD")
    _git(r, "checkout", "-q", "main")
    return base, sha


def test_merge_pinned_commit(repo, tmp_path):
    base, sha = _branch(repo, "hl-1", "src/a.py", "x = 2\n")
    store = af.AutofixStore(tmp_path / "pins")
    store.dir.mkdir()
    store.save({"pins": {"hl-1": {"sha": sha, "base": base, "files": ["src/a.py"], "domain": "hl",
                                  "status": "pending"}}, "proposals_seen": 0, "decisions_posted": []})
    (repo / "state").mkdir()
    (repo / "state" / "agent.lock").write_text("1")
    assert "実行中" in af.merge("hl-1", 7, store)                    # never during a research run
    (repo / "state" / "agent.lock").unlink()
    msg = af.merge("hl-1", 7, store)
    assert msg.startswith("✅"), msg
    assert "push" in msg
    assert store.load()["post_merge"]["push"]["fixes"] == ["hl-1"]          # queued for the post-merge step
    assert (repo / "src" / "a.py").read_text() == "x = 2\n"
    assert store.load()["pins"]["hl-1"]["status"] == "merged"
    assert json.loads(fixer.OUTCOMES.read_text().splitlines()[-1])["status"] == "merged"
    assert "既に" in af.merge("hl-1", 7, store)


def test_merge_refuses_protected_or_changed_files(repo, tmp_path):
    base, sha = _branch(repo, "hl-2", "config/risk_limits.yaml", "x: 1\n")
    store = af.AutofixStore(tmp_path / "pins")
    store.dir.mkdir()
    store.save({"pins": {"hl-2": {"sha": sha, "base": base, "files": ["src/a.py"], "domain": "hl",
                                  "status": "pending"}}, "proposals_seen": 0, "decisions_posted": []})
    assert "中止" in af.merge("hl-2", 7, store)
    assert not (repo / "config").exists()


def test_concurrent_edits_in_main_are_kept_before_restore(tmp_path):
    from botterter.agent.integrity import Snapshot

    root = tmp_path / "root"
    (root / "src").mkdir(parents=True)
    (root / "src" / "m.py").write_text("old\n")
    snap = Snapshot(tmp_path / "run", root=root)
    snap.take()
    (root / "src" / "m.py").write_text("human edit\n")
    assert fixer._keep_overwritten(snap, tmp_path / "kept") == ["src/m.py"]
    assert (tmp_path / "kept" / "src" / "m.py").read_text() == "human edit\n"
