"""Buys and sells apart (2026-12-25, after an external review of the GOLD EA lane): in the reports of a test and a gate
and in the question whether a candidate goes live. Shown to weigh; no check, tier or rule uses it."""
from __future__ import annotations

import asyncio
import json
import re
from types import SimpleNamespace

import pandas as pd
import pytest

from botterter.fx.gold import gate as G
from botterter.fx.gold import live as L
from botterter.fx.gold import tester as T
from botterter.fx.gold.mql import load_module
from botterter.fx.gold.registry import GoldRegistry
from botterter.fx.gold.settings import paths
from botterter.ops.gold_watch import GoldWatch

from gold_helpers import FakeLauncher, gold_cfg, make_root, synthetic_trades, write_module
from test_fx_gold_lane import _enter
from test_fx_gold_old_years import SLOW, _result


@pytest.fixture
def root(tmp_path):
    return make_root(tmp_path)


@pytest.fixture
def gated(tmp_path, root):
    """A pass with everything its gate job leaves behind: (settings, module, its chosen point's log, holdout start)."""
    cfg, g = gold_cfg(tmp_path, root, gold=SLOW)
    p = write_module(root)
    tst = T.Tester(cfg, g, root, launcher=FakeLauncher(root, tmp_path / "common", trades_fn=lambda prm, f, t:
                                                       synthetic_trades(f, t, 0.3, per_day=3, seed=int(prm["slow"]))))
    G.run_test(p, None, "2024-01-01", "2024-06-01", cfg, g, root, tester=tst)
    G.request_gate(p, g, root)
    assert "done" in G.run_gate_jobs(cfg, g, root, tester=tst)[0]
    m = load_module(p, root)
    r = _result(root, m)
    s = json.loads(r["summary_json"])
    with GoldRegistry(root=root) as reg:
        run_id = json.loads(reg.job(int(r["job_id"]))["state_json"])["run_ids"][s["chosen"]]
    log = T.read_trades(paths(root).runs / run_id / f"{run_id}.csv")
    return g, m, log, pd.Timestamp(s["holdout_start"])


def _forward_trades(magic: int) -> pd.DataFrame:
    """Two buys and a sell that count, a sell a human closed, a position without a known risk, another module's trade."""
    rows = [(magic, 1, "buy", 1.5, 1000.0), (magic, 2, "buy", -1.0, 1000.0), (magic, 3, "sell", 2.0, 1000.0),
            (magic, 4, "sell", 9.0, 1000.0), (magic, 5, "buy", 7.0, 0.0), (magic + 1, 6, "sell", 5.0, 1000.0)]
    return pd.DataFrame([{"run_id": "fwd-x", "magic": m, "position_id": p, "side": s, "r": r, "net": r * 1000.0,
                          "risk_money": k} for m, p, s, r, k in rows])


def _watch(root, g, monkeypatch, m) -> GoldWatch:
    magic = _enter(root, m, 1.0)
    with GoldRegistry(root=root) as reg:
        reg.forward_event(m.name, m.version, "excluded", {"position": 4, "why": "closed by hand"})
    monkeypatch.setattr(L, "host_trades", lambda g: _forward_trades(magic))
    w = GoldWatch(SimpleNamespace(), asyncio.Queue(), root=root)
    monkeypatch.setattr(w, "_gold_settings", lambda: g)
    return w


def _table(report: str) -> dict[str, tuple[int, float]]:
    """{side: (trades, R)} of the report's by-side table."""
    rows = re.search(r"\| by side \| trades \| net JPY \| R \|\n\|[-:|]+\|\n((?:\|.*\|\n)+)", report).group(1)
    cells = [[x.strip() for x in line.strip("|").split("|")] for line in rows.splitlines()]
    return {c[0]: (int(c[1]), float(c[3])) for c in cells}


def _by_hand(t: pd.DataFrame) -> dict[str, tuple[int, float]]:
    return {s: (int((t["side"] == s).sum()), pytest.approx(t.loc[t["side"] == s, "r"].sum(), abs=0.051))
            for s in ("buy", "sell")}


def test_both_sides_add_up_to_the_whole():
    t = synthetic_trades(pd.Timestamp("2026-01-05").date(), pd.Timestamp("2026-03-02").date(), 0.2, per_day=3)
    st = T.trade_stats(t, 300000)
    assert list(st["by_side"]) == ["buy", "sell"] and st["by_side"]["buy"]["trades"] == 2 * st["by_side"]["sell"]["trades"]
    for total, key in (("trades", "trades"), ("net", "net"), ("net_r", "r")):
        assert sum(v[key] for v in st["by_side"].values()) == pytest.approx(st[total])
    assert T.trade_stats(t.iloc[:0], 300000)["by_side"] == {}


def test_a_gate_report_shows_both_sides_and_research_only_what_came_before_the_holdout(root, gated):
    _g, m, log, h = gated
    research = _table((root / _result(root, m)["report"]).read_text(encoding="utf-8"))
    human = _table(G.full_report_path(m.name, m.version, root).read_text(encoding="utf-8"))
    assert research == _by_hand(log[log["close_time"] < h]) and human == _by_hand(log)
    assert (log["close_time"] >= h).any() and research["buy"][0] < human["buy"][0]


def test_the_question_gives_both_sides_of_the_gate_run_and_of_the_forward(root, gated, monkeypatch):
    g, m, log, h = gated
    w = _watch(root, g, monkeypatch, m)
    asyncio.run(w._forward_event({"name": m.name, "version": m.version, "event": "alarm",
                                  "detail_json": json.dumps({"why": "強い合格"})}))
    text = w.events.get_nowait()["text"]
    seen = log[log["close_time"] < h]
    buy, sell = (seen[seen["side"] == s] for s in ("buy", "sell"))
    assert (f"\n買いと売りの内訳は、ゲートのテスト（最終確認期間の前）が買い {buy['r'].sum():+.1f}R（{len(buy)} 回）・"
            f"売り {sell['r'].sum():+.1f}R（{len(sell)} 回）、フォワードが買い +0.5R（2 回）・売り +2.0R（1 回）です。\n") in text


def test_what_cannot_be_read_is_left_out_of_the_question(root, gated, monkeypatch):
    g, m, _log, _h = gated
    w = _watch(root, g, monkeypatch, m)
    for f in paths(root).runs.glob("*/g*.csv"):
        f.unlink()
    assert w._by_side_text(m.name, m.version) == "\n買いと売りの内訳は、フォワードが買い +0.5R（2 回）・売り +2.0R（1 回）です。"
    monkeypatch.setattr(L, "host_trades", lambda g: pd.DataFrame())
    assert w._by_side_text(m.name, m.version) == ""

    def broken(*a):
        raise OSError("locked")
    monkeypatch.setattr(L, "host_trades", broken)
    assert w._by_side_text(m.name, m.version) == ""
