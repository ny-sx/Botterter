"""Equity trading path (stage 3/4): planning, limits, execution, ledger, signals, runtime, approvals. No OpenD:
a fake broker stands in for moomoo."""
import asyncio
import json
import re
import time
from pathlib import Path
from types import SimpleNamespace

import pandas as pd
import pytest

from botterter.equity import execution as X
from botterter.equity.broker import BrokerError, MoomooBroker, OrderState
from botterter.equity.ledger import EqLedger
from botterter.equity.settings import RUNTIME_DEFAULTS, MoomooLimits, load_moomoo_limits
from botterter.equity.signals import EqSignalError, read
from botterter.ops import eq_discord
from botterter.ops import protected as P
from botterter.ops.eq_runtime import Calendar, EqRuntime
from botterter.pipeline.registry import Registry

ROOT = Path(__file__).resolve().parents[1]


def limits(**kw):
    rt = dict(RUNTIME_DEFAULTS)
    rt.update(kw.pop("rt", {}))
    base = dict(capital_jpy=150_000, trading_enabled=False, trd_env="SIMULATE", order_remark_prefix="botterter",
                allow_short=True, jp_acc_type="JP_TOKUTEI", runtime=rt)
    base.update(kw)
    return MoomooLimits(**base)


RT = limits().rt


class FakeBroker:
    def __init__(self, env="SIMULATE", fill=1.0, positions=None, power=1e9, spower=1e9, lots=None):
        self.env, self.fill, self.pos = env, fill, dict(positions or {})
        self.power, self.spower, self.lots = power, spower, lots
        self.orders: dict[str, OrderState] = {}
        self.placed = []
        self.sessions = []
        self.closed = False

    def place(self, code, side, qty, price, remark, position_id=None, session="RTH"):
        self.sessions.append(session)
        oid = str(len(self.orders) + 1)
        dealt = int(qty * self.fill)
        st = "FILLED_ALL" if dealt == qty else "FILLED_PART"
        self.orders[oid] = OrderState(oid, code, side, qty, price, st, dealt, price, remark)
        self.placed.append((code, side, qty, price, remark, position_id))
        sgn = 1 if side in ("BUY", "BUY_BACK") else -1
        self.pos[code] = self.pos.get(code, 0) + sgn * dealt
        return oid

    def order(self, oid):
        return self.orders[oid]

    def cancel(self, oid):
        o = self.orders[oid]
        o.status = "CANCELLED_PART" if o.dealt_qty else "CANCELLED_ALL"

    def net_positions(self):
        return {k: v for k, v in self.pos.items() if v}

    def positions(self):
        if self.lots is not None:
            return self.lots
        return pd.DataFrame({"code": list(self.pos), "qty": list(self.pos.values()), "position_id": None,
                             "jp_acc_type": None})

    def account_info(self):
        return {"power": self.power, "max_power_short": self.spower, "risk_status": "LEVEL1"}

    def close(self):
        self.closed = True


# ---- limits ------------------------------------------------------------------------------------------------------
def test_runtime_limits_load_and_validate(tmp_path):
    lim = load_moomoo_limits(ROOT)
    assert lim.rt("max_gross") <= 1.0 and lim.trading_enabled is False
    (tmp_path / "config").mkdir()
    f = tmp_path / "config" / "moomoo_risk_limits.yaml"
    f.write_text("capital_jpy: 100000\nruntime:\n  max_gros: 1\n", encoding="utf-8")
    with pytest.raises(ValueError, match="unknown runtime keys"):
        load_moomoo_limits(tmp_path)
    f.write_text("capital_jpy: 100000\nruntime:\n  max_gross: 2\n", encoding="utf-8")
    with pytest.raises(ValueError, match="no leverage"):
        load_moomoo_limits(tmp_path)
    f.write_text("capital_jpy: 100000\njp_acc_type: NISA\n", encoding="utf-8")
    with pytest.raises(ValueError, match="jp_acc_type"):
        load_moomoo_limits(tmp_path)


# ---- planning ----------------------------------------------------------------------------------------------------
def test_plan_crosses_zero_in_two_orders():
    assert X.plan({"A": 5, "B": -3, "C": 2}, {"A": -2, "B": 4, "D": 1}) == [
        ("A", "SELL", 5), ("A", "SELL_SHORT", 2), ("B", "BUY_BACK", 3), ("B", "BUY", 4), ("C", "SELL", 2),
        ("D", "BUY", 1)]
    assert X.plan({"A": -3}, {"A": -5}) == [("A", "SELL_SHORT", 2)]
    assert X.plan({"A": -5}, {"A": -3}) == [("A", "BUY_BACK", 2)]


def test_target_shares_rounding_and_survival():
    w = pd.Series({"A": 0.5, "B": -0.3, "C": 0.01})
    t = X.target_shares(w, 1000, {"A": 100, "B": 30, "C": 5}, RT)
    assert t == {"A": 5, "B": -10}                 # C: 2 shares = 10 USD < min_position_usd
    with pytest.raises(X.SkipDay, match="whole shares"):
        X.target_shares(pd.Series({"A": 0.5, "B": 0.5}), 600, {"A": 400, "B": 700}, RT)
    with pytest.raises(X.SkipDay, match="no price"):
        X.target_shares(pd.Series({"A": 0.5}), 600, {}, RT)


def test_check_limits():
    px = {"A": 100.0, "B": 50.0}
    assert X.check({"A": 3, "B": -4}, [("A", "BUY", 3), ("B", "SELL_SHORT", 4)], px, 1000, RT, True) == []
    bad = X.check({"A": 9}, [("A", "BUY", 9)], px, 1000, RT, True)
    assert any("A:" in b for b in bad)             # 900 > 0.35 x 1000 + one share
    assert any("short" in b for b in X.check({"B": -2}, [("B", "SELL_SHORT", 2)], px, 1000, RT, False))
    assert X.check({}, [], px, 0, RT, True)


def test_legs_prices_and_lot_split():
    q = {"A": {"bid": 99.9, "ask": 100.1, "last": 100}}
    legs = X.legs_for([("A", "BUY", 3)], q, 20)
    assert legs[0].limit == 100.31 and legs[0].mid == 100.0
    lots = pd.DataFrame({"code": ["A", "A", "A"], "qty": [2.0, 3.0, -1.0], "position_id": ["p1", "p2", "s1"],
                         "jp_acc_type": None})
    legs = X.legs_for([("A", "SELL", 4)], q, 20, lots)
    assert [(lg.qty, lg.position_id) for lg in legs] == [(2, "p1"), (2, "p2")]
    assert legs[0].limit == 99.7
    with pytest.raises(X.SkipDay, match="lots"):
        X.legs_for([("A", "BUY_BACK", 2)], q, 20, lots)


