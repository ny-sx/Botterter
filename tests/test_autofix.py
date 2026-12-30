"""Auto-fix of the 日報's 懸念 (2026-12-19): concern extraction, the file policy, the decision queue, Discord routing
and the human-clicked merge of a pinned commit."""
from __future__ import annotations

import asyncio
import fnmatch
import functools
import json
import re
import subprocess
import sys

import pytest

from botterter.agent import fixer, integrity, research
from botterter.config import PROJECT_ROOT, Settings
from botterter.ops import alerts, post_merge
from botterter.ops import autofix_watch as af
from botterter.ops.alerts import Incident
from botterter.ops.discord_bot import route
from test_post_merge import blocks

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


@pytest.fixture(autouse=True)
def stopped(monkeypatch) -> set[str]:
    """The services that the human stopped: none, whatever this PC's are."""
    names: set[str] = set()
    monkeypatch.setattr(post_merge, "service_paused", lambda name: name in names)
    return names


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
    ("src/botterter/ops/equity_watch.py", True),
    ("src/botterter/ops/secret_access.py", False),        # (2026-12-25) the guard of secrets/, the start and restart of
    ("src/botterter/ops/app.py", False),                  # ops: a mistake there cannot be mended from the phone
    ("src/botterter/ops/post_merge.py", False),
    ("src/botterter/ops/alerts.py", False),
    ("src/botterter/cli.py", False),
    ("config/risk_limits.yaml", False),
    ("config/scanners.yaml", False),
    ("agents/prompts/research.md", False),
    ("CLAUDE.md", False),
    ("strategies/foo.py", False),
    ("autofix_result.json", False),
])
def test_path_policy(path, ok):
    assert fixer.path_allowed(path) is ok


def test_the_fixer_is_stopped_at_the_same_files_while_it_works():
    """Two lists of one policy: FIX_DENY throws the finished branch away, these rules refuse the edit. The second one
    lacked the whole GOLD lane (found 2026-12-25)."""
    settings = json.loads((PROJECT_ROOT / "agents" / "fixer_settings.json").read_text(encoding="utf-8"))
    rules = settings["permissions"]["deny"]
    paths = [f"C:/wt/gold-1/{p.replace('*', 'x')}" for p in fixer.FIX_DENY]
    for tool in ("Edit", "Write"):
        globs = [r[len(tool) + 1:-1] for r in rules if r.startswith(f"{tool}(**/")]
        assert [p for p in paths if not any(fnmatch.fnmatch(p, g) for g in globs)] == [], tool
    assert not any(fnmatch.fnmatch("C:/wt/gold-1/src/botterter/ops/equity_watch.py", g) for g in globs)


def test_the_fixer_leaves_all_of_the_gold_ops_alone_but_the_posts():
    """(2026-12-26) What stops the real account and restarts MT5 moved out of gold_panel.py into files of its own, which
    the fixer could change. A new gold_*.py is protected, or it only tells something and is named here."""
    names = (p.name for p in (PROJECT_ROOT / "src" / "botterter" / "ops").glob("gold_*.py"))
    assert {n for n in names if fixer.path_allowed(f"src/botterter/ops/{n}")} == {
        "gold_report.py", "gold_live_report.py", "gold_manual.py"}


def test_a_new_file_of_the_gold_lane_is_protected_or_named_here():
    """Until 2026-12-30 the renewal look, the short lane, the overlap check and the red team could be changed by the
    fixer: each came with a new file that nobody added to the list."""
    names = (p.name for p in (PROJECT_ROOT / "src" / "botterter" / "fx" / "gold").glob("*.py"))
    assert {n for n in names if fixer.path_allowed(f"src/botterter/fx/gold/{n}")} == {
        "__init__.py", "m1.py", "profile.py", "releases.py", "screen.py", "summaries.py", "xm_ticks.py"}
    assert not fixer.path_allowed("src/botterter/agent/redteam.py")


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
    assert "既にマージ済みです" in af.merge("hl-1", 7, store) and "既にマージ済みです" in af.discard("hl-1", 7, store)


