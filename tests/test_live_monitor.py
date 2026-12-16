import asyncio
import math

import pandas as pd
import pytest

from botterter.ops import live as L
from botterter.ops import live_monitor as LM
from botterter.ops.live import RiskLimits, min_deployable_scale
from botterter.ops.live_monitor import MonitorConfig, decide, degradation_z, expected_hourly

CFG = MonitorConfig()
# the pre-2026-12-16 rule (hourly z vs the full backtest), still selectable with rule: z
CFG_Z = MonitorConfig(rule="z", expected_haircut=1.0)


def test_expected_hourly_and_z():
    mu, sd = expected_hourly({"total_return": 0.179, "bars": 3841, "ann_vol": 0.2077})
    assert mu == pytest.approx(math.log(1.179) / 3841)
    assert sd == pytest.approx(0.2077 / math.sqrt(8760))
    # 14 days live: expected ~ +1.6%; a -6.5% result is ~ -2 sd
    h = 14 * 24
    assert degradation_z(1.6 / 100 * 369, 369, h, mu, sd) == pytest.approx(0.0, abs=0.1)
    assert degradation_z(-0.065 * 369, 369, h, mu, sd) < -1.9
    assert expected_hourly({}) is None


def test_decide_state_machine():
    now = 1_000_000.0
    assert decide(-3.0, 10, {}, CFG, now) == "ok"                       # too early to judge
    assert decide(-1.0, 100, {}, CFG, now) == "ok"
    assert decide(-2.5, 100, {"warn_since": None}, CFG, now) == "shrink"
    warned = {"warn_since": now - 3600}
    assert decide(-2.5, 100, warned, CFG, now) == "hold"
    assert decide(-2.5, 100, {"warn_since": now - 73 * 3600}, CFG, now) == "retire"
    assert decide(-1.0, 100, warned, CFG, now) == "restore"


def test_min_deployable_scale_keeps_wide_basket_trading():
    lim = RiskLimits(capital_usd=500, max_drawdown_pct=20, daily_loss_pct=5, per_bot_alloc_pct_max=5,
                     max_leverage=3, max_concurrent_bots=15, round_up_ratio=0.8)
    basket = pd.Series({f"X{i}": (1 if i % 2 else -1) / 38 for i in range(38)})
    s = min_deployable_scale(basket, 369.0, 0.5, lim)
    assert 0.8 < s < 0.9                                                  # $369 x s / 38 >= $8
    two = pd.Series({"BTC": 0.5, "ETH": -0.5})
    assert min_deployable_scale(two, 369.0, 0.5, lim) == 0.5               # concentrated: halving works


class FakeRT:
    def __init__(self, stats, rows):
        self._stats, self._rows = stats, rows
        self.events, self.cycles = [], 0
        self.risk = type("R", (), {"limits": RiskLimits(capital_usd=500, max_drawdown_pct=20, daily_loss_pct=5,
                                                        per_bot_alloc_pct_max=5, max_leverage=3, max_concurrent_bots=15,
                                                        per_bot_loss_budget_pct=10)})()
        self.ledger = type("Led", (), {"stats": lambda _s, n: self._stats})()
        self.monitor = None

    def eligible(self):
        return self._rows

    async def emit(self, kind, text, **kw):
        self.events.append((kind, text))

    async def cycle(self, hour):
        self.cycles += 1


def make(tmp_path, monkeypatch, pnl, hours, cfg=CFG):
    st = {"equity": 369 + pnl, "capital": 369.0, "started": 1_000_000.0, "fills": 5, "avg_slip_bps": 3.0}
    rt = FakeRT(st, [{"name": "s", "path": "x.py"}])
    mon = LM.LiveMonitor(rt, cfg, tmp_path / "m.json")
    monkeypatch.setattr(mon, "_latest_oos", staticmethod(lambda n: {"total_return": 0.179, "bars": 3841, "ann_vol": 0.2077}))
    retired = []

    async def fake_retire(name, reason):
        retired.append(reason)
    monkeypatch.setattr(mon, "retire", fake_retire)
    return rt, mon, retired, 1_000_000.0 + hours * 3600


def test_hard_stop_retires(tmp_path, monkeypatch):
    rt, mon, retired, now = make(tmp_path, monkeypatch, pnl=-51, hours=5)
    asyncio.run(mon.check(now))
    assert retired and "損失予算" in retired[0]


def test_breach_halves_then_retires_or_restores(tmp_path, monkeypatch):
    rt, mon, retired, now = make(tmp_path, monkeypatch, pnl=-40, hours=72, cfg=CFG_Z)
    asyncio.run(mon.check(now))
    assert mon.multiplier("s") == 0.5 and rt.cycles == 1 and not retired
    asyncio.run(mon.check(now + 73 * 3600))
    assert retired and "下回り続けた" in retired[0]
    # recovery path
    rt2, mon2, retired2, now2 = make(tmp_path / "b", monkeypatch, pnl=-40, hours=72, cfg=CFG_Z)
    (tmp_path / "b").mkdir(exist_ok=True)
    asyncio.run(mon2.check(now2))
    rt2._stats["equity"] = 369 + 10
    asyncio.run(mon2.check(now2 + 3600))
    assert mon2.multiplier("s") == 1.0 and not retired2


def test_cusum_rule_shrinks_after_days_of_shortfall_then_retires(tmp_path, monkeypatch):
    """Default rule (2026-12-16): the CUSUM needs complete days; a large loss on day 3 breaches it."""
    rt, mon, retired, now = make(tmp_path, monkeypatch, pnl=0.0, hours=1)
    asyncio.run(mon.check(now))                                   # starts the CUSUM
    assert mon.multiplier("s") == 1.0
    rt._stats["equity"] = 369 - 40
    asyncio.run(mon.check(now + 3 * 86400))
    assert mon.state["s"]["cusum"] > CFG.cusum_h and mon.multiplier("s") == 0.5 and not retired
    asyncio.run(mon.check(now + 3 * 86400 + 73 * 3600))
    assert retired
