"""The Japanese backtest and gate posts with charts (ops/gold_report.py, human request 2026-12-24)."""
from __future__ import annotations

import asyncio
import json
import os
import time
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import pytest

from botterter.fx.gold import gate as G
from botterter.fx.gold.registry import GoldRegistry
from botterter.ops import gold_report as R

from gold_helpers import make_root, synthetic_trades, write_outputs

F, TO = date(2025, 1, 2), date(2025, 7, 1)
PNG = b"\x89PNG"


@pytest.fixture
def root(tmp_path):
    return make_root(tmp_path)


def _run(root: Path, reg: GoldRegistry, run_id: str, kind: str, trades, params: dict, job_id=None) -> int:
    d = root / "state" / "fx" / "gold" / "runs" / run_id
    d.mkdir(parents=True)
    write_outputs(root / "common", run_id, "v1", root, trades, F, TO)
    next((root / "common").rglob(f"{run_id}.csv")).replace(d / f"{run_id}.csv")
    return reg.record_run({"run_id": run_id, "kind": kind, "name": "gold_a", "version": "v1", "params_json": params,
                           "from_date": F.isoformat(), "to_date": TO.isoformat(), "job_id": job_id, "status": "done",
                           "trades": len(trades), "net": float(trades["net"].sum()),
                           "net_r": float(trades["r"].sum()), "quality": 1.0, "result_json": {"symbol": "GOLD#"}})


def _gate(root: Path, reg: GoldRegistry) -> int:
    from botterter.fx.gold.tester import RunResult

    grid, results = [{"x": 1.0}, {"x": 2.0}], []
    for i, p in enumerate(grid):
        t = synthetic_trades(F, TO, 0.3, seed=i)
        _run(root, reg, f"g-{i}", "gate", t, p, job_id=7)
        results.append(RunResult(None, "done", trades=t, quality=1.0))
    g = {"holdout_days": 45, "tester": {"deposit": 300000},
         "gate": {"wfo_folds": 6, "min_tick_quality": 0.95, "min_positive_folds": 4, "min_trades_oos": 50,
                  "min_dsr": 0.5, "holdout_min_trades": 20, "slow_holdout_min_trades": 15, "recent_folds": 2,
                  "required": ["recent_windows", "recent_costs_stressed"]}}
    ok, checks, s = G.evaluate(results, grid, g, 0, F, TO)
    s["segments"] = []
    cur = reg.db.execute("insert into gate_results (job_id, name, version, passed, checks_json, summary_json) values "
                         "(7, 'gold_a', 'v1', ?, ?, ?)", (int(ok), json.dumps(checks, default=str),
                                                          json.dumps(s, default=float)))
    reg.db.commit()
    return int(cur.lastrowid)


def test_a_backtest_and_a_gate_post_carry_a_chart_and_japanese_details(root):
    pytest.importorskip("matplotlib")
    from botterter.ops.gold_watch import GoldWatch

    events: asyncio.Queue = asyncio.Queue()
    GoldRegistry(root=root).close()
    w = GoldWatch(SimpleNamespace(), events, root=root)
    with GoldRegistry(root=root) as reg:
        _run(root, reg, "t-1", "test", synthetic_trades(F, TO, 0.2), {"x": 1.0})
        _gate(root, reg)

    async def go():
        await w.check_tests()
        await w.check_gate()
    asyncio.run(go())
    bt, gate = events.get_nowait(), events.get_nowait()
    assert bt["kind"] == "backtest" and gate["kind"] == "gate"
    for e in (bt, gate):
        assert Path(e["image"]).read_bytes().startswith(PNG)
        # the gate chart shows the holdout: only under state/, which research runs cannot read
        assert (root / "state" / "fx" / "gold") in Path(e["image"]).parents
        details = Path(e["file"]).read_text(encoding="utf-8")
        assert "| 月 | 取引 |" in details and "| 向き | 取引 |" in details
        assert "\n| 買い | " in details and "\n| 売り | " in details
    assert "**プラス" in bt["text"] and "合否を決める項目" in gate["text"]
    assert "直近 2 区間（スプレッド 2 倍）: +" in gate["text"] and "基準 95% 以上" in gate["text"]


