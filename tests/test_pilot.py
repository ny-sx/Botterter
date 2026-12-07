"""Pilot: a paper strategy trades live at a small size in parallel with paper (decided 2026-12-08)."""
import asyncio

import pandas as pd
import pytest

from botterter.config import load_settings
from botterter.ops import app as A
from botterter.ops import live as L
from botterter.ops import live_monitor as LM
from botterter.ops import protected as P
from botterter.ops.live import Account, LiveRuntime, OrderResult, RiskLimits, RiskManager, pilot_fit
from botterter.ops.paper import PaperLedger
from botterter.ops.protected import KillSwitch, approvals, pilots, record_approval

LIM = RiskLimits(capital_usd=500, max_drawdown_pct=20, daily_loss_pct=5, per_bot_alloc_pct_max=5, max_leverage=3,
                 max_concurrent_bots=15, round_up_ratio=0.8, per_bot_loss_budget_pct=10,
                 pilot_loss_budget_pct=2.5, pilot_max_scale_ratio=2.0, pilot_max_concurrent=4)


def test_pilot_records_latest_decision_wins(tmp_path, monkeypatch):
    monkeypatch.setattr(P, "APPROVALS_FILE", tmp_path / "a.jsonl")
    record_approval("s", "pilot", 1, "abc", {})
    assert "s" in pilots() and "s" not in approvals()
    record_approval("s", "approve", 1, "abc", {})                  # promoted to full size
    assert "s" not in pilots() and "s" in approvals()
    record_approval("t", "pilot", 1, "abc", {})
    record_approval("t", "pilot_stop", 0)
    assert "t" not in pilots() and "t" not in approvals()


def test_config_pilot_block():
    lim = RiskLimits.load()
    assert lim.pilot_scale() == pytest.approx(0.25)
    assert lim.pilot_budget_usd() == pytest.approx(12.5)
    assert lim.pilot_max_concurrent == 4


def test_pilot_fit():
    two = pd.Series({"BTC": 0.5, "ETH": -0.5})
    w2, cap, _ = pilot_fit(two, 166.7, 0.25, LIM)
    assert float(w2.abs().sum()) * cap == pytest.approx(0.25 * 166.7, rel=1e-6)
    basket = pd.Series({f"X{i}": (1 if i % 2 else -1) / 38 for i in range(38)})
    w3, cap3, note = pilot_fit(basket, 369.0, 0.25, LIM)              # fewer names at the pilot gross
    assert float(w3.abs().sum()) * cap3 <= 2 * 0.25 * 369.0 + 1e-6 and "names" in note
    assert pilot_fit(two, 20.0, 0.25, LIM) is None                    # $5 of gross cannot meet the $10 minimum
    assert pilot_fit(two, 166.7, 0.0, LIM) is None                    # pilots disabled


class Client:
    network = "testnet"

    def __init__(self):
        self.pos = {}

    def account(self):
        return Account(500.0, {k: v for k, v in self.pos.items() if v})

    def mids(self):
        return {"BTC": 100_000.0, "ETH": 3000.0}

    def sz_decimals(self):
        return {"BTC": 5, "ETH": 4}

    def ioc(self, coin, size, px, reduce_only):
        self.pos[coin] = round(self.pos.get(coin, 0.0) + size, 8)
        return OrderResult(size, self.mids()[coin])

    def cancel_all(self):
        return 0


def _rt(tmp_path, monkeypatch, status="paper", piloted=("s",)):
    rt = LiveRuntime(load_settings(), None, KillSwitch(tmp_path / "k.json"), Client(),
                     RiskManager(LIM, tmp_path / "s.json"), PaperLedger(tmp_path / "l.sqlite"),
                     secrets={"LIVE_ENABLED": "1"})
    rt.write_summary = lambda *a, **k: None
    rt.execution = "taker"
    events = []

    async def emit(kind, text, **kw):
        events.append((kind, text))
    rt.emit = emit
    row = {"name": "s", "status": status, "params_json": "{}", "path": "strategies/s.py"}
    monkeypatch.setattr(rt, "eligible", lambda: [row])
    monkeypatch.setattr(rt, "pilot_names", lambda: set(piloted))

    async def sig(r, h):
        return pd.Series({"BTC": 0.5, "ETH": -0.5})
    monkeypatch.setattr(rt, "_signal", sig)
    monkeypatch.setattr(L, "strategy_oos_max_dd", lambda n: -0.2)        # full bot capital $500*10%/(0.2*1.5)=$166.7
    monkeypatch.setattr(L, "strategy_data_confidence", lambda n: 1.0)
    return rt, events


def _gross(rt):
    c = rt.client
    return sum(abs(q) * c.mids()[k] for k, q in c.pos.items())


def test_pilot_trades_at_pilot_size(tmp_path, monkeypatch):
    rt, _ = _rt(tmp_path, monkeypatch)
    asyncio.run(rt.cycle(0))
    assert _gross(rt) == pytest.approx(0.25 * 166.67, rel=0.05)      # 25% of the full size (lot rounding)
    full, _ = _rt(tmp_path / "f", monkeypatch, status="live_small", piloted=())
    (tmp_path / "f").mkdir(exist_ok=True)
    asyncio.run(full.cycle(0))
    assert _gross(full) == pytest.approx(166.67, rel=0.02)


