"""Fast lane (ops/fastlane.py): approval pinning, hourly entry, BTC hedge, catastrophe stop, exit, loss budget, kill
switch, and the hourly LiveRuntime leaving fast-lane positions and stops alone."""
import asyncio
import json

import pandas as pd
import pytest
import yaml

from botterter.config import load_settings
from botterter.ops import fastlane as F
from botterter.ops import live as L
from botterter.ops.events import EVENTS_NAME, scanner_fingerprint
from botterter.ops.live import Account, LiveRuntime, OrderResult, RiskLimits, RiskManager
from botterter.ops.paper import PaperLedger
from botterter.ops.protected import KillSwitch, fast_approvals, record_approval

MIN, HOUR = 60_000, 3_600_000
LIMITS = RiskLimits(capital_usd=500, max_drawdown_pct=20, daily_loss_pct=5, per_bot_alloc_pct_max=5,
                    max_leverage=3, max_concurrent_bots=15)
BOT = {"scanner": "minute_pump", "horizon_min": 4320, "side": "fade", "mode": "fast",
       "hypothesis": "minute_pump_signature_short"}
FAST = {"enabled": True, "loss_budget_usd": 25, "notional_usd": 15, "max_open": 3, "catastrophe_stop_pct": 40,
        "max_entry_delay_minutes": 60, "entry_wait_minutes": 15, "entry_minute": 11, "hedge_btc": True}
T0 = 1_800_000_000_000 // HOUR * HOUR          # an hour boundary


class Client:
    network = "testnet"

    def __init__(self):
        self.pos, self.px, self.sent, self.orders, self.next_oid = {}, {"BTC": 100_000.0, "PUMP": 1.0, "ETH": 3000.0}, [], {}, 1
        self.fills = []

    def account(self):
        return Account(500.0, dict(self.pos))

    def mids(self):
        return dict(self.px)

    def sz_decimals(self):
        return {"BTC": 5, "PUMP": 1, "ETH": 4}

    def ioc(self, coin, size, limit_px, reduce_only):
        cur = self.pos.get(coin, 0.0)
        if reduce_only and (cur == 0 or cur * size > 0):
            return OrderResult(0.0, None, "reduce only would increase")
        if reduce_only and abs(size) > abs(cur):
            size = -cur
        self.sent.append((coin, size, reduce_only))
        self.pos[coin] = round(cur + size, 8)
        if self.pos[coin] == 0:
            del self.pos[coin]
        px = self.px[coin] * (1.0005 if size > 0 else 0.9995)
        self.fills.append({"oid": 0, "coin": coin, "sz": size, "px": px})
        return OrderResult(size, px)

    def cancel_all(self):
        self.orders.clear()
        return 0

    def stop(self, coin, size, trig, lim):
        oid = self.next_oid
        self.next_oid += 1
        self.orders[oid] = {"coin": coin, "oid": oid, "sz": size, "isTrigger": True, "reduceOnly": True, "px": trig}
        return L.PostResult(oid)

    def cancel(self, coin, oid):
        self.orders.pop(oid, None)

    def open_orders(self):
        return list(self.orders.values())

    def fills_since(self, start_ms):
        return list(self.fills)


@pytest.fixture
def lane(tmp_path, monkeypatch):
    s = load_settings()
    s.raw.setdefault("events", {})
    monkeypatch.setitem(s.raw["events"], "bots", {"p6": BOT})
    client = Client()
    rt = LiveRuntime(s, None, KillSwitch(tmp_path / "kill.json"), client, RiskManager(LIMITS, tmp_path / "s.json"),
                     PaperLedger(tmp_path / "l.sqlite"), secrets={"LIVE_ENABLED": "1"})
    rt.write_summary = lambda *a, **k: None
    lim = tmp_path / "risk.yaml"
    lim.write_text(yaml.safe_dump({"fast_lane": FAST}), encoding="utf-8")
    sig = tmp_path / "sig"
    sig.mkdir()
    fl = F.FastLane(s, None, rt, db_path=tmp_path / "fast.sqlite", limits_path=lim, sig_dir=sig,
                    approvals_path=tmp_path / "approvals.jsonl", ledger_check=lambda h, n: None)
    monkeypatch.setattr(F, "SUMMARY_PATH", tmp_path / "summary.json")
    monkeypatch.setattr(F, "record_approval", lambda *a, **k: _record(tmp_path, *a, **k))
    sent = []

    async def emit(kind, text, **kw):
        sent.append((kind, text))
    fl.emit = emit
    rt.emit = emit
    return fl, rt, client, tmp_path, sent


def _record(tmp_path, strategy, decision, user, code_hash=None, params=None):
    import botterter.ops.protected as P
    old = P.APPROVALS_FILE
    P.APPROVALS_FILE = tmp_path / "approvals.jsonl"
    try:
        record_approval(strategy, decision, user, code_hash, params)
    finally:
        P.APPROVALS_FILE = old