def test_a_post_goes_out_without_a_chart_when_it_cannot_be_made(root, monkeypatch):
    from botterter.ops import gold_watch

    monkeypatch.setattr(gold_watch, "render_child", lambda *a: {})
    events: asyncio.Queue = asyncio.Queue()
    GoldRegistry(root=root).close()
    w = gold_watch.GoldWatch(SimpleNamespace(), events, root=root)
    with GoldRegistry(root=root) as reg:
        _run(root, reg, "t-1", "test", synthetic_trades(F, TO, 0.2), {"x": 1.0})
    asyncio.run(w.check_tests())
    ev = events.get_nowait()
    assert "gold_a" in ev["text"] and "image" not in ev


def test_no_chart_in_a_research_session(root, monkeypatch, capsys):
    from botterter.data import query

    monkeypatch.setattr(query, "research_cutoff_ms", lambda: 1)
    assert R.main(["gate", "1", "--root", str(root)]) == 2
    assert capsys.readouterr().out == ""


def test_the_post_sends_the_chart_before_the_details(tmp_path):
    from botterter.ops.discord_bot import OpsBot

    png, md = tmp_path / "a.png", tmp_path / "a.md"
    png.write_bytes(PNG)
    md.write_text("x", encoding="utf-8")
    sent = []

    class Channel:
        async def send(self, text, **kw):
            sent.append((text, [f.filename for f in kw["files"] or []]))

    bot = SimpleNamespace(ch_ids={"gold_gate": 1}, get_channel=lambda i: Channel())
    asyncio.run(OpsBot.post(bot, "gold_gate", "本文", file=md, image=png))
    asyncio.run(OpsBot.post(bot, "gold_gate", "本文"))
    assert sent == [("本文", ["a.png", "a.md"]), ("本文", [])]


def test_old_gates_without_r_figures_and_known_failures_read_well():
    s = {"recent_folds": 2, "recent_net": 100.0, "recent_trades": 9}
    assert R.check_text("recent_windows", "", s) == "直近 2 区間: +100 円・9 回"
    assert "書き出しませんでした" in R.message_ja("the framework wrote no summary (x). Not counted as a test")
    assert R.message_ja("'x' - undeclared identifier") == "'x' - undeclared identifier"
    assert R.check_text("tester", "point 0: the framework wrote no summary (x)", {}).startswith("テスターの実行: EA が結果を")


def test_each_post_says_what_the_module_does_under_its_name(root):
    from botterter.fx.gold.summaries import summary_line
    from gold_helpers import write_module

    f = root / "strategies" / "gold" / "summaries_ja.yaml"
    f.write_text('gold_a: "M5：節目を抜けた方向へ入る"\n', encoding="utf-8")
    test = {"name": "gold_a", "version": "v1", "result_json": None, "research_run": None, "from_date": "a", "to_date": "b",
            "params_json": None, "status": "done", "trades": 1, "net": 1.0, "net_r": 1.0, "quality": None}
    gate = {"name": "gold_a", "version": "v1", "passed": 0, "summary_json": None, "checks_json": None}
    for text in (R.test_text(test, root), R.gate_text(gate, root)):
        assert "`gold_a`\n📝 M5：節目を抜けた方向へ入る\n" in text
    write_module(root, "gold_b")                             # no line yet: what the header says
    assert summary_line("gold_b", root) == "📝 M5：順張り（概要は未記入）"
    f.write_text("a: [", encoding="utf-8")                   # a broken file does not stop a post
    assert summary_line("gold_a", root) == "📝 （概要は未記入）"


@pytest.mark.parametrize("text, want", [
    (None, {}), ("gold_a: [", {}), ("- gold_a", {}), ("gold_b: x", {}), ("gold_a:", {}), ("gold_a: ' 一言だけ '", {"why": "一言だけ"}),
    ("gold_a: {why: ' なぜ ', entry: 2, exit: '', note: x}", {"why": "なぜ", "entry": "2"}),
    ("gold_a: {weak: 弱点, exit: 決済, entry: 入る, why: なぜ}", {"why": "なぜ", "entry": "入る", "exit": "決済", "weak": "弱点"}),
])
def test_the_japanese_explanation_of_a_module(root, text, want):
    """Written by an AI by hand: what is not there or not as it should be must not stop the page."""
    from botterter.fx.gold.summaries import written_details

    if text is not None:
        (root / "strategies" / "gold" / "details_ja.yaml").write_text(text, encoding="utf-8")
    assert list(written_details("gold_a", root).items()) == list(want.items())