def test_unfit_pilot_is_skipped_with_one_alert_a_day(tmp_path, monkeypatch):
    rt, events = _rt(tmp_path, monkeypatch)
    monkeypatch.setattr(L, "strategy_oos_max_dd", lambda n: -2.0)        # full $16.7 -> pilot gross $4 < $10
    asyncio.run(rt.cycle(0))
    asyncio.run(rt.cycle(3_600_000))
    assert _gross(rt) == 0.0
    assert sum("pilot s not traded" in t for _, t in events) == 1


class FakeRT:
    def __init__(self, st, status):
        self._st, self.status = st, status
        self.events, self.cycles = [], 0
        self.risk = type("R", (), {"limits": LIM})()
        self.ledger = type("Led", (), {"stats": lambda _s, n: self._st})()
        self.monitor = None
        self._capital = {"s": 166.7}

    def eligible(self):
        return [{"name": "s", "status": self.status}]

    def pilot_names(self):
        return {"s"} if self.status == "paper" else set()

    async def emit(self, kind, text, **kw):
        self.events.append((kind, text))

    async def cycle(self, hour):
        self.cycles += 1


def _mon(tmp_path, monkeypatch, pnl, status="paper"):
    monkeypatch.setattr(LM, "record_approval", lambda *a, **k: None)
    st = {"equity": 41.7 + pnl, "capital": 41.7, "started": 1_000_000.0, "fills": 5, "avg_slip_bps": 3.0}
    rt = FakeRT(st, status)
    mon = LM.LiveMonitor(rt, LM.MonitorConfig(), tmp_path / "m.json")
    monkeypatch.setattr(mon, "_paper_short", staticmethod(lambda n: None))
    monkeypatch.setattr(mon, "_latest_oos", staticmethod(lambda n: {"total_return": 0.2, "bars": 4000, "ann_vol": 0.2}))
    return rt, mon


def test_pilot_stops_at_its_loss_budget(tmp_path, monkeypatch):
    rt, mon = _mon(tmp_path, monkeypatch, pnl=-12.6)
    asyncio.run(mon.check(1_000_000.0 + 3600))
    assert any("パイロットを停止" in t for _, t in rt.events) and rt.cycles == 1
    rt2, mon2 = _mon(tmp_path / "b", monkeypatch, pnl=-12.0)
    (tmp_path / "b").mkdir(exist_ok=True)
    asyncio.run(mon2.check(1_000_000.0 + 3600))
    assert not rt2.events and rt2.cycles == 0


def test_pilot_stops_when_paper_falls_short(tmp_path, monkeypatch):
    rt, mon = _mon(tmp_path, monkeypatch, pnl=0.0)
    monkeypatch.setattr(mon, "_paper_short", staticmethod(lambda n: "ペーパー運用がバックテストを有意に下回った"))
    asyncio.run(mon.check(1_000_000.0 + 3600))
    assert any("有意に下回った" in t for _, t in rt.events)


def test_promotion_restarts_the_full_size_judgement(tmp_path, monkeypatch):
    rt, mon = _mon(tmp_path, monkeypatch, pnl=-10.0)                  # pilot lost $10 (within its $12.5)
    asyncio.run(mon.check(1_000_000.0 + 3600))
    assert mon.state["s"]["phase"] == "pilot" and not rt.events
    rt.status = "live_small"                                          # human approved full size
    asyncio.run(mon.check(1_000_000.0 + 7200))
    s = mon.state["s"]
    assert s["phase"] == "full" and s["base_pnl"] == pytest.approx(-10.0)
    rt._st["equity"] = 41.7 - 10.0 - 45.0                              # -$45 since promotion: under the $50 budget
    retired = []

    async def fake_retire(name, reason):
        retired.append(reason)
    monkeypatch.setattr(mon, "retire", fake_retire)
    asyncio.run(mon.check(1_000_000.0 + 10800))
    assert not retired
    rt._st["equity"] = 41.7 - 10.0 - 51.0
    asyncio.run(mon.check(1_000_000.0 + 14400))
    assert retired and "損失予算" in retired[0]


def test_pilot_ready_blockers(monkeypatch):
    import botterter.agent.review as R
    import botterter.backtest.gate as G

    monkeypatch.setattr(L, "strategy_gate_oos", lambda n: {"rules": "r1", "total_return": 0.2, "bars": 4000,
                                                           "ann_vol": 0.2})
    monkeypatch.setattr(G, "rules_hash", lambda: "r1")
    monkeypatch.setattr(R, "latest_review", lambda n: None)
    st = {"days": 0.2, "daily_log_returns": []}
    ok, why = A.pilot_ready("s", st, {}, 0, 4)
    assert not ok and any("review" in w for w in why)
    monkeypatch.setattr(R, "latest_review", lambda n: {"verdict": "concern"})
    assert A.pilot_ready("s", st, {}, 0, 4) == (True, [])
    assert not A.pilot_ready("s", {}, {}, 0, 4)[0]                    # paper not started
    assert not A.pilot_ready("s", st, {}, 4, 4)[0]                    # too many pilots
    monkeypatch.setattr(G, "rules_hash", lambda: "r2")
    assert not A.pilot_ready("s", st, {}, 0, 4)[0]                    # judged under older rules
