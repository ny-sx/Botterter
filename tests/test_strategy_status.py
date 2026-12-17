"""Strategy status after each research run (human request 2026-12-16): one Japanese message per domain, posted to
that domain's strategy channel; rejected strategies are left out; equity never reaches an HL channel."""
import asyncio
import json
import time
from pathlib import Path
from types import SimpleNamespace

from botterter.agent import strategy_status as SS
from botterter.ops.discord_bot import route
from botterter.ops.equity_watch import EquityWatch


def test_strategy_reports_route_to_each_domain_channel():
    ids = {"alerts": 1, "approvals": 2, "daily": 3, "trade": 4, "equity": 5, "strategy": 6, "eq_strategy": 7}
    assert route({"kind": "strategy", "text": "x"}, ids) == "strategy"
    assert route({"kind": "strategy", "text": "x", "domain": "moomoo"}, ids) == "eq_strategy"
    assert route({"kind": "daily", "text": "x", "domain": "moomoo"}, ids) == "equity"
    no_eq = {k: v for k, v in ids.items() if k != "eq_strategy"}      # equity falls back to the equity channel
    assert route({"kind": "strategy", "text": "x", "domain": "moomoo"}, no_eq) == "equity"


def test_hl_status_lists_live_paper_events_and_held(tmp_path: Path):
    st = tmp_path / "state"
    (st / "discovery").mkdir(parents=True)
    (st / "paper_summary.json").write_text(json.dumps({"strategies": [
        {"strategy": "pinned_x", "return": -0.013, "max_drawdown": -0.018, "days": 4, "rebalances": 3}]}), "utf-8")
    (st / "event_paper_summary.json").write_text(json.dumps({"bots": {
        "twap_fade_60m": {"closed": 36, "cost_ratio": 0.84, "ledger": "not promoted", "live_ready": False}}}), "utf-8")
    from botterter.pipeline.registry import Registry

    reg = Registry(st / "registry.sqlite")
    now = time.time()
    for name, status in (("good_one", "paper"), ("dead_one", "rejected"), ("pilot_one", "live_small")):
        reg.db.execute("insert into strategies (name, family, path, status, params_json, created, updated, "
                       "last_report) values (?,?,?,?,?,?,?,?)", (name, "other", f"strategies/{name}.py", status,
                                                                 "{}", now, now, None))
    reg.db.commit()
    (st / "quote_sim").mkdir()
    (st / "quote_sim" / "summary.json").write_text(json.dumps({"coin_days": 42, "cells": 9, "forward_cells": 6,
        "leads": [{"cell": "*new", "policy": "level2", "forward_days": 15, "e": 31.4, "orders_per_usd": 1.7},
                  {"cell": "ETH", "policy": "touch", "forward_days": 20, "e": 25.0, "orders_per_usd": 0.4}]}), "utf-8")
    s = SimpleNamespace(get=lambda k, d=None: {
        "paper.human_paper_only": {"pinned_x": {"regate_on": "2027-01-15", "stop_drawdown": 0.143}},
        "discovery.watch": {"some_watch": 10080}}.get(k, d))
    held = SimpleNamespace(name="h1", status="held", horizon=10080, side="follow", e=132.0,
                           reasons=["held by human until 2027-06-30: why"])
    dead = SimpleNamespace(name="b1", status="blocked", horizon=60, side="fade", e=9.0, reasons=[])
    low = SimpleNamespace(name="l1", status="ineligible", horizon=60, side="fade", e=1.0, reasons=[])
    text = "\n".join(SS.hl_lines(tmp_path, s, queue_items=[held, dead, low]))
    assert "`pilot_one`：パイロット" in text and "`good_one`：ゲート合格" in text
    assert "dead_one" not in text and "b1" not in text             # rejected / blocked are finally dropped
    assert "人間の特例" in text and "再ゲート 2027-01-15" in text and "−14.3% で停止" in text
    assert "`twap_fade_60m`：完了 36件、コスト比 0.84" in text
    assert "`h1`：保留（7日 順張り、探索 e 132、期限 2027-06-30）" in text
    assert "基準未達 1件" in text and "`some_watch`（7日）" in text
    assert "計測したコイン×日：42、セル 9（前向きの日があるもの 6）、リード 2件" in text
    assert "リード `*new` × `level2`：前向き 15日、e 31.4、取引$1あたりの注文 1.70回（1超：HLの注文回数の枠が足りない）" in text
    assert "リード `ETH` × `touch`：前向き 20日、e 25、取引$1あたりの注文 0.40回（人間が段階2の設計を判断）" in text


def test_equity_watch_posts_status_after_the_daily_report(tmp_path: Path):
    st = tmp_path / "state"
    st.mkdir()
    started = time.time() - 600
    run = {"run_id": "r1", "started": started, "finished": time.time(), "strategies": [], "warnings": []}
    p = SS.status_path(started, "eq", tmp_path)
    p.parent.mkdir(parents=True)
    p.write_text("📋 株の戦略の現状", encoding="utf-8")
    q: asyncio.Queue = asyncio.Queue()
    w = EquityWatch(SimpleNamespace(data_dir=tmp_path / "data", get=lambda k, d=None: d), q, root=tmp_path)
    (st / "eq_agent_runs.jsonl").write_text(json.dumps(run) + "\n", encoding="utf-8")
    asyncio.run(w.check_agent_runs())
    evs = [q.get_nowait() for _ in range(q.qsize())]
    assert [e["kind"] for e in evs] == ["daily", "strategy"]
    assert all(e["domain"] == "moomoo" for e in evs) and evs[1]["text"] == "📋 株の戦略の現状"


def test_research_writes_status_before_the_run_log():
    src = (Path(__file__).resolve().parents[1] / "src" / "botterter" / "agent" / "research.py").read_text("utf-8")
    assert src.index("write_status(domain, rec.started)") < src.index('open(dc["runs_log"], "a"')
