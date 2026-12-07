import asyncio

import pandas as pd
import pytest

from botterter.config import load_settings
from botterter.ops import live as L
from botterter.ops.live import (Account, LiveRuntime, OrderResult, RiskLimits, RiskManager, deployability,
                                limit_price, plan_orders, round_size)
from botterter.ops.paper import PaperLedger
from botterter.ops.protected import KillSwitch

LIMITS = RiskLimits(capital_usd=500, max_drawdown_pct=20, daily_loss_pct=5, per_bot_alloc_pct_max=5,
                    max_leverage=3, max_concurrent_bots=15)


def test_rounding():
    assert round_size(0.123456, 3) == 0.123
    assert round_size(-0.123956, 3) == -0.123
    assert limit_price(100_123.4, True, 0.01, 5) == 101120.0      # 5 sig figs
    assert limit_price(0.0123456, False, 0.01, 0) == 0.012222      # <= 6 decimals


def test_deployability_drops_sub_minimum():
    w = pd.Series({"A": 0.5, "B": -0.5, "C": 0.01})
    kept, frac = deployability(w, 25.0, 10.0)
    assert set(kept.index) == {"A", "B"} and kept["A"] == 12.5
    assert frac == pytest.approx(25 / 25.25)
    # 38 names at $25 -> nothing representable
    many = pd.Series({f"X{i}": (1 if i % 2 else -1) / 38 for i in range(38)})
    assert deployability(many, 25.0, 10.0)[1] == 0.0


def test_sizing_skips_undeployable_and_caps_leverage(tmp_path):
    rm = RiskManager(LIMITS, tmp_path / "s.json")
    many = pd.Series({f"X{i}": 1 / 38 for i in range(38)})
    cap = {"wide": 25.0, "tight": 25.0}
    res = rm.size({"wide": many, "tight": pd.Series({"BTC": 1.0, "ETH": -1.0})}, equity=500, capital=cap)
    assert "wide" in res.skipped and res.targets == {"BTC": 25.0, "ETH": -25.0}
    # leverage cap: equity $10 -> max gross $30, wants $50
    res = rm.size({"tight": pd.Series({"BTC": 1.0, "ETH": -1.0})}, equity=10, capital=cap)
    assert sum(abs(v) for v in res.targets.values()) == pytest.approx(30.0)


def test_risk_budget_bot_capital():
    rb = RiskLimits(capital_usd=500, max_drawdown_pct=20, daily_loss_pct=5, per_bot_alloc_pct_max=5,
                    max_leverage=3, max_concurrent_bots=15, per_bot_loss_budget_pct=10, dd_stress_factor=1.5,
                    min_dd_assumed=0.05, max_bot_capital_pct=150, round_up_ratio=0.8)
    assert rb.bot_capital(-0.0902) == pytest.approx(50 / (0.0902 * 1.5))      # ~ $370
    assert rb.bot_capital(-0.72) == pytest.approx(50 / 1.08)                  # volatile strategy -> small
    assert rb.bot_capital(-0.01) == pytest.approx(50 / 0.075)                 # DD floored at 5%
    rb.per_bot_loss_budget_pct = 20
    assert rb.bot_capital(-0.01) == pytest.approx(750.0)                      # capped at 150% of base
    rb.per_bot_loss_budget_pct = 10
    assert rb.bot_capital(None) == 25.0                                        # no record -> legacy 5%
    assert rb.bot_capital(-0.0902, equity=250) == pytest.approx(25 / (0.0902 * 1.5))   # losses shrink bots
    # the 38-name basket becomes deployable (each 1/38 of $370 = $9.7 -> rounded up to $10)
    many = pd.Series({f"X{i}": (1 if i % 2 else -1) / 38 for i in range(38)})
    kept, frac = deployability(many, rb.bot_capital(-0.0902), 10.0, 0.8)
    assert len(kept) == 38 and frac == pytest.approx(1.0)
    assert set(kept.abs().round(6)) == {10.0}