# ---- execution + ledger --------------------------------------------------------------------------------------------
def test_execute_records_fills_and_cancels_remainders(tmp_path):
    led = EqLedger(tmp_path / "l.sqlite")
    b = FakeBroker(fill=0.5)
    legs = [X.Leg("A", "BUY", 4, 101.0, 100.0), X.Leg("B", "SELL_SHORT", 2, 49.0, 50.0)]
    t = [1000.0]
    rep = X.execute(b, led, "s1", legs, "2026-01-05", 1000.0, "botterter:s1", {"commission_bps": 13.2},
                    sleep=lambda s: t.__setitem__(0, t[0] + s), now=lambda: t[0])
    assert led.positions("s1") == {"A": 2.0, "B": -1.0}
    assert rep.filled_any and all(o.status.startswith("CANCELLED") for o in b.orders.values())
    assert led.cash_flow("s1") == pytest.approx(-2 * 101 + 49 - (0.01 * 0 + 202 * 0.00132) - 49 * 0.00132)
    assert led.pnl("s1", {"A": 103.0, "B": 48.0}) == pytest.approx(led.cash_flow("s1") + 206 - 48)
    with pytest.raises(ValueError):
        led.pnl("s1", {"A": 103.0})


def test_ledger_day_return_uses_pnl_over_base(tmp_path):
    led = EqLedger(tmp_path / "l.sqlite")
    led.record_day("s", "2026-01-05", 1010, 10, 500, 1000, True)
    led.record_day("s", "2026-01-06", 520, 20, 500, 500, False)     # base halved: not a -48 % day
    assert led.days("s")[1]["ret"] == pytest.approx(10 / 500)


def test_broker_refuses_real_without_permission():
    with pytest.raises(BrokerError, match="not enabled"):
        MoomooBroker("REAL", allow_real=False)


def test_only_broker_module_can_reach_the_trading_api():
    banned = re.compile(r"TradeContext|place_order|modify_order|unlock_trade|cancel_all_order")
    for p in (ROOT / "src" / "botterter").rglob("*.py"):
        if p.name == "broker.py" and p.parent.name == "equity":
            continue
        code = re.sub(r'"""[\s\S]*?"""', "", p.read_text(encoding="utf-8"))
        code = "\n".join(line for line in code.splitlines() if not line.lstrip().startswith("#"))
        assert not banned.search(code), p


# ---- signals -----------------------------------------------------------------------------------------------------
def _sig(d: Path, name: str, asof: str, weights: dict, code_hash="h1", params=None, error=None):
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{name}.json").write_text(json.dumps({"name": name, "asof": asof, "weights": weights,
                                                "code_hash": code_hash, "params": params or {}, "error": error}),
                                    encoding="utf-8")


def test_signal_validation(tmp_path):
    _sig(tmp_path, "s", "2026-01-05", {"US.A": 0.5, "US.B": -0.4})
    s = read("s", "2026-01-05", 1.0, None, tmp_path)
    assert s["weights"].to_dict() == {"US.A": 0.5, "US.B": -0.4}
    for bad, msg in [(("2026-01-02", {"US.A": 0.5}), "need"), (("2026-01-05", {"US.A": 0.7, "US.B": 0.7}), "gross"),
                     (("2026-01-05", {"A": 0.1}), "bad code"), (("2026-01-05", {"US.A": float("nan")}), "range")]:
        _sig(tmp_path, "s", *bad)
        with pytest.raises(EqSignalError, match=msg):
            read("s", "2026-01-05", 1.0, None, tmp_path)
    _sig(tmp_path, "s", "2026-01-05", {}, error="boom")
    with pytest.raises(EqSignalError, match="boom"):
        read("s", "2026-01-05", 1.0, None, tmp_path)


# ---- runtime -----------------------------------------------------------------------------------------------------
def _cal():
    return Calendar(pd.DataFrame({"market": "US", "date": ["2026-01-02", "2026-01-05", "2026-01-06"],
                                  "kind": ["WHOLE", "WHOLE", "MORNING"], "ts": 0}))


def _ts(day, hh, mm=0):
    from datetime import datetime
    from zoneinfo import ZoneInfo

    return datetime.fromisoformat(day).replace(hour=hh, minute=mm, tzinfo=ZoneInfo("America/New_York")).timestamp()


def _strategy_file(root: Path, name: str) -> str:
    d = root / "strategies" / "eq"
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{name}.py").write_text("# strategy\n", encoding="utf-8")
    return f"strategies/eq/{name}.py"


def _reg(tmp_path, rows):
    reg = Registry(tmp_path / "reg.sqlite")
    for name, status, path in rows:
        reg.db.execute("insert into strategies (name, family, path, status, params_json, created, updated, last_report)"
                       " values (?,?,?,?,?,?,?,?)", (name, "eq_other", path, status, "{}", 0, time.time(), ""))
    reg.db.commit()
    return reg


QUOTES = {"US.A": {"bid": 99.9, "ask": 100.1, "last": 100.0}, "US.B": {"bid": 49.9, "ask": 50.1, "last": 50.0}}


def _rt(tmp_path, reg, lim, brokers, clock, **kw):
    q: asyncio.Queue = asyncio.Queue()
    rt = EqRuntime(SimpleNamespace(data_dir=tmp_path), q, broker_factory=lambda env: brokers[env],
                   quotes_fn=lambda codes: {c: QUOTES[c] for c in codes}, reg=reg, limits_fn=lambda: lim,
                   mcfg={"costs": {"commission_bps": 13.2}, "opend": {}}, clock=clock,
                   state_path=tmp_path / "rt.json", paper_ledger=tmp_path / "paper.sqlite",
                   live_ledger=tmp_path / "live.sqlite", sig_dir=tmp_path / "sig",
                   approvals_path=tmp_path / "appr.jsonl", kill=P.KillSwitch(tmp_path / "k.json"),
                   eq_kill=P.KillSwitch(tmp_path / "ek.json"), calendar=_cal(), fx_fn=lambda: 150.0,
                   secrets_fn=dict, sleep=lambda s: None, **kw)
    return rt, q


def _drain(q):
    out = []
    while not q.empty():
        out.append(q.get_nowait())
    return out


def test_paper_day_executes_on_simulate_and_snapshots(tmp_path):
    reg = _reg(tmp_path, [("s1", "paper", "strategies/eq/s1.py")])
    _sig(tmp_path / "sig", "s1", "2026-01-02", {"US.A": 0.3, "US.B": -0.2})
    sim = FakeBroker()
    now = [_ts("2026-01-05", 15, 46)]
    rt, q = _rt(tmp_path, reg, limits(), {"SIMULATE": sim}, lambda: now[0])
    asyncio.run(rt.tick())
    # capital 150000 JPY / 150 = 1000 USD, one strategy: A 0.3 -> 3 shares, B -0.2 -> -4 shares
    assert [(c, s, n) for c, s, n, *_ in sim.placed] == [("US.A", "BUY", 3), ("US.B", "SELL_SHORT", 4)]
    assert all(r.startswith("botterter:s1") for *_, r, _ in sim.placed)
    assert rt.ledger("SIMULATE").positions("s1") == {"US.A": 3.0, "US.B": -4.0}
    evs = _drain(q)
    assert evs and all(e["domain"] == "moomoo" for e in evs)
    asyncio.run(rt.tick())                          # executed once per day
    assert len(sim.placed) == 2
    now[0] = _ts("2026-01-05", 16, 25)
    asyncio.run(rt.tick())
    d = rt.ledger("SIMULATE").days("s1")
    assert len(d) == 1 and d[0]["traded"] == 1 and d[0]["base_usd"] == pytest.approx(1000)