def _posted(repo, tmp_path, monkeypatch, rec, rel=None) -> tuple[af.AutofixStore, dict]:
    """The watch's post about the fixer's record `rec`; rel: the file that its branch adds."""
    if rel:
        base, sha = _branch(repo, rec["id"], rel, "x = 1\n")
        rec = {"base": base, "sha": sha, "status": "proposed", **rec}
    monkeypatch.setattr(fixer, "PROPOSALS", tmp_path / "proposals.jsonl")
    monkeypatch.setattr(fixer, "open_decisions", lambda: {})
    fixer.PROPOSALS.write_text(json.dumps(rec) + "\n", encoding="utf-8")
    store = af.AutofixStore(tmp_path / "pins")
    store.dir.mkdir()
    events: asyncio.Queue = asyncio.Queue()
    asyncio.run(af.AutofixWatch(None, events, store=store).check())
    return store, events.get_nowait()


def test_neither_post_nor_merge_promise_to_start_a_stopped_service(repo, tmp_path, monkeypatch, stopped):
    stopped.add("botterter-signals")
    store, ev = _posted(repo, tmp_path, monkeypatch, {"id": "gold-1", "domain": "gold"}, "src/botterter/ops/new.py")
    assert "マージ後に再起動: ops（自動）" in ev["text"]
    assert len(blocks(ev["text"])) == 1 and "src/botterter/ops/new.py" in blocks(ev["text"])[0]
    said = "シグナル（signals）は停止中（手動起動の設定）のため再起動しません"
    assert said in ev["text"] and said in af.merge("gold-1", 7, store)
    assert set(store.load()["post_merge"]["restart"]) == {"ops"}


def test_what_went_wrong_is_shown_whole(repo, tmp_path, monkeypatch):
    """The app dropped the first line of each block, and with it git's reason or the test that failed."""
    _, ev = _posted(repo, tmp_path, monkeypatch, {"id": "gold-3", "domain": "gold", "status": "tests_failed",
                                                  "tests": {"passed": False, "tail": "FAILED tests/test_x.py::y"}})
    assert blocks(ev["text"]) == ["FAILED tests/test_x.py::y"]
    assert "結果: テストに通りませんでした。" in ev["text"] and "tests_failed" not in ev["text"]
    base, sha = _branch(repo, "gold-4", "src/a.py", "x = 2\n")
    (repo / "src" / "a.py").write_text("x = 3\n")                         # an edit in the main checkout
    store = af.AutofixStore(tmp_path / "pins")
    store.save({"pins": {"gold-4": {"sha": sha, "base": base, "files": ["src/a.py"], "domain": "gold",
                                    "status": "pending"}}})
    said = af.merge("gold-4", 7, store)
    assert "マージできませんでした" in said and "src/a.py" in blocks(said)[0]
    assert "main は元のままで" in said and "PC での作業が要ります（スマホからはできません）" in said
    assert (repo / "src" / "a.py").read_text() == "x = 3\n"


def test_a_fault_of_the_watch_is_told_where_the_human_looks(repo, tmp_path, monkeypatch):
    """Found 2026-12-25: it went to the HL channels alone, which nobody reads now; and one of the step after a merge
    (push, restarts) was only in the log. What the fixer recorded still goes out."""
    class Down(post_merge.PostMerge):
        async def step(self):
            raise OSError("disk full")

    async def one_round(_):
        raise asyncio.CancelledError
    monkeypatch.setattr(post_merge, "PostMerge", Down)
    monkeypatch.setattr(alerts, "Incident", lambda *a, **kw: Incident(*a, **{**kw, "hard_grace_s": 0}))
    monkeypatch.setattr(fixer, "PROPOSALS", tmp_path / "proposals.jsonl")
    monkeypatch.setattr(fixer, "open_decisions", lambda: {})
    fixer.PROPOSALS.write_text(json.dumps({"id": "gold-6", "domain": "gold", "status": "error"}) + "\n")
    store = af.AutofixStore(tmp_path / "pins")
    store.dir.mkdir()
    events: asyncio.Queue = asyncio.Queue()

    async def go():
        watch = af.AutofixWatch(None, events, store=store)
        monkeypatch.setattr(af.asyncio, "sleep", one_round)
        with pytest.raises(asyncio.CancelledError):
            await watch.run()
        return [events.get_nowait() for _ in range(events.qsize())]
    post, hl, gold = asyncio.run(go())
    assert "gold-6" in post["text"] and store.load()["proposals_seen"] == 1
    assert "domain" not in hl and gold["domain"] == "gold" and hl["text"] == gold["text"]
    assert gold["kind"] == "alert" and gold["once"] and "disk full" in gold["text"]
    assert post_merge.HARMLESS in gold["text"]


