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


# ---- 2026-12-09 review: orphaned orders, stop order of operations, flatten retry, risk state, funding ----------
class BookClient(FakeClient):
    """FakeClient with resting orders: ALO rests (optionally raising AFTER it reached the exchange, like a lost
    reply), stops, open_orders / cancel, settled funding history."""

    def __init__(self):
        super().__init__()
        self.orders = {}            # oid -> dict like HL frontend_open_orders
        self.next_oid = 1
        self.alo_raises = False
        self.stop_fails = set()
        self.cancel_all_raises = False
        self.funding = []
        self.log = []

    def best(self, coin):
        m = self.mids()[coin]
        return m * 0.9999, m * 1.0001

    def _rest(self, coin, size, px, trigger=False):
        oid = self.next_oid
        self.next_oid += 1
        self.orders[oid] = {"coin": coin, "oid": oid, "sz": size, "px": px, "isTrigger": trigger,
                            "reduceOnly": trigger}
        return oid

    def alo(self, coin, size, px, reduce_only):
        oid = self._rest(coin, size, px)
        if self.alo_raises:
            raise TimeoutError("reply lost")
        return L.PostResult(oid)

    def stop(self, coin, size, trig, lim):
        self.log.append(("stop", coin))
        if coin in self.stop_fails:
            return L.PostResult(None, 0.0, "rejected")
        return L.PostResult(self._rest(coin, size, trig, trigger=True))

    def cancel(self, coin, oid):
        self.log.append(("cancel", coin, oid))
        self.orders.pop(oid, None)

    def open_orders(self):
        return list(self.orders.values())

    def cancel_all(self):
        if self.cancel_all_raises:
            raise ConnectionError("exchange down")
        n = len(self.orders)
        self.orders.clear()
        return n

    def funding_since(self, start_ms):
        return [f for f in self.funding if f[0] >= start_ms]


def _book_rt(tmp_path, monkeypatch):
    client = BookClient()
    rt, _ = make_runtime(tmp_path, monkeypatch)
    rt.client = client
    rt.maker_wait_s = 0
    rt.execution = "maker"
    events = []

    async def emit(kind, text, **kw):
        events.append(text)
    rt.emit = emit
    return rt, client, events


def test_orphaned_alo_is_cancelled_and_not_doubled(tmp_path, monkeypatch):
    rt, client, _ = _book_rt(tmp_path, monkeypatch)
    client.alo_raises = True          # every ALO reaches the book but the reply is lost
    asyncio.run(rt.cycle(0))
    assert not [o for o in client.orders.values() if not o["isTrigger"]]   # nothing left resting
    assert client.pos == {"BTC": 0.00025, "ETH": -0.0083}                  # IOC once, not doubled
    # an order left over from an earlier cycle (e.g. sweep failed then) is cleared at the next cycle start
    client.alo_raises = False
    stale = client._rest("BTC", 0.001, 99_000.0)
    asyncio.run(rt.cycle(3_600_000))
    assert stale not in client.orders


def test_stops_placed_before_old_ones_cancelled_and_kept_on_failure(tmp_path, monkeypatch):
    rt, client, events = _book_rt(tmp_path, monkeypatch)
    rt.stop_pct = 0.15
    asyncio.run(rt.cycle(0))
    first = {o["coin"]: oid for oid, o in client.orders.items() if o["isTrigger"]}
    assert set(first) == {"BTC", "ETH"}
    client.log.clear()
    asyncio.run(rt.cycle(3_600_000))
    i_stop = client.log.index(("stop", "BTC"))
    i_cancel = client.log.index(("cancel", "BTC", first["BTC"]))
    assert i_stop < i_cancel                                     # new stop before the old one goes
    # the exchange rejects the new ETH stop -> the previous ETH stop stays
    eth_before = [oid for oid, o in client.orders.items() if o["isTrigger"] and o["coin"] == "ETH"]
    client.stop_fails = {"ETH"}
    asyncio.run(rt.cycle(2 * 3_600_000))
    assert all(oid in client.orders for oid in eth_before)
    assert any("previous stop kept" in e for e in events)


def test_flatten_continues_when_cancel_fails_and_guard_retries(tmp_path, monkeypatch):
    rt, client, events = _book_rt(tmp_path, monkeypatch)
    asyncio.run(rt.cycle(0))
    client.cancel_all_raises = True
    assert asyncio.run(rt.flatten_all("t")) is False             # closes went out, but not clean
    assert client.pos == {}
    assert any("cancel_all failed" in e for e in events)
    client.cancel_all_raises = False
    assert asyncio.run(rt.flatten_all("t")) is True