def _approve(fl, tmp_path):
    _record(tmp_path, "event:p6", "fast_approve", 1, scanner_fingerprint("minute_pump"),
            json.loads(json.dumps(F.approval_params(BOT, fl.limits()))))


def _event(tmp_path, ts, fp=None, symbol="PUMP", minutes_ago=10.0):
    e = {"id": f"p6:{symbol}:{ts}", "bot": "p6", "scanner": "minute_pump", "symbol": symbol, "direction": -1,
         "horizon_min": 4320, "ts": ts, "score": 40.0, "metrics": {"move": 0.1, "minutes_ago": minutes_ago},
         "fp": fp or scanner_fingerprint("minute_pump"), "cost_model_bps": 30.0}
    p = tmp_path / "sig" / EVENTS_NAME
    old = json.loads(p.read_text(encoding="utf-8"))["events"] if p.exists() else []
    p.write_text(json.dumps({"updated": ts, "events": old + [e]}), encoding="utf-8")
    return e


def test_entry_schedule_is_the_hypothesis_hourly_entry():
    burst = T0 + 50 * MIN                          # HH:50 -> +15 min = HH+1:05 -> HH+1:11
    assert F.entry_due(burst, 15, 11) == T0 + HOUR + 11 * MIN
    assert F.entry_due(T0 - 5 * MIN, 15, 11) == T0 + 11 * MIN
    assert F.burst_ts({"ts": T0, "metrics": {"minutes_ago": 7}}) == T0 - 7 * MIN


def test_unapproved_is_skipped(lane):
    fl, rt, client, tmp, _ = lane
    _event(tmp, T0 + 20 * MIN)
    asyncio.run(fl.step(T0 + HOUR + 11 * MIN))
    t = fl.db.execute("select status, note from trades").fetchone()
    assert t["status"] == "skipped" and t["note"] == "not approved" and client.pos == {}


def test_trade_lifecycle_with_hedge_and_stop(lane):
    fl, rt, client, tmp, sent = lane
    _approve(fl, tmp)
    _event(tmp, T0 + 20 * MIN)                     # burst HH:10 -> entry HH+1:11
    asyncio.run(fl.step(T0 + 30 * MIN))
    assert fl.db.execute("select status from trades").fetchone()[0] == "pending" and client.pos == {}
    asyncio.run(fl.step(T0 + HOUR + 11 * MIN))
    t = fl.db.execute("select * from trades").fetchone()
    assert t["status"] == "open" and client.pos["PUMP"] == -15.0
    assert client.pos["BTC"] == pytest.approx(0.00015)               # same notional long BTC (rounded up to $10+)
    stop = client.orders[t["stop_oid"]]
    assert stop["coin"] == "PUMP" and stop["px"] == pytest.approx(1.0 * 0.9995 * 1.4, rel=1e-3)
    assert fl.open_positions() == {"PUMP": -15.0, "BTC": pytest.approx(0.00015)}
    # the coin falls 10 %, BTC flat -> exit after 3 days
    client.px["PUMP"] = 0.9
    asyncio.run(fl.step(T0 + HOUR + 11 * MIN + 4320 * MIN))
    t = fl.db.execute("select * from trades").fetchone()
    assert t["status"] == "closed" and client.pos == {} and t["stop_oid"] not in client.orders
    assert t["pnl_usd"] == pytest.approx(15 * (0.9995 - 0.9 * 1.0005) - 0.03, abs=0.02)
    assert t["net_bps"] > 800
    assert any("決済" in x[1] for x in sent)


def test_wrong_fingerprint_late_and_kill_switch(lane):
    fl, rt, client, tmp, _ = lane
    _approve(fl, tmp)
    _event(tmp, T0 + 20 * MIN, fp="0" * 16)
    asyncio.run(fl.step(T0 + HOUR + 11 * MIN))
    _event(tmp, T0 + 21 * MIN, symbol="ETH")
    asyncio.run(fl.step(T0 + 3 * HOUR))              # ETH: scheduled HH+1:11, now 1 h 49 late
    notes = dict(fl.db.execute("select symbol, note from trades").fetchall())
    assert "fingerprint" in notes["PUMP"] and notes["ETH"] == "late"
    _event(tmp, T0 + 3 * HOUR + 20 * MIN)
    rt.kill.engage("t", "pytest")
    asyncio.run(fl.step(T0 + 4 * HOUR + 11 * MIN))
    assert fl.db.execute("select note from trades order by event_ts desc").fetchone()[0] == "kill switch"
    assert client.pos == {}


def test_changed_limits_need_reapproval(lane):
    fl, rt, client, tmp, _ = lane
    _approve(fl, tmp)
    (tmp / "risk.yaml").write_text(yaml.safe_dump({"fast_lane": {**FAST, "notional_usd": 50}}), encoding="utf-8")
    _event(tmp, T0 + 20 * MIN)
    asyncio.run(fl.step(T0 + HOUR + 11 * MIN))
    assert "limits changed" in fl.db.execute("select note from trades").fetchone()[0]