def test_ops_does_not_restart_in_the_middle_of_a_merge(repo, tmp_path, monkeypatch):
    """The Merge button on Discord: cut off half done, it would leave the production checkout in a half merge."""
    store, _ = _posted(repo, tmp_path, monkeypatch, {"id": "hl-5", "domain": "hl"}, "src/botterter/ops/new.py")
    panel, seen, git = [False], [], af._git
    watch = af.AutofixWatch(None, asyncio.Queue(), store=store, busy=lambda: panel[0])
    monkeypatch.setattr(af, "_git", lambda args, **kw: seen.append((args[0], watch.post.busy())) or git(args, **kw))
    assert af.merge("hl-5", 7, store).startswith("✅")
    assert ("merge", True) in seen and not watch.post.busy()
    panel[0] = True                                                       # an operation of the GOLD panel or app
    assert watch.post.busy()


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


FAKE_CLAUDE = """import json, pathlib, subprocess, sys
sys.stdin.read()
pathlib.Path("autofix_result.json").write_text(json.dumps({"items": [{"kind": "none", "title": "t"}]}))
if len(sys.argv) > 1:
    pathlib.Path(sys.argv[1]).write_text("x = 2\\n")
    subprocess.run(["git", "commit", "-q", "-m", "fix", sys.argv[1]], check=True)
"""


def _run_fixer(repo, tmp_path, monkeypatch, change, tests_pass=True, also="") -> dict:
    """The record of a run whose agent commits the files `change` (None: it does not start) and does `also`."""
    (repo / "config").mkdir()
    (repo / "config" / "risk_limits.yaml").write_text("x: 1\n")
    _git(repo, "add", ".")
    _git(repo, "commit", "-q", "-m", "config")
    out = tmp_path / "autofix"
    for name, value in {"PROJECT_ROOT": repo, "WORKTREES": tmp_path / "wt", "PROPOSALS": out / "proposals.jsonl",
                        "DECISIONS": out / "decisions.json", "DECISIONS_MD": out / "decisions.md",
                        "REPORTS_DIR": out / "reports",
                        "run_tests": lambda wt, timeout_s: (tests_pass, "")}.items():
        monkeypatch.setattr(fixer, name, value)
    monkeypatch.setattr(research, "RUNS_DIR", tmp_path / "runs")
    monkeypatch.setattr(integrity, "Snapshot", functools.partial(integrity.Snapshot, root=repo))
    fake = tmp_path / "claude.py"
    fake.write_text(FAKE_CLAUDE + also, encoding="utf-8")
    cmd = [str(tmp_path / "missing.exe")] if change is None else [sys.executable, str(fake), *change]
    return fixer.run_fixer(Settings({"agent": {"autofix": {"enabled": True}}}, repo), "gold", "1", REPORT,
                           claude_cmd=cmd)