def test_half_day_and_missed_window(tmp_path):
    reg = _reg(tmp_path, [("s1", "paper", "strategies/eq/s1.py")])
    _sig(tmp_path / "sig", "s1", "2026-01-05", {"US.A": 0.3})
    sim = FakeBroker()
    now = [_ts("2026-01-06", 15, 46)]               # half day: closed at 13:00, window was 12:45
    rt, q = _rt(tmp_path, reg, limits(), {"SIMULATE": sim}, lambda: now[0])
    asyncio.run(rt.tick())
    assert sim.placed == []
    now[0] = _ts("2026-01-06", 12, 46)
    rt.state["executed"] = {}
    asyncio.run(rt.tick())
    assert sim.placed and sim.placed[0][:3] == ("US.A", "BUY", 3)
    assert sim.sessions == ["RTH"]


def test_stale_signal_keeps_positions(tmp_path):
    reg = _reg(tmp_path, [("s1", "paper", "strategies/eq/s1.py")])
    _sig(tmp_path / "sig", "s1", "2025-12-31", {"US.A": 0.3})
    sim = FakeBroker()
    rt, q = _rt(tmp_path, reg, limits(), {"SIMULATE": sim}, lambda: _ts("2026-01-05", 15, 46))
    asyncio.run(rt.tick())
    assert sim.placed == []
    assert any("シグナルなし" in e["text"] for e in _drain(q))


def test_live_needs_approval_trading_enabled_and_matching_code(tmp_path):
    reg = _reg(tmp_path, [("s2", "live_small", "strategies/eq/s2.py")])
    _sig(tmp_path / "sig", "s2", "2026-01-02", {"US.A": 0.5}, code_hash="h1")
    real = FakeBroker("REAL")
    t = _ts("2026-01-05", 15, 46)
    rt, q = _rt(tmp_path, reg, limits(), {"REAL": real}, lambda: t)
    asyncio.run(rt.tick())                          # trading_enabled false
    assert real.placed == []
    assert any("trading_enabled" in e["text"] for e in _drain(q))
    lim = limits(trading_enabled=True, trd_env="REAL")
    P.record_approval("eq:s2", "eq_pilot", 1, "OTHER", {}, tmp_path / "appr.jsonl")
    rt, q = _rt(tmp_path, reg, lim, {"REAL": real}, lambda: t)
    rt.state["executed"] = {}
    asyncio.run(rt.tick())                          # approved code differs from the running code
    assert real.placed == []
    assert any("code changed" in e["text"] for e in _drain(q))
    P.record_approval("eq:s2", "eq_pilot", 1, "h1", {}, tmp_path / "appr.jsonl")
    rt.state["executed"] = {}
    asyncio.run(rt.tick())
    # pilot: 1000 USD x 0.5 = 500 USD, w 0.5 -> 250 USD -> 2 shares of 100
    assert [(c, s, n) for c, s, n, *_ in real.placed] == [("US.A", "BUY", 2)]
    assert rt.ledger("REAL").positions("s2") == {"US.A": 2.0}
    assert rt.ledger("SIMULATE").positions() == {}


def test_real_reconciliation_mismatch_halts(tmp_path):
    reg = _reg(tmp_path, [("s2", "live", "strategies/eq/s2.py")])
    _sig(tmp_path / "sig", "s2", "2026-01-02", {"US.A": 0.3})
    P.record_approval("eq:s2", "eq_full", 1, "h1", {}, tmp_path / "appr.jsonl")
    real = FakeBroker("REAL", positions={"US.Z": 10})          # something the app did not buy
    rt, q = _rt(tmp_path, reg, limits(trading_enabled=True, trd_env="REAL"), {"REAL": real},
                lambda: _ts("2026-01-05", 15, 46))
    asyncio.run(rt.tick())
    assert real.placed == []
    assert any("一致しません" in e["text"] for e in _drain(q))
    assert EqRuntime.reconcile("SIMULATE", {"US.A": 5, "US.Z": 3}, {"US.A": 3}) == {}
    assert EqRuntime.reconcile("SIMULATE", {"US.A": -5}, {"US.A": 3})


def test_kill_switch_flattens_and_retired_strategies_are_closed(tmp_path):
    reg = _reg(tmp_path, [("s1", "paper", "strategies/eq/s1.py")])
    _sig(tmp_path / "sig", "s1", "2026-01-02", {"US.A": 0.3})
    sim = FakeBroker()
    rt, q = _rt(tmp_path, reg, limits(), {"SIMULATE": sim}, lambda: _ts("2026-01-05", 15, 46))
    asyncio.run(rt.tick())
    assert rt.ledger("SIMULATE").positions("s1") == {"US.A": 3.0}
    rt.eq_kill.engage("test", "me")
    rt.state["executed"] = {}
    asyncio.run(rt.tick())
    assert rt.ledger("SIMULATE").positions("s1") == {}
    assert sim.placed[-1][:3] == ("US.A", "SELL", 3)
    rt.eq_kill.release("me")
    rt.state["executed"] = {}
    asyncio.run(rt.tick())                          # re-enters
    reg.transition("s1", "retired", "monitor", "test")
    rt.state["executed"] = {}
    asyncio.run(rt.tick())                          # no longer runs -> flattened
    assert rt.ledger("SIMULATE").positions("s1") == {}


def test_power_shortfall_only_closes(tmp_path):
    reg = _reg(tmp_path, [("s2", "live", "strategies/eq/s2.py")])
    _sig(tmp_path / "sig", "s2", "2026-01-02", {"US.A": 0.3})
    P.record_approval("eq:s2", "eq_full", 1, "h1", {}, tmp_path / "appr.jsonl")
    real = FakeBroker("REAL", power=10)
    rt, q = _rt(tmp_path, reg, limits(trading_enabled=True, trd_env="REAL"), {"REAL": real},
                lambda: _ts("2026-01-05", 15, 46))
    asyncio.run(rt.tick())
    assert real.placed == []
    assert any("余力不足" in e["text"] for e in _drain(q))


def test_drawdown_stop_retires_live_and_daily_loss_kills(tmp_path):
    reg = _reg(tmp_path, [("s2", "live", "strategies/eq/s2.py")])
    P.record_approval("eq:s2", "eq_full", 1, "h1", {}, tmp_path / "appr.jsonl")
    lim = limits(trading_enabled=True, trd_env="REAL")
    rt, q = _rt(tmp_path, reg, lim, {"REAL": FakeBroker("REAL")}, lambda: _ts("2026-01-05", 16, 30))
    led = rt.ledger("REAL")
    led.db.execute("insert into fills (ts, strategy, code, qty, px, fee, order_id, exec_day) values "
                   "(0, 's2', 'US.A', 5, 160, 0, 'x', '2026-01-02')")
    led.db.commit()
    led.record_day("s2", "2026-01-02", 1000, 0, 800, 1000, True)
    rt.state["peaks"]["REAL:s2"] = 0.0
    asyncio.run(rt.tick())                          # A at 100: pnl -300 = 30 % of base, 300 USD > 5 % daily loss
    assert "s2" in rt.state["stopped"] and reg.get("s2")["status"] == "retired"
    assert rt.eq_kill.engaged
    texts = "\n".join(e["text"] for e in _drain(q))
    assert "停止" in texts and "キルスイッチ" in texts


