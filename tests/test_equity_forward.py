"""Forward watch of short-term edges, the lead lane, split repair and discovery posts (equity, 2026-12-15)."""
import asyncio
import json
import time
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from botterter.equity import features as FT
from botterter.equity import forward as FW
from botterter.equity import leads as LD
from botterter.equity import sweep as SW
from botterter.equity.data import FIELDS, EqMarketData
from botterter.pipeline.registry import Registry


def _md(n=700, k=60, start_edge=None, signal=0.0, seed=3):
    rng = np.random.default_rng(seed)
    idx = pd.date_range("2022-01-03", periods=n, freq="B", tz="UTC")
    cols = [f"US.S{i:02d}" for i in range(k)] + ["US.SPY"]
    z = rng.normal(0, 1, (n, len(cols)))
    r = rng.normal(0, 0.012, (n, len(cols)))
    if start_edge is not None:
        r[start_edge + 2:] += signal * z[start_edge:-2]          # close point: fill t+1 -> t+2 follows z[t]
    close = pd.DataFrame(100 * np.exp(np.cumsum(r, axis=0)), index=idx, columns=cols)
    panel = {c: close.copy() for c in FIELDS}
    panel["dollar_volume"] = close * 0 + 1e9
    md = EqMarketData(panel)
    return md, pd.DataFrame(z, index=idx, columns=cols)


MCFG = {"costs": {"commission_bps": 0, "spread_tiers_bps": [[0, 0]]}, "gate": {"min_day_dollar_volume": 1e6},
        "forward": {"horizons": [1], "false_alarms_per_year": 0.05, "auto_paper": True, "max_active_leads": 3}}


def _row(feature, q=0.5, sd=60.0, target="close_1d", direction="high"):
    return {"kind": "single", "feature": feature, "target": target, "h": 1, "point": "close", "q": q,
            "direction": direction, "net_sd_bps": sd}


def test_register_weights_and_threshold_budget():
    st = {}
    n = FW.register(st, [_row("a", q=0.01), _row("b", q=0.5), {**_row("c", target="rt_close_open"), "exit": "open"},
                         {**_row("d"), "h": 21}], "2026-01-05", {"horizons": [1, 5]})
    assert n == 6 and st["tests"]["c|rt_close_open|high"]["exit"] == "open" and st["tests"]["a|close_1d|high"]["w"] == 20 and st["tests"]["a|close_1d|low"]["w"] == 1
    W = sum(t["w"] for t in st["tests"].values())
    total = sum(252 / FW.threshold(t, W, 2.0) for t in st["tests"].values())
    assert total == pytest.approx(2.0)                      # false alarms per year across all tests = the budget
    assert FW.register(st, [_row("a", q=0.01)], "2026-02-01", {"horizons": [1]}) == 0      # start kept


def test_shiryaev_roberts_quiet_on_noise_and_fast_on_an_edge():
    rng = np.random.default_rng(0)
    noise = FW.sr_path(rng.normal(-0.05, 1, 2000))
    assert noise.max() < 2000
    edge = FW.sr_path(np.r_[rng.normal(-0.05, 1, 300), rng.normal(0.6, 1, 120)])
    assert edge[-1] > 1e4 and edge[299] < 200


def test_forward_run_alarms_only_after_an_edge_starts_and_papers_a_lead(tmp_path):
    md, z = _md(start_edge=450, signal=0.006)
    FT.FEATURES["_z"] = ("tech", "test", lambda x: z.reindex(index=x.md.index, columns=x.md.symbols), None)
    try:
        reg = Registry(tmp_path / "reg.sqlite")
        import botterter.equity.gate as G
        orig = G.registry
        G.registry = lambda root=None: reg
        sp, ev = tmp_path / "fw.json", tmp_path / "ev.jsonl"
        when = datetime(2023, 9, 1, tzinfo=timezone.utc)                 # registered before the edge (row ~433)
        r0 = FW.run(MCFG, [_row("_z")], root=tmp_path, md=md.truncated(pd.Timestamp("2023-09-01", tz="UTC")),
                    now=when, state_path=sp, events_path=ev)
        assert r0["watched"] == 2 and r0["alarms"] == 0
        quiet = md.truncated(md.index[449])
        assert FW.run(MCFG, None, root=tmp_path, md=quiet, now=when, state_path=sp, events_path=ev)["alarms"] == 0
        r = FW.run(MCFG, None, root=tmp_path, md=md, now=datetime(2024, 9, 2, tzinfo=timezone.utc),
                   state_path=sp, events_path=ev)
        G.registry = orig
    finally:
        del FT.FEATURES["_z"]
    assert r["alarms"] == 1 and r["papered"] == ["lead__z_close_1d_high"]
    row = reg.get("lead__z_close_1d_high")
    assert row["status"] == "paper" and row["family"] == "eq_lead"
    src = (tmp_path / "strategies" / "eq" / "lead__z_close_1d_high.py").read_text(encoding="utf-8")
    assert 'FEATURE = "_z"' in src and "DIRECTION = 1.0" in src
    evs = [json.loads(x) for x in ev.read_text(encoding="utf-8").splitlines()]
    assert evs[-1]["kind"] == "eq_lead" and "paper" in evs[-1]["text"]
    assert "lead" in (tmp_path / "reports" / "eq_leads.md").read_text(encoding="utf-8")