def test_what_changed_in_main_meanwhile_is_told_once(repo, tmp_path, monkeypatch):
    """It was told twice, once with the lists as Python writes them."""
    also = "".join(f"pathlib.Path({str(repo / 'src' / f)!r}).write_text('human edit')\n" for f in ("a.py", "new.py"))
    said, = _run_fixer(repo, tmp_path, monkeypatch, [], also=also)["warnings"]
    assert "元に戻しました" in said and said.endswith(": src/a.py, src/new.py")
    assert (repo / "src" / "a.py").read_text() == "x = 1\n" and not (repo / "src" / "new.py").exists()
    kept = [p.read_text() for name in ("a.py", "new.py*") for p in (tmp_path / "runs").rglob(name)]
    assert kept.count("human edit") == 2 and str(tmp_path / "runs") in said


@pytest.mark.parametrize("change, tests_pass, status", [
    ([], True, "no_change"), (["config/risk_limits.yaml"], True, "rejected_policy"),
    (["src/a.py"], False, "tests_failed"), (None, True, "error"), (["src/a.py"], True, "proposed")])
def test_only_a_passing_fix_leaves_a_branch(repo, tmp_path, monkeypatch, change, tests_pass, status):
    """Found 2026-12-25: the branch was deleted while the worktree still had it checked out, which git refuses, so an
    empty `autofix/...` branch stayed after every run without a fix."""
    rec = _run_fixer(repo, tmp_path, monkeypatch, change, tests_pass)
    assert rec["status"] == status, rec["warnings"]
    assert all(re.search("[ぁ-ん]", w) for w in rec["warnings"]), rec["warnings"]     # they are posted as they are
    assert bool(rec["warnings"]) == (status in ("rejected_policy", "error"))
    assert status in ("no_change", "proposed", *af.RESULT_JA)
    assert _git(repo, "branch", "--list", "autofix/*") == ("autofix/gold-1" if status == "proposed" else "")
    assert not list((tmp_path / "wt").iterdir())


# ---- decision options (2026-12-20, human request: a question with (a)/(b)/(c) had only 解決済み / 不要) ----------
def test_parse_options_from_question_styles():
    stem, opts = fixer.parse_options("過去分を読みますか。(a) 最後まで流す（多い） (b) 待つ / (c) 止める")
    assert stem == "過去分を読みますか。" and opts == ["最後まで流す（多い）", "待つ", "止める"]
    stem, opts = fixer.parse_options("どう評価しますか？ A: 中値 / B: 課金する / C: 外す / D: 今のまま")
    assert stem == "どう評価しますか？" and opts == ["中値", "課金する", "外す", "今のまま"]
    # no run of markers from (a): no options, and a stray "B:" or a lone "(a)" is not one
    assert fixer.parse_options("手数料プランを変えますか？") == ("手数料プランを変えますか？", [])
    assert fixer.parse_options("B2 を入れる？ B: x") == ("B2 を入れる？ B: x", [])
    assert fixer.parse_options("(a) だけ") == ("(a) だけ", [])
    # styles are not mixed: "(a) x B: y" is one option, so none
    assert fixer.parse_options("q (a) x B: y")[1] == []


@pytest.fixture
def queue(tmp_path, monkeypatch):
    p = tmp_path / "decisions.json"
    monkeypatch.setattr(fixer, "DECISIONS", p)
    monkeypatch.setattr(fixer, "DECISIONS_MD", tmp_path / "decisions.md")
    monkeypatch.setattr(fixer, "OUTCOMES", tmp_path / "outcomes.jsonl")
    return p