def test_risk_state_backup_and_lost_hwm_engages_kill(tmp_path, monkeypatch):
    p = tmp_path / "s.json"
    rm = RiskManager(LIMITS, p)
    rm.check_account(1000.0, 1_800_000_000)
    rm.check_account(900.0, 1_800_000_060)
    assert (tmp_path / "s.json.bak").exists()
    p.write_text("{truncated", encoding="utf-8")                 # crash mid-write / disk error
    rm2 = RiskManager(LIMITS, p)
    assert rm2.lost is None and rm2.state["hwm"] == 1000.0       # restored from the backup
    p.write_text("{x", encoding="utf-8")
    (tmp_path / "s.json.bak").write_text("[", encoding="utf-8")
    rm3 = RiskManager(LIMITS, p)
    assert rm3.lost and rm3.state == {}
    assert list(tmp_path.glob("s.json.corrupt-*"))               # kept for inspection

    rt, client, events = _book_rt(tmp_path, monkeypatch)
    rt.risk = rm3
    asyncio.run(rt.cycle(0))
    assert client.pos == {}                                       # no trading on a lost high-water mark

    async def one_guard_tick():
        rt.guard_seconds = 0
        task = asyncio.create_task(rt.guard())
        await asyncio.sleep(0.05)
        task.cancel()
    asyncio.run(one_guard_tick())
    assert rt.kill.engaged and "unreadable" in rt.kill.state()["reason"]
    assert rt.risk.lost is None


def test_live_funding_booked_per_strategy(tmp_path, monkeypatch):
    rt, client, _ = _book_rt(tmp_path, monkeypatch)
    asyncio.run(rt.cycle(0))                                      # opens BTC long / ETH short; funding cursor set
    start = rt.risk.state["funding_ms"]
    btc, eth = client.pos["BTC"], client.pos["ETH"]
    client.funding = [(start + 1000, "BTC", -0.02, btc),          # long pays 2 cents
                      (start + 1000, "ETH", +0.01, eth),          # short receives 1 cent
                      (start + 1000, "SOL", -5.0, 1.0)]           # not ours
    asyncio.run(rt.cycle(3_600_000))
    paid = dict(rt.ledger.db.execute("select symbol, sum(amount) from funding where strategy='tight' group by symbol"))
    assert paid["BTC"] == pytest.approx(0.02) and paid["ETH"] == pytest.approx(-0.01) and "SOL" not in paid
    assert rt.risk.state["funding_ms"] == start + 1001
    asyncio.run(rt.cycle(2 * 3_600_000))                          # same payments are not booked twice
    assert rt.ledger.db.execute("select count(*) from funding").fetchone()[0] == 2


def test_testnet_needs_its_own_keys():
    # no fallback to the HL_* keys; raises before any key is used or the network is contacted
    with pytest.raises(L.SecretsUnavailable, match="HL_TESTNET_"):
        L.HyperliquidClient({"HL_NETWORK": "testnet", "HL_ACCOUNT_ADDRESS": "0xa",
                             "HL_API_WALLET_PRIVATE_KEY": "0x" + "1" * 64})


def test_smoke_test_checks_stop_replacement_and_cleans_up(tmp_path, monkeypatch):
    rt, client, _ = _book_rt(tmp_path, monkeypatch)
    client.funding = [(int(__import__("time").time() * 1000) - 1000, "BTC", -0.01, 0.001)]
    out = asyncio.run(rt.smoke_test(hold_seconds=0))
    assert out.startswith("✅"), out
    assert "old ones replaced: True -> OK" in out and "funding history readable: 1" in out
    assert client.pos == {} and not client.orders                   # no position, no stop left behind
    assert rt.stop_pct == float(load_settings().get("live.protective_stop_pct", 0) or 0) / 100   # restored
    client.stop_fails = {"ETH"}                                      # exchange refuses a second stop
    out = asyncio.run(rt.smoke_test(hold_seconds=0))
    assert out.startswith("⚠") and "CHECK" in out and not client.orders


# ---- review round 2 (2026-12-09): maker fills attributed per order (client order id), not by account diff ----
class FillClient(BookClient):
    """ALO rests and fills half at once; an unrelated fill (another order, a stop) also moves the position."""

    def __init__(self):
        super().__init__()
        self.fills = []
        self.cloid_oid = {}

    def alo(self, coin, size, px, reduce_only, cloid=None):
        oid = self._rest(coin, size, px)
        self.cloid_oid[cloid] = oid
        half = round(size / 2, 5)
        self.pos[coin] = round(self.pos.get(coin, 0.0) + half + 0.001, 8)      # + 0.001 from something else
        self.fills += [{"oid": oid, "coin": coin, "sz": half, "px": px},
                       {"oid": 999, "coin": coin, "sz": 0.001, "px": px}]
        self.orders[oid]["sz"] = size - half
        if self.alo_raises:
            raise TimeoutError("reply lost")
        return L.PostResult(oid)

    def oid_by_cloid(self, cloid):
        return self.cloid_oid.get(cloid)

    def fills_since(self, start_ms):          # noqa: D401  (overrides the funding stub's name on purpose)
        return list(self.fills)


@pytest.mark.parametrize("lost_reply", [False, True])
def test_maker_fill_comes_from_the_orders_own_fills(tmp_path, monkeypatch, lost_reply):
    rt, _, _ = _book_rt(tmp_path, monkeypatch)
    client = FillClient()
    client.alo_raises = lost_reply
    rt.client = client
    o = L.PlannedOrder("BTC", 0.002, False)
    res = asyncio.run(rt._execute([o], client.mids(), client.sz_decimals(), maker=True))["BTC"]
    assert res.maker_filled == pytest.approx(0.001)                  # not 0.002 (= account diff incl. the other fill)
    iocs = [s for s in client.sent if s[0] == "BTC"]
    assert iocs and iocs[-1][1] == pytest.approx(0.001)              # IOC takes exactly the unfilled remainder