def test_lead_strategy_book_and_causality():
    from botterter.backtest.gate import check_causality

    md, z = _md(n=200)

    class L(LD.LeadStrategy):
        NAME = "l"
        FEATURE = "ret_5"
        HORIZON = 5
        DIRECTION = -1.0

    w = L().weights(md)
    assert w.abs().sum(axis=1).max() == pytest.approx(1.0)
    assert ((w > 0).sum(axis=1).max(), (w < 0).sum(axis=1).max()) == (5, 5)
    ok, msg = check_causality(L(), md, w, n_checks=3)
    assert ok, msg


def test_round_trip_targets_pay_both_sides_every_period():
    rng = np.random.default_rng(1)
    f = rng.normal(size=(60, 50))
    y = f * 0.001
    c = np.full((60, 50), 10.0)
    idx = pd.date_range("2024-01-01", periods=60, freq="B")
    carry = SW.quintile_book(f, y, c, 1, 1.0, idx, 0.0)
    rt = SW.quintile_book(f, y, c, 1, 1.0, idx, 0.0, round_trip=True)
    assert rt["gross_bps"] == pytest.approx(carry["gross_bps"])
    assert rt["gross_bps"] - rt["net_bps"] == pytest.approx(20.0)            # 2 x (0.5 + 0.5) x 10 bps


def test_sweep_summary_lists_new_candidates():
    rows = [{"kind": "single", "feature": "a", "direction": "high", "target": "close_5d", "q": 0.001, "net_bps": 9.0,
             "net_t": 3.0, "years_same_sign": 0.9},
            {"kind": "single", "feature": "b", "direction": "low", "target": "pre_1d", "q": 0.001, "net_bps": 5.0,
             "net_t": 2.5, "years_same_sign": 0.8}]
    res = {"rows": rows, "tests": 2, "window": ["2015-01-02", "2025-12-12"]}
    txt = SW.summary_text(res, {SW._key(rows[0])})
    assert "候補 2 件（新規 1 件）" in txt and "b（低）" in txt and "a（高）" not in txt


# ---- runtime: lead slots, lead rule, split repair --------------------------------------------------------------------
from test_equity_trading import FakeBroker, QUOTES, _drain, _reg, _rt, _sig, _ts, limits  # noqa: E402


def _lead_reg(tmp_path, names_status):
    reg = _reg(tmp_path, [])
    for name, fam, st in names_status:
        reg.db.execute("insert into strategies (name, family, path, status, params_json, created, updated, "
                       "last_report) values (?,?,?,?,?,?,?,?)", (name, fam, f"strategies/eq/{name}.py", st, "{}", 0,
                                                                 time.time(), ""))
    reg.db.commit()
    return reg


def test_leads_have_their_own_slots(tmp_path):
    reg = _lead_reg(tmp_path, [("g1", "eq_other", "paper"), ("l1", "eq_lead", "paper"), ("l2", "eq_lead", "paper")])
    rt, q = _rt(tmp_path, reg, limits(rt={"max_strategies": 1, "max_paper_leads": 1}), {}, lambda: 0)
    run = rt.running(rt.limits())
    assert [r["name"] for r in run["SIMULATE"]] == ["g1", "l1"]
    assert ("l2", "max_paper_leads 1 reached") in run["_blocked"]