def test_account_guard(tmp_path):
    rm = RiskManager(LIMITS, tmp_path / "s.json")
    t0 = 1_800_000_000
    assert rm.check_account(500, t0) == []
    assert rm.check_account(480, t0 + 60) == []             # -4% day
    assert "daily loss" in rm.check_account(470, t0 + 120)[0]
    rm2 = RiskManager(LIMITS, tmp_path / "s2.json")
    rm2.check_account(500, t0)
    rm2.check_account(600, t0 + 86400)                       # new HWM, next day
    b = rm2.check_account(470, t0 + 2 * 86400)               # -21.7% from HWM, new day start = 470
    assert any("drawdown" in x for x in b)


def test_account_guard_resets_on_account_switch(tmp_path):
    rm = RiskManager(LIMITS, tmp_path / "s.json")
    t0 = 1_800_000_000
    assert rm.check_account(0.0, t0, "testnet:0xa") == []              # equity read as 0 (old bug)
    assert rm.check_account(1000.0, t0 + 30, "testnet:0xa") == []      # day start re-armed, not stuck at 0
    assert "daily loss" in rm.check_account(940.0, t0 + 60, "testnet:0xa")[0]
    assert rm.check_account(500.0, t0 + 90, "mainnet:0xb") == []       # testnet HWM $1000 not carried over
    assert rm.state["hwm"] == 500.0


class _FakeInfo:
    def __init__(self, mode, perp_av, usdc, upnl):
        self.mode, self.perp_av, self.usdc, self.upnl = mode, perp_av, usdc, upnl

    def user_state(self, a):
        ap = [{"position": {"coin": "BTC", "szi": "0.001", "unrealizedPnl": str(self.upnl)}}] if self.upnl else []
        return {"marginSummary": {"accountValue": str(self.perp_av)}, "assetPositions": ap}

    def spot_user_state(self, a):
        return {"balances": [{"coin": "USDC", "total": str(self.usdc)}, {"coin": "HYPE", "total": "5"}]}

    def post(self, path, body):
        return self.mode


@pytest.mark.parametrize("mode,perp_av,usdc,upnl,want", [
    ("unifiedAccount", 0.0, 1000.0, 0.0, 1000.0),       # unified, flat: perp shows 0, money is spot USDC
    ("unifiedAccount", 3.0, 1000.0, 3.0, 1003.0),       # unified, open position: + uPnL only
    ("portfolioMargin", 0.0, 800.0, -2.0, 798.0),
    ("default", 500.0, 20.0, 0.0, 520.0),               # standard: separate pools, both count
])
def test_hl_account_equity_modes(mode, perp_av, usdc, upnl, want):
    c = L.HyperliquidClient.__new__(L.HyperliquidClient)
    c.address, c.info = "0xa", _FakeInfo(mode, perp_av, usdc, upnl)
    a = c.account()
    assert a.equity == pytest.approx(want) and mode in a.detail


def test_plan_orders():
    acct = Account(equity=500, positions={"BTC": 0.0003, "DOGE": 100.0, "FOREIGN": 1.0})
    mids = {"BTC": 100_000.0, "ETH": 3000.0, "DOGE": 0.1, "FOREIGN": 5.0}
    szd = {"BTC": 5, "ETH": 4, "DOGE": 0, "FOREIGN": 1}
    orders, notes = plan_orders({"BTC": 25.0, "ETH": -12.0}, acct, mids, szd, managed={"BTC", "DOGE"}, min_order_usd=10)
    by = {o.coin: o for o in orders}
    assert by["ETH"].size == -0.004 and not by["ETH"].reduce_only
    assert by["DOGE"].size == -100 and by["DOGE"].reduce_only      # managed coin, no target -> full close even < $10
    assert "BTC" not in by                                          # 0.0003 -> 0.00025: $5 change < $10, skip
    assert "FOREIGN" not in by and any("unmanaged" in n for n in notes)