def test_the_texts_are_parsed_again_only_when_the_file_changed(root, monkeypatch, caplog):
    """A page of the app asks for every module's line, and the files grow with each research run."""
    from concurrent.futures import ThreadPoolExecutor

    from botterter.fx.gold import summaries as S

    f, parsed, real = root / "strategies" / "gold" / "summaries_ja.yaml", [], S.yaml.safe_load
    monkeypatch.setattr(S.yaml, "safe_load", lambda text: parsed.append(text) or real(text))
    f.write_text("gold_a: 一つ目\ngold_b: 二つ目\n", encoding="utf-8")
    with ThreadPoolExecutor(4) as pool:                      # the pages are made in threads
        got = list(pool.map(lambda i: S.written_summary("gold_a" if i % 2 else "gold_b", root), range(80)))
    assert got == ["二つ目", "一つ目"] * 40 and len(parsed) <= 4
    before = len(parsed)
    assert S.written_details("gold_a", root) == {} and S.written_summary("gold_a", root) and len(parsed) == before
    old = f.stat()
    f.write_text("gold_a: 三つ目\ngold_b: 二つ目\n", encoding="utf-8")         # as long as before
    os.utime(f, ns=(old.st_atime_ns, old.st_mtime_ns + 1_000_000))
    assert S.written_summary("gold_a", root) == "三つ目" and len(parsed) == before + 1
    f.write_text("a: [", encoding="utf-8")
    assert [S.written_summary("gold_a", root) for _ in range(5)] == [None] * 5
    assert len(parsed) == before + 2 and caplog.text.count("cannot be read") == 1                    # nor the log
    f.unlink()
    assert S.written_summary("gold_a", root) is None


@pytest.mark.parametrize("summary, tier, needs", [
    ({"oos_net": 900.0, "oos_r": 9.0, "dsr": 0.7, "positive_folds": 5}, "強い合格", "10 営業日・決済 20 回以上"),
    ({"oos_net": 900.0, "oos_r": 9.0, "dsr": 0.3, "positive_folds": 5}, "標準", "20 営業日・決済 30 回以上"),
    ({"oos_net": -900.0, "oos_r": -9.0, "dsr": 0.01, "positive_folds": 2}, "弱い合格", "40 営業日・決済 60 回以上"),
    ({"oos_net": 900.0, "oos_r": 9.0, "dsr": 0.1, "positive_folds": 5, "slow": True}, "弱い合格", "60 営業日・決済 18 回以上"),
])
def test_a_gate_pass_says_its_evidence_tier(root, monkeypatch, summary, tier, needs):
    from botterter.fx.gold import settings

    fw = {**settings._DEFAULTS["forward"]}
    monkeypatch.setattr(settings, "load_gold_settings", lambda cfg=None, root=None: {"forward": fw})
    r = {"name": "gold_a", "version": "v1", "passed": 1, "summary_json": json.dumps(summary), "checks_json": None}
    text = R.gate_text(r, root)
    assert text.startswith(f"✅ **GOLD ゲート 合格（{tier}）** `gold_a`\n") and needs in text
    failed = R.gate_text({**r, "passed": 0}, root)
    assert failed.startswith("❌ **GOLD ゲート 不合格** `gold_a`\n") and tier not in failed and "本番候補まで" not in failed


def test_the_texts_behind_a_post_are_kept_as_long_as_the_post(tmp_path):
    for name, days in (("a.md", 100), ("b.md", 366), ("a.png", 15), ("b.png", 13)):
        (f := tmp_path / name).write_text("x")
        os.utime(f, (time.time() - days * 86400,) * 2)
    R.prune(tmp_path)
    assert sorted(f.name for f in tmp_path.iterdir()) == ["a.md", "b.png"]


def test_a_gate_pass_is_told_without_a_tier_when_the_settings_cannot_be_read(root, monkeypatch):
    from botterter.fx.gold import settings

    def broken(cfg=None, root=None):
        raise ValueError("fx.yaml")
    monkeypatch.setattr(settings, "load_gold_settings", broken)
    text = R.gate_text({"name": "gold_a", "version": "v1", "passed": 1, "summary_json": "{}", "checks_json": None}, root)
    assert text.startswith("✅ **GOLD ゲート 合格** `gold_a`\n") and "本番候補まで" not in text