def test_lead_rule_paper_e_and_retirement(tmp_path):
    reg = _lead_reg(tmp_path, [("l1", "eq_lead", "paper"), ("l2", "eq_lead", "paper")])
    lim = limits(rt={"lead_min_days": 20, "lead_min_e": 20, "lead_max_paper_days": 30})
    rt, q = _rt(tmp_path, reg, lim, {}, lambda: 0)
    led = rt.ledger("SIMULATE")
    rng = np.random.default_rng(4)
    days = pd.bdate_range("2026-01-01", periods=40).strftime("%Y-%m-%d")
    pnl1 = pnl2 = 0.0
    for d in days:
        pnl1 += 1000 * (0.006 + rng.normal(0, 0.004))           # strong, steady
        pnl2 += 1000 * rng.normal(0, 0.004)                      # nothing
        led.record_day("l1", d, 1000 + pnl1, pnl1, 500, 1000, True)
        led.record_day("l2", d, 1000 + pnl2, pnl2, 500, 1000, True)
    ok, why = rt.paper_verdict("l1", lim)
    assert ok, why
    assert not rt.paper_verdict("l2", lim)[0]
    run = rt.running(lim)
    reqs = rt.approval_requests(run["SIMULATE"], run["REAL"], lim)
    texts = "\n".join(r["text"] for r in reqs)
    assert "lead_live_enabled が 0" in texts and all(r["kind"] == "daily" for r in reqs)
    assert reg.get("l2")["status"] == "retired" and "基準に届かず" in texts
    lim2 = limits(rt={"lead_min_days": 20, "lead_min_e": 20, "lead_live_enabled": 1})
    rt.state["asked"] = {}
    reg.db.execute("update strategies set status = 'paper' where name = 'l2'")
    reg.db.commit()
    reqs = rt.approval_requests([r for r in rt.running(lim2)["SIMULATE"] if r["name"] == "l1"], [], lim2)
    assert reqs[0]["kind"] == "eq_approval" and reqs[0]["strategy"] == "l1"


def test_split_repair_scales_the_ledger(tmp_path):
    reg = _reg(tmp_path, [("s2", "live", "strategies/eq/s2.py"), ("s3", "live", "strategies/eq/s3.py")])
    from botterter.ops import protected as P
    _sig(tmp_path / "sig", "s2", "2026-01-02", {"US.A": 0.3})
    _sig(tmp_path / "sig", "s3", "2026-01-02", {"US.A": 0.2})
    P.record_approval("eq:s2", "eq_full", 1, "h1", {}, tmp_path / "appr.jsonl")
    P.record_approval("eq:s3", "eq_full", 1, "h1", {}, tmp_path / "appr.jsonl")
    real = FakeBroker("REAL", positions={"US.A": 15})          # 2:1 split of 5 + 3 = 8 shares -> 16, 1 cashed out
    rt, q = _rt(tmp_path, reg, limits(trading_enabled=True, trd_env="REAL"), {"REAL": real},
                lambda: _ts("2026-01-05", 15, 46), split_fn=lambda c: 2.0 if c == "US.A" else None)
    led = rt.ledger("REAL")
    for s, n in (("s2", 5), ("s3", 3)):
        led.db.execute("insert into fills (ts, strategy, code, qty, px, fee, order_id, exec_day) values "
                       "(0, ?, 'US.A', ?, 100, 0, 'x', '2026-01-02')", (s, n))
    led.db.commit()
    asyncio.run(rt.tick())
    text = "\n".join(e["text"] for e in _drain(q))
    assert "株式分割（x2）" in text and "一致しません" not in text
    adj = led.db.execute("select strategy, qty from fills where order_id like 'adjust:split%' order by strategy").fetchall()
    assert [(r[0], r[1]) for r in adj] == [("s2", 4.0), ("s3", 3.0)]     # 5 -> 10 - 1 (cash in lieu), 3 -> 6
    rt2, q2 = _rt(tmp_path, reg, limits(trading_enabled=True, trd_env="REAL"), {"REAL": FakeBroker("REAL", positions={"US.B": 7})},
                  lambda: _ts("2026-01-06", 12, 46), split_fn=lambda c: None)
    rt2.state["executed"] = {}
    asyncio.run(rt2.tick())
    assert "一致しません" in "\n".join(e["text"] for e in _drain(q2))     # no split: still halts


def test_discovery_events_reach_the_equity_channel(tmp_path):
    from botterter.ops.equity_watch import EquityWatch

    (tmp_path / "state").mkdir()
    q: asyncio.Queue = asyncio.Queue()
    w = EquityWatch(SimpleNamespace(data_dir=tmp_path), q, root=tmp_path)
    FW.event("eq_sweep", "🔬 test summary", tmp_path / "state" / "eq_discovery.jsonl")
    asyncio.run(w.check_discovery())
    ev = q.get_nowait()
    assert ev["domain"] == "moomoo" and "test summary" in ev["text"]
    asyncio.run(w.check_discovery())
    assert q.empty()