def test_paper_approval_request_once(tmp_path):
    reg = _reg(tmp_path, [("s1", "paper", "strategies/eq/s1.py")])
    reg.db.execute("insert into runs (name, ts, passed, n_trials, params_json, oos_json, dsr_json, checks_json, report)"
                   " values ('s1', 0, 1, 1, '{}', ?, '{}', '{}', '')",
                   (json.dumps({"ann_return": 0.10, "ann_vol": 0.15}),))
    reg.db.commit()
    lim = limits(rt={"paper_min_days": 3, "paper_min_rebalances": 1})
    rt, q = _rt(tmp_path, reg, lim, {"SIMULATE": FakeBroker()}, lambda: 0)
    led = rt.ledger("SIMULATE")
    for i, day in enumerate(["2026-01-02", "2026-01-05", "2026-01-06", "2026-01-07"]):
        led.record_day("s1", day, 1000 + i, float(i), 500, 1000, i == 1)
    run = rt.running(lim)
    reqs = rt.approval_requests(run["SIMULATE"], run["REAL"], lim)
    assert len(reqs) == 1 and reqs[0]["kind"] == "eq_approval" and reqs[0]["strategy"] == "s1"
    assert rt.approval_requests(run["SIMULATE"], run["REAL"], lim) == []


# ---- Discord buttons -------------------------------------------------------------------------------------------------
def test_eq_buttons_ladder(tmp_path):
    path = _strategy_file(tmp_path, "s1")
    reg = _reg(tmp_path, [("s1", "paper", path)])
    _passed_run(reg, "s1", {"code_hash": eq_discord.current_hash(path, tmp_path)})
    ap = tmp_path / "appr.jsonl"
    lim = limits()
    text, follow = eq_discord.handle("eqfull", "s1", 7, reg, lim, ap, tmp_path)
    assert "少額本番のときだけ" in text and follow is None
    text, follow = eq_discord.handle("eqpilot", "s1", 7, reg, lim, ap, tmp_path)
    assert reg.get("s1")["status"] == "live_small" and follow == "eq_live" and "trading_enabled" in text
    a = P.eq_approvals(ap)["s1"]
    assert a["decision"] == "eq_pilot" and a["code_hash"] == eq_discord.current_hash(path, tmp_path)
    eq_discord.handle("eqfull", "s1", 7, reg, lim, ap, tmp_path)
    assert reg.get("s1")["status"] == "live" and P.eq_approvals(ap)["s1"]["decision"] == "eq_full"
    eq_discord.handle("eqstop", "s1", 7, reg, lim, ap, tmp_path)
    assert reg.get("s1")["status"] == "retired" and "s1" not in P.eq_approvals(ap)


def test_eq_pilot_refused_when_file_changed_or_review_rejects(tmp_path):
    path = _strategy_file(tmp_path, "s1")
    reg = _reg(tmp_path, [("s1", "paper", path)])
    ap = tmp_path / "appr.jsonl"

    def pilot():
        return eq_discord.handle("eqpilot", "s1", 7, reg, limits(), ap, tmp_path)[0]

    assert "合格した gate の記録がありません" in pilot() and reg.get("s1")["status"] == "paper"
    _passed_run(reg, "s1", {"code_hash": "old"})
    assert "ファイルが変わりました" in pilot()
    _passed_run(reg, "s1", {"code_hash": eq_discord.current_hash(path, tmp_path)})
    (tmp_path / "state").mkdir()
    log = tmp_path / "state" / "reviews.jsonl"
    log.write_text(json.dumps({"name": "s1", "domain": "eq", "verdict": "reject"}) + "\n"
                   + json.dumps({"name": "s1", "verdict": "ok"}) + "\n", encoding="utf-8")   # an HL record: not ours
    assert "reject" in pilot() and reg.get("s1")["status"] == "paper"
    with log.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"name": "s1", "domain": "eq", "verdict": "concern", "summary": "要注意"}) + "\n")
    assert "承認しました" in pilot() and reg.get("s1")["status"] == "live_small"
    rt, q = _rt(tmp_path, reg, limits(), {}, lambda: 0, reviews_path=log)
    assert "⚠ concern — 要注意" in rt.review_line("s1")


def test_equity_approval_events_route_to_equity_channel_with_buttons():
    from botterter.ops.discord_bot import route

    ids = {"alerts": 1, "approvals": 2, "daily": 3, "trade": 4, "equity": 5}
    assert route({"kind": "eq_approval", "text": "x", "domain": "moomoo", "strategy": "s"}, ids) == "equity"
    assert set(eq_discord.BUTTONS) == {"eq_approval", "eq_full", "eq_live"}


def test_signal_worker_writes_latest_row_masked_by_tradability(tmp_path, monkeypatch):
    from botterter.equity import signals as S
    from botterter.equity.data import FIELDS, EqMarketData

    d = tmp_path / "strategies" / "eq"
    d.mkdir(parents=True)
    (d / "w1.py").write_text(
        "import pandas as pd\nfrom botterter.strategy import Strategy\n\n\nclass W1(Strategy):\n"
        "    NAME = 'w1'\n    FAMILY = 'eq_other'\n    TIMEFRAME = '1d'\n    PARAM_GRID = {}\n\n"
        "    def weights(self, md):\n        w = pd.DataFrame(0.0, index=md.index, columns=md.symbols)\n"
        "        w['US.A'] = 0.4\n        w['US.B'] = -0.3\n        return w\n", encoding="utf-8")
    idx = pd.date_range("2026-01-01", periods=30, freq="B", tz="UTC")
    panel = {c: pd.DataFrame(100.0, index=idx, columns=["US.A", "US.B"]) for c in FIELDS}
    panel["dollar_volume"] = pd.DataFrame({"US.A": 1e9, "US.B": 1e3}, index=idx)     # B is not tradable
    md = EqMarketData(panel)
    reg = _reg(tmp_path, [("w1", "paper", "strategies/eq/w1.py")])
    monkeypatch.setattr("botterter.equity.settings.load_moomoo_settings",
                        lambda root=None: {"gate": {"min_day_dollar_volume": 2e7}})
    out = S.run_once(md, reg, tmp_path / "sig", tmp_path)
    assert out["w1"].startswith("ok")
    s = read("w1", idx[-1].strftime("%Y-%m-%d"), 1.0, None, tmp_path / "sig")
    assert s["weights"].to_dict() == {"US.A": 0.4}
    assert S.run_once(md, reg, tmp_path / "sig", tmp_path)["w1"] == "unchanged"


# ---- execution points (extended hours, 2026-12-15) ------------------------------------------------------------------
from botterter.equity import sessions as SS  # noqa: E402
from botterter.equity.costs import build_cost_model, run_equity_backtest  # noqa: E402
from botterter.equity.data import FIELDS, EqMarketData  # noqa: E402