class FakeClient:
    network = "testnet"

    def __init__(self):
        self.pos = {}
        self.equity = 500.0
        self.sent = []

    def account(self):
        return Account(self.equity, dict(self.pos))

    def mids(self):
        return {"BTC": 100_000.0, "ETH": 3000.0}

    def sz_decimals(self):
        return {"BTC": 5, "ETH": 4}

    def ioc(self, coin, size, limit_px, reduce_only):
        self.sent.append((coin, size, limit_px, reduce_only))
        self.pos[coin] = round(self.pos.get(coin, 0.0) + size, 8)
        if self.pos[coin] == 0:
            del self.pos[coin]
        return OrderResult(size, self.mids()[coin] * (1.0005 if size > 0 else 0.9995))

    def cancel_all(self):
        return 0


def make_runtime(tmp_path, monkeypatch, approved=True):
    client = FakeClient()
    rt = LiveRuntime(load_settings(), None, KillSwitch(tmp_path / "kill.json"), client,
                     RiskManager(LIMITS, tmp_path / "s.json"), PaperLedger(tmp_path / "l.sqlite"),
                     secrets={"LIVE_ENABLED": "1"})
    rt.write_summary = lambda *a, **k: None
    row = {"name": "tight", "status": "live_small", "params_json": "{}", "path": "x.py"}
    monkeypatch.setattr(rt, "eligible", lambda: [row] if approved else [])
    async def sig(r, h):
        return pd.Series({"BTC": 1.0, "ETH": -1.0})
    monkeypatch.setattr(rt, "_signal", sig)
    monkeypatch.setattr(L, "strategy_oos_max_dd", lambda name: None)   # legacy sizing -> $25
    return rt, client


def test_cycle_trades_then_kill_flattens(tmp_path, monkeypatch):
    rt, client = make_runtime(tmp_path, monkeypatch)
    asyncio.run(rt.cycle(0))
    assert client.pos == {"BTC": 0.00025, "ETH": -0.0083}
    assert all(s[2] > 0 for s in client.sent)
    assert rt.ledger.positions("tight")["BTC"] == pytest.approx(0.00025)
    # second cycle with the same target: no new orders
    n = len(client.sent)
    asyncio.run(rt.cycle(HOUR := 3_600_000))
    assert len(client.sent) == n
    # kill switch -> cycle does nothing, flatten closes everything reduce-only
    rt.kill.engage("test", "pytest")
    asyncio.run(rt.cycle(2 * HOUR))
    assert len(client.sent) == n
    asyncio.run(rt.flatten_all("test"))
    assert client.pos == {} and all(s[3] for s in client.sent[n:])
    assert rt.ledger.positions("tight") == {}


def test_disabled_or_unapproved_does_nothing(tmp_path, monkeypatch):
    rt, client = make_runtime(tmp_path, monkeypatch, approved=False)
    asyncio.run(rt.cycle(0))
    assert client.sent == []
    rt._secrets = {"LIVE_ENABLED": "0"}
    monkeypatch.setattr(rt, "eligible", lambda: [{"name": "tight"}])
    asyncio.run(rt.cycle(0))
    assert client.sent == []


def test_smoke_test_round_trip_and_mainnet_refusal(tmp_path, monkeypatch):
    rt, client = make_runtime(tmp_path, monkeypatch)
    out = asyncio.run(rt.smoke_test(hold_seconds=0))
    assert out.startswith("✅") and client.pos == {}
    assert len(client.sent) == 4 and all(s[3] for s in client.sent[2:])
    client.network = "mainnet"
    assert "拒否" in asyncio.run(rt.smoke_test(hold_seconds=0))
    assert len(client.sent) == 4


def test_unapproved_strategy_positions_get_closed(tmp_path, monkeypatch):
    rt, client = make_runtime(tmp_path, monkeypatch)
    asyncio.run(rt.cycle(0))
    assert client.pos
    monkeypatch.setattr(rt, "eligible", lambda: [])        # approval revoked / retired
    asyncio.run(rt.cycle(3_600_000))
    assert client.pos == {}