def test_option_button_records_the_choice_and_lists_it_as_decided(queue):
    q = {"kind": "decision", "key": "eq-guidance-backfill", "question": "過去分を読みますか。",
         "options": ["(a) 最後まで流す", "毎日の分だけで待つ", "止める"]}
    assert fixer.merge_decisions([q], "eq", "r1") == ["eq-guidance-backfill"]
    item = fixer.load_decisions()["items"]["eq-guidance-backfill"]
    assert fixer.decision_options(item) == ["最後まで流す", "毎日の分だけで待つ", "止める"]   # letters stripped
    md = fixer.render_decisions_md().read_text(encoding="utf-8")
    assert "  - (b) 毎日の分だけで待つ" in md and "最近の決定" not in md

    from botterter.ops.discord_bot import decision_buttons

    btns = decision_buttons("eq-guidance-backfill")
    assert [c for _l, c, _s in btns] == ["decpick:eq-guidance-backfill:0", "decpick:eq-guidance-backfill:1",
                                         "decpick:eq-guidance-backfill:2", "decother:eq-guidance-backfill",
                                         "decdrop:eq-guidance-backfill"]
    assert btns[0][0] == "(a) 最後まで流す"

    msg = af.pick_decision("eq-guidance-backfill:0", 7)
    assert "(a) 最後まで流す" in msg
    item = fixer.load_decisions()["items"]["eq-guidance-backfill"]
    assert item["status"] == "resolved" and item["answer"] == "(a) 最後まで流す"
    out = json.loads(fixer.OUTCOMES.read_text(encoding="utf-8").splitlines()[-1])
    assert out["answer"] == "(a) 最後まで流す" and out["status"] == "resolved"
    md = fixer.render_decisions_md().read_text(encoding="utf-8")
    assert "（なし）" in md and "最近の決定" in md
    assert "過去分を読みますか。 → **(a) 最後まで流す**" in md
    # the fixer sees it as settled, and the same question does not come back
    assert "最後まで流す" in fixer.recent_decided()["eq-guidance-backfill"]["answer"]
    assert fixer.merge_decisions([q], "eq", "r2", closed=fixer.closed_decisions()) == []
    # a second click changes the answer and says so; a bad index changes nothing
    assert "変更" in af.close_decision("eq-guidance-backfill", "resolved", 7, answer="2027 年まで待つ")
    assert "見つかりません" in af.pick_decision("eq-guidance-backfill:9", 7)
    assert fixer.load_decisions()["items"]["eq-guidance-backfill"]["answer"] == "2027 年まで待つ"


def test_an_answer_for_gold_says_what_has_not_been_done(queue):
    """Found 2026-12-25: 「(a) be75 に入れ替える」 was answered with 「閉じました」 alone. Nobody carries an answer out
    but a session at the PC, and the human is away and took it for done."""
    for key, domain in (("g1", "gold"), ("g2", "gold"), ("g3", "gold"), ("e1", "eq")):
        fixer.merge_decisions([{"kind": "decision", "key": key, "question": "入れ替えますか？ (a) はい / (b) いいえ"}],
                              domain, "r1")
    todo = "PC での作業が要るものは、まだ行われていません"
    said = af.pick_decision("g1:0", "app:1")
    assert said.startswith("☑") and "次の回からこの答えに従います" in said and todo in said
    assert todo not in af.close_decision("g2", "dismissed", 7)            # 不要: there is nothing to do
    assert todo not in af.close_decision("g3", "resolved", 7)             # settled without an answer: done already
    assert "GOLD" not in af.pick_decision("e1:0", 7)


def test_question_without_options_keeps_resolved_and_free_text(queue):
    fixer.merge_decisions([{"kind": "decision", "key": "k1", "question": "手数料プランを変えますか？"}], "eq", "r1")
    from botterter.ops.discord_bot import decision_buttons

    assert [c for _l, c, _s in decision_buttons("k1")] == ["decdone:k1", "decother:k1", "decdrop:k1"]
    af.close_decision("k1", "dismissed", 7)
    md = fixer.render_decisions_md().read_text(encoding="utf-8")
    assert "→ **不要（対応しない）**" in md


def test_old_question_with_inline_options_gets_buttons(queue):
    fixer.merge_decisions([{"kind": "decision", "key": "k2", "question": "どれ？ (a) x / (b) y"}], "fx", "r1")
    from botterter.ops.discord_bot import decision_buttons

    assert [lab for lab, _c, _s in decision_buttons("k2")][:2] == ["(a) x", "(b) y"]
    md = fixer.render_decisions_md().read_text(encoding="utf-8")
    assert "- **`k2`** [fx] どれ？（" in md and "  - (a) x" in md