def _ny_ms(s):
    return int(pd.Timestamp(s, tz="America/New_York").tz_convert("UTC").value // 1_000_000)


def test_session_times():
    idx = pd.DatetimeIndex(["2026-01-02", "2026-01-05"], tz="UTC")       # Fri, Mon
    assert list(SS.cut_ms(idx, "post")) == [_ny_ms("2026-01-02 17:00"), _ny_ms("2026-01-05 17:00")]
    assert SS.cut_ms(idx, "pre")[0] == _ny_ms("2026-01-05 06:30")       # next trading day
    assert SS.fill_targets(idx, "post")[0] == _ny_ms("2026-01-02 20:00")
    assert SS.fill_targets(idx, "pre")[0] == _ny_ms("2026-01-05 09:00")
    assert SS.fill_targets(idx, "pre")[1] == _ny_ms("2026-01-06 09:00")  # last row: next business day
    s, e = SS.live_window("2026-07-06", "pre", 0)
    assert s == _ny_ms("2026-07-06 08:00") / 1000 and e == _ny_ms("2026-07-06 08:50") / 1000
    with pytest.raises(ValueError):
        SS.check_point("overnight")


def _md(n=40, execution="close", ext=None, filings=None):
    idx = pd.date_range("2026-01-05", periods=n, freq="B", tz="UTC")
    px = pd.DataFrame({"US.A": np.linspace(100, 139, n), "US.SPY": np.linspace(400, 439, n)}, index=idx)
    panel = {c: px.copy() for c in FIELDS}
    panel["open"] = px + 0.5
    panel["dollar_volume"] = px * 0 + 5e9
    return EqMarketData(panel, None, None, filings, ext, execution)


import numpy as np  # noqa: E402


def test_fill_prices_and_backtest_at_open():
    md = _md().for_execution("open")
    f = md.fill_prices()
    assert f["US.A"].iloc[0] == md.open["US.A"].iloc[1]                # decided at close t, filled at open t+1
    w = pd.DataFrame(0.0, index=md.index, columns=md.symbols)
    w["US.A"] = 1.0
    cost = build_cost_model(md, {"commission_bps": 0, "spread_tiers_bps": [[0, 0]]}, {})
    assert cost.delay_bars == 0
    r = run_equity_backtest(w, md, cost, 0.0)
    want = (f["US.A"].iloc[-2] / f["US.A"].iloc[0]) - 1                # open(t+1) .. open of the last fill
    assert (1 + r.pnl).prod() - 1 == pytest.approx(want, rel=1e-9)
    c_close = build_cost_model(_md(), {"spread_tiers_bps": [[0, 2]], "session_spread_mult": {"pre": 4}}, {})
    c_pre = build_cost_model(_md().for_execution("pre"), {"spread_tiers_bps": [[0, 2]],
                                                          "session_spread_mult": {"pre": 4}}, {})
    assert c_close.slippage_bps == 2 and c_pre.slippage_bps == 8


def test_ext_fills_hold_the_book_on_rows_without_a_session():
    md0 = _md(10)
    post = md0.close * 1.0
    post.iloc[4] = np.nan                                             # e.g. a half day: no 19-20 h bar
    md = EqMarketData(md0._p, None, None, None, {"post": post}, "post")
    w = pd.DataFrame(0.0, index=md.index, columns=md.symbols)
    w.iloc[3:, 0] = 1.0
    w.iloc[4, 0] = 0.0                                                # would exit on the sessionless row
    cost = build_cost_model(md, {"commission_bps": 10, "spread_tiers_bps": [[0, 0]]}, {})
    r = run_equity_backtest(w, md, cost, 0.0)
    assert (r.turnover > 0).sum() == 1                                # entered once, never left
    with pytest.raises(ValueError, match="no pre-market"):
        md.for_execution("pre").fill_prices()


def test_pending_earnings_only_before_the_cut_and_causal():
    idx = pd.date_range("2026-01-05", periods=10, freq="B", tz="UTC")
    fl = pd.DataFrame({"symbol": ["US.A"] * 3, "form": ["8-K"] * 3, "items": ["2.02"] * 3,
                       "ts": [_ny_ms("2026-01-06 16:05"),                 # after the close of row 1: pending at 1
                              _ny_ms("2026-01-08 06:00"),                 # pre-market of row 3: pending at 2 (pre)
                              _ny_ms("2026-01-12 07:00")]})               # after 06:30: not pending for row 4
    md = _md(10, filings=fl)
    assert md.pending_earnings().to_numpy().sum() == 0                  # close: nothing pending
    post = md.for_execution("post").pending_earnings()["US.A"]
    assert list(post[post > 0].index.date.astype(str)) == ["2026-01-06"]
    pre = md.for_execution("pre").pending_earnings()["US.A"]
    assert list(pre[pre > 0].index.date.astype(str)) == ["2026-01-06", "2026-01-07"]
    cut = md.for_execution("pre").truncated(idx[2])                     # filings up to 06:30 of the next day
    assert cut.pending_earnings()["US.A"].iloc[-1] == 1.0
    assert cut._filings["ts"].max() <= _ny_ms("2026-01-08 06:30")


def test_load_ext_fills_from_bars(tmp_path):
    from botterter.equity import klines

    days = ["2026-01-05", "2026-01-06"]
    raw = pd.DataFrame({"time_key": ["2026-01-05 20:00:00", "2026-01-06 09:00:00", "2026-01-06 20:00:00",
                                     "2026-01-07 09:00:00"], "open": 1.0, "high": 1.0, "low": 1.0,
                        "close": [50.0, 51.0, 52.0, 53.0], "volume": 1.0, "turnover": 1.0})
    df = klines.normalize(raw, "US.A", "60m_ext", "end", day_factor={})
    klines.write(tmp_path, "60m_ext", df)
    idx = pd.DatetimeIndex(days, tz="UTC")
    close = pd.DataFrame({"US.A": [200.0, 208.0]}, index=idx)
    raw_close = close / 2                                               # adjustment factor 2
    f = SS.load_ext_fills(tmp_path, idx, ["US.A"], raw_close, close, None, {"2026-01-06"})
    assert f["post"]["US.A"].iloc[0] == 100.0                          # 50 x 2
    assert np.isnan(f["post"]["US.A"].iloc[1])                         # half day: no post session
    assert f["pre"]["US.A"].tolist() == [102.0, 106.0]                 # next day's 08-09 h bar
    g = SS.load_ext_fills(tmp_path, idx, ["US.A"], raw_close, close, _ny_ms("2026-01-06 10:00"))
    assert np.isnan(g["pre"]["US.A"].iloc[1])                          # after the data cut


def test_screen_entry_at_execution_point():
    from botterter.equity.screen import _prices

    md = _md()
    px, off = _prices(md)
    assert off == 1 and px is md.close
    px, off = _prices(md.for_execution("open"))
    assert off == 0 and px["US.A"].iloc[0] == md.open["US.A"].iloc[1]


def test_runtime_trades_post_and_pre_points_in_extended_hours(tmp_path):
    reg = _reg(tmp_path, [("p1", "paper", "strategies/eq/p1.py"), ("q1", "paper", "strategies/eq/q1.py")])
    sig = tmp_path / "sig"
    _sig(sig, "p1", "2026-01-05", {"US.A": 0.3})
    (sig / "p1.json").write_text(json.dumps({**json.loads((sig / "p1.json").read_text()), "execution": "post"}))
    _sig(sig, "q1", "2026-01-02", {"US.B": -0.2})
    (sig / "q1.json").write_text(json.dumps({**json.loads((sig / "q1.json").read_text()), "execution": "pre"}))
    sim = FakeBroker()
    now = [_ts("2026-01-05", 8, 5)]
    rt, q = _rt(tmp_path, reg, limits(), {"SIMULATE": sim}, lambda: now[0])
    asyncio.run(rt.tick())                          # pre window: q1 (signal of the previous trading day)
    assert [(c, s, n) for c, s, n, *_ in sim.placed] == [("US.B", "SELL_SHORT", 2)]
    assert sim.sessions == ["ETH"]
    assert sim.placed[0][3] == pytest.approx(49.65)                    # bid 49.9 - 50 bps (ext offset)
    now[0] = _ts("2026-01-05", 15, 46)
    asyncio.run(rt.tick())                          # close window: nobody trades at the close
    assert len(sim.placed) == 1
    now[0] = _ts("2026-01-05", 19, 5)
    asyncio.run(rt.tick())                          # post window: p1 on today's own signal
    assert sim.placed[-1][:3] == ("US.A", "BUY", 1) and sim.sessions[-1] == "ETH"
    assert rt.ledger("SIMULATE").positions() == {"p1": {"US.A": 1.0}, "q1": {"US.B": -2.0}}
    assert "時間外" in "\n".join(e["text"] for e in _drain(q))
    assert "post" not in rt.windows("2026-01-06", limits())            # half day: no post session


def test_signal_file_carries_execution_and_ops_rejects_unknown(tmp_path):
    _sig(tmp_path, "s", "2026-01-05", {"US.A": 0.5})
    assert read("s", "2026-01-05", 1.0, None, tmp_path)["execution"] == "close"
    d = json.loads((tmp_path / "s.json").read_text())
    (tmp_path / "s.json").write_text(json.dumps({**d, "execution": "overnight"}))
    with pytest.raises(EqSignalError, match="execution"):
        read("s", "2026-01-05", 1.0, None, tmp_path)


def test_gate_dev_check_runs_at_the_execution_point(tmp_path):
    from botterter.equity.gate import dev_check, for_strategy, market_returns
    from botterter.strategy import Strategy

    n = 400
    idx = pd.date_range("2018-01-01", periods=n, freq="B", tz="UTC")
    rng = np.random.default_rng(0)
    px = pd.DataFrame(100 * np.exp(np.cumsum(rng.normal(0, 0.01, (n, 3)), axis=0)), index=idx,
                      columns=["US.A", "US.B", "US.SPY"])
    panel = {c: px.copy() for c in FIELDS}
    panel["dollar_volume"] = px * 0 + 5e9
    pre = px * 1.001
    pre.iloc[:100] = np.nan                                           # all-session history starts later
    md = EqMarketData(panel, None, None, None, {"pre": pre})

    class Pre(Strategy):
        NAME = "pre_test"
        FAMILY = "eq_other"
        TIMEFRAME = "1d"
        EXECUTION = "pre"

        def weights(self, md):
            r = md.close.pct_change(fill_method=None)
            return (-np.sign(r)).fillna(0.0) * 0.3

    m = for_strategy(Pre, md)
    assert m.execution == "pre" and m.index[0] == idx[100]
    assert market_returns(m, "US.SPY").iloc[1] == pytest.approx(pre["US.SPY"].iloc[101] / pre["US.SPY"].iloc[100] - 1)
    out = dev_check(Pre, md, {"costs": {}, "gate": {"min_day_dollar_volume": 1e6}})
    assert out["execution"] == "pre" and out["dev_window"][0] == str(idx[100].date())
    assert out["causality"][0], out["causality"]

    class Bad(Pre):
        EXECUTION = "overnight"

    with pytest.raises(ValueError, match="EXECUTION"):
        dev_check(Bad, md, {})


# ---- live monitor, hibernation, weekly re-validation (2026-12-17) ------------------------------------------------------
from botterter.ops import eq_monitor as M  # noqa: E402


def _passed_run(reg, name, oos):
    reg.db.execute("insert into runs (name, ts, passed, n_trials, params_json, oos_json, dsr_json, checks_json, report)"
                   " values (?, 0, 1, 1, '{}', ?, '{}', '{}', '')", (name, json.dumps(oos)))
    reg.db.commit()


def test_eq_monitor_expectation_alpha_and_rule():
    exp = M.expected_daily({"alpha_total": 0.504, "alpha_sharpe": 1.0, "evidence_years": 2.0, "beta": 0.8}, 0.5)
    assert exp["kind"] == "alpha" and exp["beta"] == 0.8
    assert exp["mu"] == pytest.approx(0.0005) and exp["sd"] == pytest.approx(0.001 * 252 ** 0.5)
    raw = M.expected_daily({"ann_return": 0.252, "ann_vol": 0.2}, 1.0)
    assert raw["kind"] == "return" and raw["mu"] == pytest.approx(0.001) and raw["beta"] == 0.0
    assert M.expected_daily({}, 0.5) is None
    # the benchmark's move x beta is taken out of the day's return before the CUSUM
    s = {}
    days = [{"day": "2026-01-02", "ret": None}, {"day": "2026-01-05", "ret": 0.02}]
    e = {"mu": 0.0, "sd": 0.01, "beta": 1.0, "kind": "alpha"}
    assert M.advance(s, days, {"2026-01-02": 100.0, "2026-01-05": 102.5}, e, 0.0) == 1
    assert s["cusum"] == pytest.approx(0.5) and s["n"] == 1      # alpha 0.02 - 0.025 = -0.5 SD
    assert M.advance(s, days, {}, e, 0.0) == 0                     # each day once
    lim = limits(rt={"monitor_min_days": 2, "monitor_persist_days": 2, "monitor_cusum_h": 1.0})
    assert M.decide({"n": 1, "cusum": 9}, lim) == "ok"
    assert M.decide({"n": 2, "cusum": 9}, lim) == "shrink"
    assert M.decide({"n": 3, "cusum": 9, "warn_n": 2}, lim) == "hold"
    assert M.decide({"n": 4, "cusum": 9, "warn_n": 2}, lim) == "retire"
    assert M.decide({"n": 4, "cusum": 0.5, "warn_n": 2}, lim) == "restore"



def test_paper_sequential_evidence_early_approval_and_shortfall(tmp_path):
    """Equity #3 (2026-12-17, as HL): paper is judged on daily ALPHA (return - beta x SPY between the snapshots) with
    e-values scaled by the backtest. s1 earns 1 %/day over SPY: e(edge) replaces the 40-day floor. s3 only rides SPY
    up and loses 1 %/day against it: its raw P&L is flat, its alpha is far below the backtest -> blocked, alerted
    once. The benchmark mark is taken on SIMULATE snapshots too."""
    reg = _reg(tmp_path, [("s1", "paper", "strategies/eq/s1.py"), ("s3", "paper", "strategies/eq/s3.py")])
    oos = {"alpha_total": 0.504, "alpha_sharpe": 2.0, "evidence_years": 2.0, "beta": 1.0}   # 0.1 %/day, SD 0.79 %
    _passed_run(reg, "s1", oos)
    _passed_run(reg, "s3", oos)
    lim = limits(rt={"paper_min_days": 40, "paper_min_rebalances": 30})
    rt, q = _rt(tmp_path, reg, lim, {"SIMULATE": FakeBroker()}, lambda: 1000.0)
    sim = rt.ledger("SIMULATE")
    days = [f"2026-02-{i + 1:02d}" for i in range(20)]
    for i, day in enumerate(days):
        rt.state["bench"][day] = 100.0 * 1.01 ** i                     # SPY +1 % a day
        sim.record_day("s1", day, 1000, 20.0 * i, 0, 1000, True)      # +2 %/day = beta 1 x SPY + 1 % alpha
        sim.record_day("s3", day, 1000, 0.0, 0, 1000, True)           # 0 %/day = SPY - 1 %
    exp, seq = rt.paper_seq("s1")
    assert exp["kind"] == "alpha" and seq["days"] == 19 and seq["mean"] == pytest.approx(0.01, abs=1e-3)
    assert seq["e_edge"] >= 20 and seq["e_short"] < 1
    ok, why = rt.paper_verdict("s1", lim)
    assert ok and "逐次検定で早期判定" in why and "alpha" in why
    _, seq3 = rt.paper_seq("s3")
    assert seq3["mean"] == pytest.approx(-0.01, abs=1e-3) and seq3["e_short"] >= 20
    ok3, why3 = rt.paper_verdict("s3", lim)
    assert not ok3 and "有意に下回って" in why3
    run = rt.running(lim)
    alerts = rt.paper_shortfall_alerts(run["SIMULATE"], lim)
    assert [a["kind"] for a in alerts] == ["alert"] and "s3" in alerts[0]["text"]
    assert rt.paper_shortfall_alerts(run["SIMULATE"], lim) == []               # once
    reqs = rt.approval_requests(run["SIMULATE"], run["REAL"], lim)
    assert [r["strategy"] for r in reqs] == ["s1"]
    # too early for the sequential rule: the floors apply again
    lim2 = limits(rt={"paper_min_days": 40, "paper_min_rebalances": 30, "paper_seq_min_days": 25})
    assert not rt.paper_verdict("s1", lim2)[0]
    # the benchmark is marked on a SIMULATE snapshot (paper alpha), kept for 400 days
    rt.quotes = lambda codes: {c: {"last": 500.0} for c in codes}
    rt.mark_bench("2026-03-02")
    assert rt.state["bench"]["2026-03-02"] == 500.0
    with pytest.raises(ValueError, match="paper_seq_alpha"):
        (tmp_path / "cfg" / "config").mkdir(parents=True)
        (tmp_path / "cfg" / "config" / "moomoo_risk_limits.yaml").write_text(
            "capital_jpy: 1\nruntime:\n  paper_seq_alpha: 1.5\n", encoding="utf-8")
        load_moomoo_limits(tmp_path / "cfg")


def test_eq_tca_by_execution_point_and_stock(tmp_path):
    """Equity #4 (2026-12-17): fills vs the arrival mid + commission, against the gate's model (commission + spread
    tier by 20-day median dollar volume x the execution point's multiplier, the point read from the order time)."""
    import pyarrow as pa
    import pyarrow.parquet as pq

    from botterter.equity.ledger import EqLedger
    from botterter.ops import tca

    root = tmp_path / "root"
    (root / "config").mkdir(parents=True)
    (root / "config" / "settings.yaml").write_text("data_dir: data\nlog_dir: logs\n", encoding="utf-8")
    (root / "config" / "moomoo.yaml").write_text(
        "costs:\n  commission_bps: 13.2\n  spread_tiers_bps: [[1000000000, 1], [0, 8]]\n"
        "  session_spread_mult: {close: 1, open: 2, pre: 4, post: 4}\n", encoding="utf-8")
    d = root / "data" / "eq_klines" / "ktype=1d" / "year=2026"
    d.mkdir(parents=True)
    pq.write_table(pa.Table.from_pylist([{"symbol": "US.A", "date": f"2026-01-{i:02d}", "turnover": 2e9}
                                         for i in range(1, 25)]), d / "US.A.parquet")
    led = EqLedger(root / "state" / "eq_paper.sqlite")
    for oid, code, qty, px, mid, when in (("1", "US.A", 10, 100.05, 100.0, _ts("2026-01-05", 15, 45)),   # close
                                          ("2", "US.A", -10, 99.90, 100.0, _ts("2026-01-05", 19, 5)),    # post
                                          ("3", "US.B", 5, 50.10, 50.0, _ts("2026-01-06", 8, 10))):      # pre
        led.add_order("s1", code, "BUY" if qty > 0 else "SELL", abs(qty), px, mid, oid, "2026-01-05")
        led.db.execute("update orders set ts = ? where order_id = ?", (when, oid))
        led.finish_order(oid, "DONE", qty, px, abs(qty) * px * 13.2e-4)
    led.adjust("s1", "US.A", 10, "split")                         # a split adjustment is not a fill
    led.db.commit()
    assert [tca.eq_point(t) for t in (_ts("2026-01-05", 8, 10), _ts("2026-01-05", 9, 35), _ts("2026-01-05", 15, 45),
                                      _ts("2026-01-05", 19, 5))] == ["pre", "open", "close", "post"]
    f = tca.eq_fills_frame(root / "state" / "eq_paper.sqlite")
    assert len(f) == 3 and f["order_ts"].notna().all()
    spread = tca.eq_spread_bps(root / "data", ["US.A", "US.B"], [[1e9, 1], [0, 8]])
    assert spread == {"US.A": 1}                                   # US.B has no daily bars: worst tier in the model
    p, text = tca.run_eq(runtime_dir=tmp_path / "nolive", root=root)
    assert p.exists() and "SIMULATE" in text and "（約定なし）" in text        # no live ledger yet: no fills
    by_point, by_name = tca.eq_summarize(f, spread, {"commission_bps": 13.2, "spread_tiers_bps": [[1e9, 1], [0, 8]],
                                                     "session_spread_mult": {"close": 1, "pre": 4, "post": 4}})
    r = by_point.set_index("point")
    assert r.loc["close", "slip_bps"] == pytest.approx(5.0) and r.loc["close", "model_one_way_bps"] == pytest.approx(14.2)
    assert r.loc["post", "slip_bps"] == pytest.approx(10.0) and r.loc["post", "model_one_way_bps"] == pytest.approx(17.2)
    assert r.loc["pre", "slip_bps"] == pytest.approx(20.0) and r.loc["pre", "model_one_way_bps"] == pytest.approx(45.2)
    assert r.loc["close", "fee_bps"] == pytest.approx(13.2) and r.loc["close", "ratio"] == pytest.approx(18.2 / 14.2)
    assert set(by_name["code"]) == {"US.A", "US.B"}


def test_monitor_limits_validate(tmp_path):
    (tmp_path / "config").mkdir()
    f = tmp_path / "config" / "moomoo_risk_limits.yaml"
    f.write_text("capital_jpy: 1\nruntime:\n  monitor_half_mult: 0\n", encoding="utf-8")
    with pytest.raises(ValueError, match="monitor_half_mult"):
        load_moomoo_limits(tmp_path)
    assert load_moomoo_limits(ROOT).rt("monitor_cusum_h") == 5      # the repo's file carries every new key


def test_live_monitor_halves_retires_and_hibernates(tmp_path):
    reg = _reg(tmp_path, [("s2", "live", "strategies/eq/s2.py")])
    _passed_run(reg, "s2", {"alpha_total": 0.504, "alpha_sharpe": 1.0, "evidence_years": 2.0, "beta": 0.0})
    P.record_approval("eq:s2", "eq_full", 1, "h1", {}, tmp_path / "appr.jsonl")
    lim = limits(trading_enabled=True, trd_env="REAL", rt={"monitor_min_days": 2, "monitor_persist_days": 2})
    now = [_ts("2026-01-05", 16, 30)]
    rt, q = _rt(tmp_path, reg, lim, {"REAL": FakeBroker("REAL"), "SIMULATE": FakeBroker()}, lambda: now[0])
    run = rt.running(lim)
    assert [r["name"] for r in run["REAL"]] == ["s2"]
    led = rt.ledger("REAL")
    led.record_day("s2", "2026-01-01", 1000, 0, 0, 1000, True)
    acts = []
    for i, day in enumerate(["2026-01-02", "2026-01-05", "2026-01-06", "2026-01-07"], 1):
        led.record_day("s2", day, 1000 - 50 * i, -50.0 * i, 0, 1000, True)      # -5 % a day: far below expectations
        acts.append(rt.monitor_live(run["REAL"], lim))
        if i == 2:
            assert rt.base_usd(lim, "REAL", reg.get("s2"), 1, 150.0) == pytest.approx(500)   # halved
            assert rt.base_usd(lim, "SIMULATE", reg.get("s2"), 1, 150.0) == pytest.approx(1000)
    assert acts[0] == [] and "0.5 倍" in acts[1][0]["text"] and acts[2] == []
    assert "退役" in acts[3][0]["text"]
    assert reg.get("s2")["status"] == "retired" and "s2" not in P.eq_approvals(tmp_path / "appr.jsonl")
    assert set(M.hibernating(reg, 180)) == {"s2"}
    # the hibernating book trades the same signal on SIMULATE under its own name; never asked for approval
    _sig(tmp_path / "sig", "s2", "2026-01-02", {"US.A": 0.3})
    now[0] = _ts("2026-01-05", 15, 46)
    asyncio.run(rt.tick())
    assert rt.ledger("SIMULATE").positions("s2#hib") == {"US.A": 3.0}
    run = rt.running(lim)
    assert [r["name"] for r in run["SIMULATE"]] == ["s2#hib"] and run["REAL"] == []
    assert rt.approval_requests(run["SIMULATE"], run["REAL"], lim) == []
    sim = rt.ledger("SIMULATE")
    for i in range(16):                                            # the edge comes back on the hibernating book
        sim.record_day("s2#hib", f"2026-02-{i + 1:02d}", 1000, 10.0 * i + (i % 2), 0, 1000, True)
    msgs = rt.hibernation_messages(run["SIMULATE"], lim)
    assert len(msgs) == 1 and "s2" in msgs[0]["text"] and "自動では再開しません" in msgs[0]["text"]
    assert rt.hibernation_messages(run["SIMULATE"], lim) == []    # asked once


def test_human_stop_and_unqualified_leads_do_not_hibernate(tmp_path):
    path = _strategy_file(tmp_path, "s3")
    reg = _reg(tmp_path, [("s3", "live", path), ("lead1", "paper", path)])
    P.record_approval("eq:s3", "eq_full", 1, "h1", {}, tmp_path / "appr.jsonl")
    eq_discord.handle("eqstop", "s3", 7, reg, limits(), tmp_path / "appr.jsonl", tmp_path)
    reg.transition("lead1", "retired", "monitor", "lead did not qualify: x")
    assert reg.get("s3")["status"] == "retired" and M.hibernating(reg, 180) == {}


def test_weekly_revalidation_written_by_worker_and_reported(tmp_path):
    from botterter.equity.signals import revalidate_due

    reg = _reg(tmp_path, [("s2", "live", "strategies/eq/s2.py"), ("s1", "paper", "strategies/eq/s1.py")])
    calls = []

    def fake(path):
        calls.append(path)
        return {"passed": False, "failed_checks": ["holdout"], "alpha_total": -0.01, "alpha_sharpe": -0.2, "dsr": 0.1}

    out = revalidate_due(reg, now=1_000_000.0, out_dir=tmp_path / "rv", fn=fake)
    assert calls == ["strategies/eq/s2.py"] and out[0]["name"] == "s2" and (tmp_path / "rv" / "s2.json").exists()
    assert revalidate_due(reg, now=1_000_000.0 + 86400, out_dir=tmp_path / "rv", fn=fake) == []   # weekly
    _passed_run(reg, "s2", {"alpha_total": 0.504, "alpha_sharpe": 1.0, "evidence_years": 2.0})
    P.record_approval("eq:s2", "eq_full", 1, "h1", {}, tmp_path / "appr.jsonl")
    lim = limits(trading_enabled=True, trd_env="REAL")
    rt, q = _rt(tmp_path, reg, lim, {}, lambda: 1_000_100.0, reval_dir=tmp_path / "rv")
    run = rt.running(lim)
    ev = rt.monitor_live(run["REAL"], lim)
    assert len(ev) == 1 and ev[0]["kind"] == "eq_live" and ev[0]["strategy"] == "s2" and "不合格" in ev[0]["text"]
    assert rt.monitor_live(run["REAL"], lim) == []                 # reported once


def test_snapshot_of_a_strategy_that_no_longer_runs(tmp_path):
    reg = _reg(tmp_path, [("s1", "retired", "strategies/eq/s1.py")])
    rt, q = _rt(tmp_path, reg, limits(), {"SIMULATE": FakeBroker()}, lambda: _ts("2026-01-05", 16, 30))
    led = rt.ledger("SIMULATE")
    led.db.execute("insert into fills (ts, strategy, code, qty, px, fee, order_id, exec_day) values "
                   "(0, 's1', 'US.A', 3, 100, 0, 'x', '2026-01-02')")
    led.db.commit()
    msgs = rt.snapshot_env("SIMULATE", [], "2026-01-05", limits())     # used to raise TypeError (base of no row)
    assert any("s1" in m for m in msgs) and led.days("s1")[-1]["base_usd"] == 0