# ---- session holding (EXIT) ------------------------------------------------------------------------------------------
def test_round_trip_prices_are_reachable_fills():
    md, _ = _md(n=10)
    o, c = md.open, md.close
    e, x = md.round_trip("close", "open")                 # decided at close t: buy close t+1, sell open t+2
    assert e.iloc[2].equals(c.iloc[3]) and x.iloc[2].equals(o.iloc[4])
    e, x = md.round_trip("open", "close")                 # buy open t+1, sell close t+1
    assert e.iloc[2].equals(o.iloc[3]) and x.iloc[2].equals(c.iloc[3])
    with pytest.raises(ValueError):
        md.for_execution("close", "close")


def test_session_backtest_pays_both_sides_and_gate_runs_it(tmp_path):
    from botterter.equity import costs as C
    from botterter.equity.gate import dev_check, market_returns
    from botterter.strategy import Strategy

    md, _ = _md(n=300)

    class Night(Strategy):
        NAME = "night"
        FAMILY = "eq_other"
        TIMEFRAME = "1d"
        EXECUTION = "close"
        EXIT = "open"
        PARAM_GRID: dict = {}

        def weights(self, md):
            w = pd.DataFrame(0.0, index=md.index, columns=md.symbols)
            w["US.S00"] = 0.5
            w["US.S01"] = -0.5
            return w

    m = md.for_execution("close", "open")
    cm = C.build_cost_model(m, {"commission_bps": 10, "spread_tiers_bps": [[0, 0]]}, {})
    w = Night().weights(m)
    r = C.run_equity_backtest(w, m, cm, 0.0)
    e, x = m.round_trip()
    want = 0.5 * (x["US.S00"] / e["US.S00"] - 1) - 0.5 * (x["US.S01"] / e["US.S01"] - 1) - 2 * 1.0 * 10 / 1e4
    ok = want.notna()
    assert np.allclose(r.pnl[ok], want[ok])
    assert len(r.trades) == 2 * int(ok.sum()) and (r.turnover[ok] == 2.0).all()
    mk = market_returns(m, "US.SPY")
    assert np.allclose(mk[ok], (x["US.SPY"] / e["US.SPY"] - 1)[ok])


def test_screen_hypothesis_with_exit(tmp_path):
    from types import ModuleType

    from botterter.equity import screen as S

    md, z = _md(n=400, start_edge=0, signal=0.0)
    mod = ModuleType("h")
    mod.KIND, mod.NAME, mod.EXECUTION, mod.EXIT = "cross", "h", "close", "open"
    mod.CONFIRM = {"horizon_days": 1, "side": "follow"}
    mod.MECHANISM = {k: "x" for k in S.MECHANISM_KEYS}
    mod.scores = lambda m: z.reindex(index=m.index, columns=m.symbols)
    mod.HORIZONS = [1, 5]
    with pytest.raises(ValueError, match="HORIZONS"):
        S.validate(mod, {"horizons_days": [1, 5, 21]})
    mod.HORIZONS = [1]
    assert S.validate(mod, {"horizons_days": [1, 5, 21]}) == [1]
    m = S.at_point(mod, md)
    b = S.measure_cross(mod, m, 1, {"costs": {"commission_bps": 10, "spread_tiers_bps": [[0, 0]]}})
    brw = 0.5 * 0.015 / 360 * 1e4                       # half the book short, one night of borrow
    assert len(b) > 300 and np.isclose(b["follow_cost"].min(), 20.0 + brw)      # 2 x (0.5 + 0.5) x 10 bps every day
    assert np.isclose(b["follow_cost"].max(), 20.0 + 3 * brw)                    # weekend


def test_runtime_closes_session_holding_at_exit(tmp_path):
    reg = _reg(tmp_path, [("night", "paper", "strategies/eq/night.py")])
    sim = FakeBroker("SIMULATE")
    rt, q = _rt(tmp_path, reg, limits(), {"SIMULATE": sim}, lambda: _ts("2026-01-06", 9, 33))
    led = rt.ledger("SIMULATE")
    led.db.execute("insert into fills (ts, strategy, code, qty, px, fee, order_id, exec_day) values "
                   "(0, 'night', 'US.A', 4, 100, 0, 'x', '2026-01-05')")
    led.db.commit()
    sim.pos["US.A"] = 4
    _sig(tmp_path / "sig", "night", "2026-01-05", {"US.A": 0.3})
    p = tmp_path / "sig" / "night.json"
    d = json.loads(p.read_text(encoding="utf-8"))
    d["exit"] = "open"
    p.write_text(json.dumps(d), encoding="utf-8")
    assert rt.exit_of("night") == "open" and rt.point_of("night") == "close"
    asyncio.run(rt.tick())
    assert [(o.code, o.side) for o in sim.orders.values()] == [("US.A", "SELL")]
    assert led.totals().get("US.A", 0) == 0