def test_budget_reached_closes_and_stops(lane):
    fl, rt, client, tmp, sent = lane
    _approve(fl, tmp)
    _event(tmp, T0 + 20 * MIN)
    asyncio.run(fl.step(T0 + HOUR + 11 * MIN))
    assert client.pos
    client.px["PUMP"] = 3.0                         # short loses ~$30 > $25 budget (the stop at +40 % is not simulated)
    asyncio.run(fl.step(T0 + HOUR + 20 * MIN))
    assert client.pos == {}
    assert fl.db.execute("select status from trades").fetchone()[0] == "closed"
    assert "p6" not in fast_approvals(tmp / "approvals.jsonl")
    assert any("損失予算" in x[1] for x in sent)
    _event(tmp, T0 + 2 * HOUR + 20 * MIN)          # no approval any more
    asyncio.run(fl.step(T0 + 3 * HOUR + 11 * MIN))
    assert client.pos == {}


def test_leg_closed_by_stop_is_booked_and_hedge_closed(lane):
    fl, rt, client, tmp, _ = lane
    _approve(fl, tmp)
    _event(tmp, T0 + 20 * MIN)
    asyncio.run(fl.step(T0 + HOUR + 11 * MIN))
    client.px["PUMP"] = 1.4                         # the exchange stop fires
    client.ioc("PUMP", 15.0, 0, True)
    client.px["PUMP"] = 1.38
    asyncio.run(fl.step(T0 + 2 * HOUR))
    t = fl.db.execute("select * from trades").fetchone()
    assert t["status"] == "closed" and "outside the lane" in t["note"] and client.pos == {}
    assert t["exit_px"] == pytest.approx(1.4 * 1.0005)


def test_hourly_cycle_leaves_fast_positions_and_stops_alone(lane, monkeypatch):
    fl, rt, client, tmp, _ = lane
    _approve(fl, tmp)
    _event(tmp, T0 + 20 * MIN)
    asyncio.run(fl.step(T0 + HOUR + 11 * MIN))
    fast_stop = next(iter(client.orders))
    row = {"name": "tight", "status": "live_small", "params_json": "{}", "path": "x.py"}
    monkeypatch.setattr(rt, "eligible", lambda: [row])

    async def sig(r, h):
        return pd.Series({"BTC": 1.0, "ETH": -1.0})
    monkeypatch.setattr(rt, "_signal", sig)
    monkeypatch.setattr(L, "strategy_oos_max_dd", lambda name: None)
    rt.stop_pct = 0.15
    rt.execution = "taker"
    asyncio.run(rt.cycle(T0 + HOUR))
    assert client.pos["PUMP"] == -15.0                                   # untouched
    assert client.pos["BTC"] == pytest.approx(0.00015 + 0.00025)         # hedge + the strategy's own target
    assert fast_stop in client.orders                                    # the fast stop survived the stop refresh
    asyncio.run(rt.cycle(T0 + 2 * HOUR))                                 # and a second cycle changes nothing
    assert client.pos["PUMP"] == -15.0 and fast_stop in client.orders
    assert asyncio.run(rt.reconcile(rt._own(client.account()), client.mids())) == {}


def test_evidence_and_promotion_question(lane):
    fl, rt, client, tmp, sent = lane
    assert F.evidence([]) == (1.0, 1.0)
    e_for, e_against = F.evidence([300.0 + (i % 5) * 50 for i in range(40)])
    assert e_for > 20 and e_against < 1
    _approve(fl, tmp)
    for i in range(32):
        fl.db.execute("insert into trades (id, bot, symbol, direction, status, notional, qty, entry_px, entry_mid, "
                      "exit_px, exit_mid, net_bps, exit_ts, cost_model_bps) values (?, 'p6', 'PUMP', -1, 'closed', 15, "
                      "-15, 0.9995, 1, 0.9005, 0.9, ?, ?, 30)", (f"x{i}", 300.0 + (i % 5) * 50, i))
    fl.db.commit()
    asyncio.run(fl.hourly())
    assert any("事前登録の基準" in x[1] for x in sent)
    n = len(sent)
    asyncio.run(fl.hourly())
    assert len(sent) == n                            # asked once


def test_ledger_against_stops_bot(lane):
    fl, rt, client, tmp, sent = lane
    _approve(fl, tmp)
    fl.ledger_check = lambda h, n: (0.1, 25.0)
    asyncio.run(fl.hourly())
    assert "p6" not in fast_approvals(tmp / "approvals.jsonl")
    assert any("停止" in x[1] for x in sent)


def test_approval_request_once_per_version(lane):
    fl, rt, client, tmp, sent = lane
    asyncio.run(fl.hourly())
    asyncio.run(fl.hourly())
    assert [k for k, _ in sent] == ["fast"]
