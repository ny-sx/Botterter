"""FX engine (stage 3, src/botterter/fx/engine.py): portfolio Kelly and caps, lots and order plans, the bridge's
partial close, and the engine's cycle against a fake MetaTrader5 module (trades, idempotent reconcile, shadow
returns, strategy loss limit, account stop and resume, stop-outs, strategy versions, closed markets)."""
from __future__ import annotations

import json
import math
import os
import shutil
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from botterter.fx.allocator import Caps, SymInfo, combine, ewma_cov, kelly, multipliers
from botterter.fx.bridge import MT5Terminal
from botterter.fx.engine import Engine
from botterter.fx.execution import LotSpec, catastrophe_stop, net_position, plan, target_lots
from botterter.fx.servertime import utc_to_server_s
from botterter.fx.settings import load_fx_limits, load_fx_settings
from botterter.fx.strategy import FxBars, StrategyError, discover, last_weights, load

ROOT = Path(__file__).resolve().parents[1]
H = 3_600_000


def utc(*a) -> int:
    return int(datetime(*a, tzinfo=timezone.utc).timestamp() * 1000)


# ------------------------------------------------------------------ allocator
def test_ewma_cov_and_kelly_per_strategy():
    rng = np.random.default_rng(1)
    r = pd.DataFrame({"A": rng.normal(0, 0.01, 4000), "B": rng.normal(0, 0.02, 4000)})
    c = ewma_cov(r, halflife=2000)
    assert c.loc["A", "A"] == pytest.approx(1e-4, rel=0.1) and abs(c.loc["A", "B"]) < 2e-5
    cov = pd.DataFrame([[0.01, 0.0], [0.0, 0.04]], index=["A", "B"], columns=["A", "B"])   # vol 10 %, 20 %
    W = pd.DataFrame([[1.0, 0.0], [0.0, 1.0]], index=["s1", "s2"], columns=["A", "B"])
    f = kelly(W, pd.Series({"s1": 1.0, "s2": 1.0}), cov)
    assert f["s1"] == pytest.approx(10, rel=0.01) and f["s2"] == pytest.approx(5, rel=0.01)   # SR / vol each
    W2 = pd.DataFrame([[1.0, 0.0], [1.0, 0.0]], index=["s1", "s2"], columns=["A", "B"])        # same bet twice
    f2 = kelly(W2, pd.Series({"s1": 1.0, "s2": 1.0}), cov)
    assert f2.sum() == pytest.approx(10, rel=0.01) and f2["s1"] == pytest.approx(f2["s2"])     # one budget, shared
    f3 = kelly(W2, pd.Series({"s1": 1.0, "s2": 0.5}), cov, k=0.5)                             # worse twin dropped
    assert f3["s2"] == 0 and f3["s1"] == pytest.approx(5, rel=0.01)
    assert kelly(W, pd.Series({"s1": 0.0, "s2": -1.0}), cov).eq(0).all()


def test_conviction_survives_the_kelly_step():
    cov = pd.DataFrame([[0.01, 0.0], [0.0, 0.04]], index=["A", "B"], columns=["A", "B"])
    sr = pd.Series({"s": 0.5})
    pos = {}
    for g in (0.05, 0.5, 1.0, 2.0):
        W = pd.DataFrame([[g, 0.0]], index=["s"], columns=["A", "B"])
        m, f, c = multipliers(W, sr, cov)
        pos[g] = float(m["s"] * g)
        assert f["s"] == pytest.approx(5, rel=0.01) and c["s"] == min(g, 1.0)      # full book: 0.5 / 10 % vol
    assert pos[1.0] == pytest.approx(5, rel=0.01) and pos[0.05] == pytest.approx(pos[1.0] / 20)
    assert pos[0.5] == pytest.approx(pos[1.0] / 2) and pos[2.0] == pytest.approx(pos[1.0])   # capped at full
    W = pd.DataFrame([[0.3, 0.3], [0.0, 0.0]], index=["s", "flat"], columns=["A", "B"])   # a flat strategy: 0
    m, f, c = multipliers(W, pd.Series({"s": 0.5, "flat": 0.5}), cov)
    assert m["flat"] == 0 and c["s"] == pytest.approx(0.6)


def test_combine_applies_symbol_currency_gross_and_margin_caps():
    info = {"EURUSD": SymInfo("forex", "EUR", "USD", 1000), "GBPUSD": SymInfo("forex", "GBP", "USD", 1000),
            "GOLD": SymInfo("metal", "XAU", "USD", 10)}
    W = pd.DataFrame([[1.0, 0.0, 0.0]], index=["s"], columns=["EURUSD", "GBPUSD", "GOLD"])
    x, sc = combine(W, pd.Series({"s": 100.0}), 1000.0, Caps(500, 30, 500, 100), info, "JPY")
    assert x["EURUSD"] == pytest.approx(30_000) and sc["EURUSD"] == pytest.approx(0.3)       # symbol cap
    W = pd.DataFrame([[1.0, 1.0, 0.0]], index=["s"], columns=["EURUSD", "GBPUSD", "GOLD"])
    x, _ = combine(W, pd.Series({"s": 20.0}), 1000.0, Caps(500, 30, 30, 100), info, "JPY")
    assert x["EURUSD"] + x["GBPUSD"] == pytest.approx(30_000)                                # USD short capped
    x, _ = combine(W, pd.Series({"s": 20.0}), 1000.0, Caps(10, 30, 500, 100), info, "JPY")
    assert x.abs().sum() == pytest.approx(10_000)                                              # gross cap
    W = pd.DataFrame([[0.0, 0.0, 1.0]], index=["s"], columns=["EURUSD", "GBPUSD", "GOLD"])
    x, _ = combine(W, pd.Series({"s": 20.0}), 1000.0, Caps(500, 30, 500, 300), info, "JPY")
    assert x["GOLD"] / 10 / 1000 == pytest.approx(1 / 3)                                       # margin level 300 %


# ------------------------------------------------------------------ lots and plans
SPEC = LotSpec("EURUSD", notional_1lot=16_740_000.0, price=1.08, volume_min=0.01, volume_step=0.01,
               volume_max=100.0, digits=5, point=1e-5, stops_level=10)


def pos(ticket, side, vol, t):
    return {"ticket": ticket, "type": 0 if side == "buy" else 1, "volume": vol, "time_msc": t}


def test_target_lots_and_plans():
    assert target_lots(1_674_000, SPEC, 1.08) == pytest.approx(0.1)
    assert target_lots(-1_674_000, SPEC, 1.08) == pytest.approx(-0.1)
    assert target_lots(50_000, SPEC, 1.08) == 0.0                       # under half the minimum lot
    assert target_lots(120_000, SPEC, 1.08) == pytest.approx(0.01)      # rounded up to the minimum
    held = [pos(2, "buy", 0.2, 20), pos(1, "buy", 0.3, 10)]
    assert plan(0.5, held, SPEC) == []
    o = plan(0.7, held, SPEC)
    assert [(x.kind, x.side, x.volume) for x in o] == [("open", "buy", 0.2)]
    o = plan(0.1, held, SPEC)                                            # oldest first, the last one partly
    assert [(x.kind, x.ticket, x.volume) for x in o] == [("close", 1, 0.3), ("close", 2, 0.1)]
    o = plan(-0.2, held, SPEC)                                           # flip: close all, then open
    assert [(x.kind, x.side, x.volume) for x in o] == [("close", "sell", 0.3), ("close", "sell", 0.2),
                                                        ("open", "sell", 0.2)]
    big = LotSpec("X", 1.0, 1.0, 0.01, 0.01, 100.0, 2, 0.01)
    assert [x.volume for x in plan(250.0, [], big)] == [100.0, 100.0, 50.0]
    assert net_position(held + [pos(3, "sell", 0.1, 30)]) == pytest.approx(0.4)
    assert catastrophe_stop("buy", 1.08, 30, 0.3, SPEC) == pytest.approx(1.0692)
    assert catastrophe_stop("sell", 1.08, 30, 0.3, SPEC) == pytest.approx(1.0908)
    assert catastrophe_stop("buy", 1.08, 1e6, 0.3, SPEC) == pytest.approx(1.08 - 11e-5)  # never inside stops level


# ------------------------------------------------------------------ a fake MetaTrader5 for the engine
class NT:
    def __init__(self, **kw):
        self.__dict__.update(kw)

    def _asdict(self):
        return dict(self.__dict__)


RATE_DTYPE = [("time", "<i8"), ("open", "<f8"), ("high", "<f8"), ("low", "<f8"), ("close", "<f8"),
              ("tick_volume", "<u8"), ("spread", "<i4"), ("real_volume", "<u8")]
TO_JPY = {"USD": 155.0, "GBP": 195.0, "JPY": 1.0}


class Clock:
    def __init__(self, t: int):
        self.t = t


class FakeBroker:
    """Prices are smooth functions of time, so every timeframe's bars are consistent; orders fill at the quote."""
    TIMEFRAME_M1, TIMEFRAME_M5, TIMEFRAME_M15, TIMEFRAME_M30 = 1, 5, 15, 30
    TIMEFRAME_H1, TIMEFRAME_H4, TIMEFRAME_D1 = 16385, 16388, 16408
    STEP = {1: 60, 5: 300, 15: 900, 30: 1800, 16385: 3600, 16388: 14400, 16408: 86400}

    def __init__(self, clock: Clock):
        self.clock = clock
        self.mode = 0
        fx = dict(trade_contract_size=100000.0, volume_min=0.01, volume_max=50.0, volume_step=0.01, trade_mode=4,
                  swap_mode=1, swap_long=-1.0, swap_short=0.5, swap_rollover3days=3, trade_stops_level=0,
                  trade_freeze_level=0, filling_mode=2, spread_float=True, description="", trade_calc_mode=0)
        self.syms = {
            "EURUSD": NT(name="EURUSD", path="Forex\\EURUSD", currency_base="EUR", currency_profit="USD",
                         currency_margin="EUR", digits=5, point=1e-5, spread=12, **fx),
            "USDJPY": NT(name="USDJPY", path="Forex\\USDJPY", currency_base="USD", currency_profit="JPY",
                         currency_margin="USD", digits=3, point=1e-3, spread=15, **fx),
            "GBPUSD": NT(name="GBPUSD", path="Forex\\GBPUSD", currency_base="GBP", currency_profit="USD",
                         currency_margin="GBP", digits=5, point=1e-5, spread=16, **fx),
            "AUDUSD": NT(name="AUDUSD", path="Forex\\AUDUSD", currency_base="AUD", currency_profit="USD",
                         currency_margin="AUD", digits=5, point=1e-5, spread=14, **fx),
            "EURGBP": NT(name="EURGBP", path="Forex\\EURGBP", currency_base="EUR", currency_profit="GBP",
                         currency_margin="EUR", digits=5, point=1e-5, spread=18, **fx),
        }
        self.base = {"EURUSD": 1.08, "USDJPY": 155.0, "GBPUSD": 1.27, "AUDUSD": 0.66, "EURGBP": 0.85}
        self.phase = {n: i * 1.3 for i, n in enumerate(self.syms)}
        self.shock: dict[str, tuple[int, float]] = {}       # symbol -> (from server s, price factor)
        self.tick_age_ms = 1000
        self.equity = 1_000_000.0
        self.positions: list[NT] = []
        self.sent: list[dict] = []
        self.next_ticket = 1000

    # prices
    def server_s(self) -> int:
        return utc_to_server_s(self.clock.t, "ny_close")

    def price(self, n: str, t_s: float) -> float:
        p = self.base[n] * math.exp(0.004 * math.sin(t_s / 20_000 + self.phase[n])
                                    + 0.001 * math.sin(t_s / 2_300 + 2 * self.phase[n]))
        if n in self.shock and t_s >= self.shock[n][0]:
            p *= self.shock[n][1]
        return p

    # the MetaTrader5 module's functions the bridge uses
    def initialize(self, path=None, portable=False, timeout=None):
        return True

    def last_error(self):
        return (1, "Success")

    def terminal_info(self):
        return NT(connected=True, trade_allowed=True, build=4000, ping_last=900)

    def account_info(self):
        return NT(trade_mode=self.mode, login=12345678, currency="JPY", leverage=1000, balance=self.equity, credit=0.0,
                  profit=0.0, equity=self.equity, margin=1000.0, margin_free=self.equity, margin_level=99999.0,
                  margin_so_call=50.0, margin_so_so=20.0, margin_so_mode=0, margin_mode=2, limit_orders=200,
                  company="XM", server="XMTrading-MT5 3", trade_allowed=True, trade_expert=True)

    def symbols_get(self):
        return list(self.syms.values())

    def symbol_select(self, name, on):
        return name in self.syms

    def symbol_info(self, name):
        return self.syms.get(name)

    def symbol_info_tick(self, name):
        if name not in self.syms:
            return None
        s = self.syms[name]
        now_ms = self.server_s() * 1000
        bid = round(self.price(name, now_ms / 1000), s.digits)
        return NT(bid=bid, ask=round(bid + s.spread * s.point, s.digits), time_msc=now_ms - self.tick_age_ms,
                  time=(now_ms - self.tick_age_ms) // 1000)

    def order_calc_margin(self, typ, name, vol, px):
        s = self.syms[name]
        return px * s.trade_contract_size * vol * TO_JPY[s.currency_profit] / 1000

    def order_calc_profit(self, typ, name, vol, p0, p1):
        s = self.syms[name]
        return (p1 - p0) * s.trade_contract_size * vol * TO_JPY[s.currency_profit]

    def copy_rates_range(self, name, tf, frm, to):
        step = self.STEP[tf]
        forming = (self.server_s() // step) * step
        first = max((int(frm) // step) * step, forming - 2000 * step)
        rows = []
        for t in range(first, min(forming, int(to)) + 1, step):
            o, c = self.price(name, t), self.price(name, min(t + step, self.server_s()))
            rows.append((t, o, max(o, c) * 1.0002, min(o, c) * 0.9998, c, 10, self.syms[name].spread, 0))
        return np.array(rows, dtype=RATE_DTYPE)

    def positions_get(self, ticket=None):
        return [p for p in self.positions if ticket is None or p.ticket == ticket]

    def order_send(self, req):
        self.sent.append(dict(req))
        if "position" in req:
            p = next(p for p in self.positions if p.ticket == req["position"])
            p.volume = round(p.volume - req["volume"], 8)
            if p.volume <= 1e-9:
                self.positions.remove(p)
        else:
            self.next_ticket += 1
            self.positions.append(NT(ticket=self.next_ticket, symbol=req["symbol"], type=req["type"],
                                     volume=req["volume"], price_open=req["price"], sl=req.get("sl", 0.0), tp=0.0,
                                     price_current=req["price"], profit=0.0, swap=0.0, magic=req["magic"],
                                     comment=req["comment"], time_msc=self.server_s() * 1000 + len(self.sent)))
        return NT(retcode=10009, comment="Request executed", price=req["price"], volume=req["volume"],
                  order=self.next_ticket, deal=0)

    def net(self, name: str, magic: int = 77001) -> float:
        return round(sum(p.volume if p.type == 0 else -p.volume for p in self.positions
                         if p.symbol == name and p.magic == magic), 8)


class InProc:
    """FxBridge's interface straight on an MT5Terminal (no HTTP)."""

    def __init__(self, fake):
        self.name = "b1"
        self.t = MT5Terminal("x", mt5=fake)

    def order(self, **body):
        return self.t.order(body)

    def __getattr__(self, k):
        return getattr(self.t, k)


HOLD = '''
import pandas as pd
from botterter.fx.strategy import FxStrategy


class Hold(FxStrategy):
    SYMBOLS = ["EURUSD", "USDJPY"]
    TIMEFRAME = "H1"
    LOOKBACK = 10

    def weights(self, bars):
        return pd.DataFrame({"EURUSD": 0.5, "USDJPY": -0.5}, index=bars.index)
'''
NOW = utc(2026, 12, 16, 10, 0, 30)          # Wednesday, server 12:00:30 (UTC+2)
LIMITS = dict(kelly_fraction=1.0, sharpe_haircut=0.5, probe_sharpe=0.5, max_gross_leverage=50,
              max_symbol_leverage=30, max_currency_leverage=40, min_margin_level_pct=300,
              catastrophe_loss_frac=0.3, strategy_loss_limit=0.25, account_stop_frac=0.2,
              event_min_importance=3, event_before_min=10, event_after_min=15, event_scale=0.0)


def _root(tmp_path: Path) -> Path:
    (tmp_path / "config").mkdir(parents=True, exist_ok=True)
    (tmp_path / "config" / "fx.yaml").write_text(
        "bridges:\n  b1: {terminal: 'C:/MT5/b1/terminal64.exe', port: 18901}\nserver_time: ny_close\n"
        "engine: {bridge: b1, cov_bars: 300}\n", encoding="utf-8")
    (tmp_path / "strategies" / "fx").mkdir(parents=True, exist_ok=True)
    (tmp_path / "strategies" / "fx" / "hold.py").write_text(HOLD, encoding="utf-8")
    return tmp_path


def _engine(tmp_path, limits=None):
    root = _root(tmp_path) if not (tmp_path / "config").exists() else tmp_path
    clock = Clock(NOW)
    fake = FakeBroker(clock)
    eng = Engine(load_fx_settings(root), {**LIMITS, **(limits or {})}, InProc(fake), root, now_ms=lambda: clock.t,
                 sleep=lambda s: None)
    return eng, fake, clock


def _db(tmp_path) -> sqlite3.Connection:
    return sqlite3.connect(tmp_path / "state" / "fx" / "engine.sqlite")


def test_bridge_partial_close(tmp_path):
    fake = FakeBroker(Clock(NOW))
    t = MT5Terminal("x", mt5=fake)
    t.order({"symbol": "EURUSD", "side": "buy", "volume": 0.05, "magic": 7, "comment": "botterter:t"})
    ticket = fake.positions[0].ticket
    t.order({"close_ticket": ticket, "volume": 0.02, "magic": 7, "comment": "botterter:t"})
    assert fake.positions[0].volume == pytest.approx(0.03) and fake.sent[-1]["volume"] == pytest.approx(0.02)
    t.order({"close_ticket": ticket, "volume": 5.0, "magic": 7, "comment": "botterter:t"})       # capped at the rest
    assert not fake.positions and fake.sent[-1]["volume"] == pytest.approx(0.03)


def test_engine_trades_targets_idempotently_and_books_shadow_returns(tmp_path, monkeypatch):
    eng, fake, clock = _engine(tmp_path)
    r = eng.cycle()
    assert r["changed"] and r["sent"] == 2
    eu, uj = fake.net("EURUSD"), fake.net("USDJPY")
    assert eu > 0 and uj < 0 and eu == pytest.approx(eng.targets["EURUSD"]) and uj == pytest.approx(eng.targets["USDJPY"])
    assert all(p.sl and p.comment == "botterter:eng" for p in fake.positions)
    assert fake.positions[0].sl < fake.positions[0].price_open                                 # a buy's stop below
    b = eng.books["hold"]
    assert b.f > 1 and 2 < sum(abs(v) for v in eng.target_notional.values()) / fake.equity <= 50
    assert eng.cycle()["sent"] == 0 and len(fake.sent) == 2                                   # nothing to do
    clock.t += H
    r = eng.cycle()
    assert r["changed"]
    con = _db(tmp_path)
    assert con.execute("select count(*) from decisions").fetchone()[0] == 2
    ret, lev_ret, pnl = con.execute("select ret, lev_ret, pnl from shadow").fetchone()
    assert ret != 0 and lev_ret == pytest.approx(ret * b.f, rel=0.05) and pnl == pytest.approx(lev_ret * 1e6)
    st = json.loads((tmp_path / "state" / "fx" / "engine_status.json").read_text())
    assert st["books"]["hold"]["status"] == "active" and st["targets"]
    from botterter.fx import cli as fxcli
    monkeypatch.setattr(fxcli, "STATE_DIR", tmp_path / "state" / "fx")
    text = fxcli.engine_status_text()
    assert "hold [H1" in text and "EURUSD" in text


def test_engine_sizes_by_conviction(tmp_path):
    full, _, _ = _engine(tmp_path / "full")
    full.cycle()
    _root(tmp_path / "half")
    (tmp_path / "half" / "strategies" / "fx" / "hold.py").write_text(
        HOLD.replace('"EURUSD": 0.5, "USDJPY": -0.5', '"EURUSD": 0.25, "USDJPY": -0.25'), encoding="utf-8")
    half, _, _ = _engine(tmp_path / "half")
    half.cycle()
    assert half.books["hold"].conviction == pytest.approx(0.5) and full.books["hold"].conviction == pytest.approx(1)
    for s in ("EURUSD", "USDJPY"):
        assert half.target_notional[s] == pytest.approx(full.target_notional[s] / 2, rel=1e-6)
        assert abs(half.targets[s] - full.targets[s] / 2) <= 0.01


def test_engine_restart_continues_and_closes_a_removed_strategy(tmp_path):
    eng, fake, clock = _engine(tmp_path)
    eng.cycle()
    before = list(fake.sent)
    eng2 = Engine(eng.cfg, eng.lim, eng.br, tmp_path, now_ms=lambda: clock.t, sleep=lambda s: None)
    assert eng2.cycle()["sent"] == 0 and fake.sent == before                                 # same bar: no churn
    assert eng2.books["hold"].last_bar == eng.books["hold"].last_bar
    (tmp_path / "strategies" / "fx" / "hold.py").write_text(HOLD + "\n# v2\n", encoding="utf-8")
    eng2.last_refresh = None
    eng2.cycle()
    con = _db(tmp_path)
    assert con.execute("select count(*) from strategies where name = 'hold'").fetchone()[0] == 2  # a new version
    assert fake.net("EURUSD") > 0
    (tmp_path / "strategies" / "fx" / "hold.py").unlink()
    eng2.last_refresh = None
    eng2.cycle()
    assert not fake.positions and "hold" not in eng2.books


def test_strategy_loss_limit_disables_and_flattens(tmp_path):
    eng, fake, clock = _engine(tmp_path, {"strategy_loss_limit": 0.05})
    eng.cycle()
    assert fake.positions
    fake.shock["EURUSD"] = (fake.server_s(), 0.95)                 # EURUSD -5 % against a levered long
    clock.t += H
    eng.cycle()
    row = _db(tmp_path).execute("select status, cum_pnl, reason from strategies").fetchone()
    assert row[0] == "disabled" and row[1] < -0.05 * 1e6 and "strategy_loss_limit" in row[2]
    assert not fake.positions


def test_account_stop_flattens_until_resume(tmp_path):
    eng, fake, clock = _engine(tmp_path)
    eng.cycle()
    fake.equity = 150_000.0                                        # 15 % of the start (stop at 20 %)
    eng.cycle()
    assert eng.state["stopped"] and not fake.positions
    clock.t += H
    eng.cycle()
    assert not fake.positions                                      # decisions go on, no new positions
    eng2 = Engine(eng.cfg, eng.lim, eng.br, tmp_path, now_ms=lambda: clock.t, sleep=lambda s: None)
    eng2.resume()
    eng2.cycle()
    assert fake.positions and eng2.state["start_equity"] == 150_000.0


def test_stop_out_keeps_the_symbol_flat_until_the_next_decision(tmp_path):
    eng, fake, clock = _engine(tmp_path)
    eng.cycle()
    fake.positions = [p for p in fake.positions if p.symbol != "EURUSD"]     # the catastrophe stop fired
    n = len(fake.sent)
    eng.cycle()
    assert len(fake.sent) == n and fake.net("EURUSD") == 0 and "EURUSD" in eng.stopped_syms
    ev = _db(tmp_path).execute("select kind, symbol from events").fetchall()
    assert ("stopped_out", "EURUSD") in ev
    clock.t += H
    eng.cycle()
    assert fake.net("EURUSD") > 0 and not eng.stopped_syms


def test_closed_market_and_rollover_wait(tmp_path):
    eng, fake, clock = _engine(tmp_path)
    fake.tick_age_ms = 10 * 60_000                                 # no tick for 10 minutes: market closed
    eng.cycle()
    assert not fake.sent and eng.targets["EURUSD"] > 0
    fake.tick_age_ms = 1000
    eng.cycle()
    assert fake.positions
    q = {"bid": 1.0, "ask": 1.0001, "time_msc": utc_to_server_s(NOW, "ny_close") * 1000}
    assert eng._tradable("EURUSD", q, NOW) is None
    late = utc(2026, 12, 16, 21, 57)                               # server 23:57: rollover window
    q["time_msc"] = utc_to_server_s(late, "ny_close") * 1000
    assert eng._tradable("EURUSD", q, late) == "rollover window"
    eng.spreads["EURUSD"].extend([1e-4] * 40)
    q2 = {"bid": 1.0, "ask": 1.001, "time_msc": utc_to_server_s(NOW, "ny_close") * 1000}
    assert "spread" in eng._tradable("EURUSD", q2, NOW)


def test_broken_strategy_is_disabled_after_repeated_errors(tmp_path):
    root = _root(tmp_path)
    (root / "strategies" / "fx" / "bad.py").write_text(HOLD.replace("class Hold", "class Bad").replace(
        'return pd.DataFrame({"EURUSD": 0.5, "USDJPY": -0.5}, index=bars.index)', "raise RuntimeError('boom')"),
        encoding="utf-8")
    eng, fake, clock = _engine(tmp_path)
    for _ in range(3):
        eng.cycle()
        clock.t += H
    assert eng.books["bad"].status == "disabled" and eng.books["hold"].status == "active"
    assert fake.net("EURUSD") > 0


def test_a_strategy_that_breaks_later_loses_its_positions_at_once(tmp_path):
    root = _root(tmp_path)
    src = HOLD.replace("class Hold", "class Later").replace('["EURUSD", "USDJPY"]', '["GBPUSD"]').replace(
        'return pd.DataFrame({"EURUSD": 0.5, "USDJPY": -0.5}, index=bars.index)',
        f'if bars.index[-1] > {NOW - H}:\n            raise RuntimeError("broke")\n'
        '        return pd.DataFrame({"GBPUSD": 1.0}, index=bars.index)')
    (root / "strategies" / "fx" / "later.py").write_text(src, encoding="utf-8")
    eng, fake, clock = _engine(tmp_path)
    eng.e["max_strategy_errors"] = 1
    eng.cycle()
    assert fake.net("GBPUSD") > 0
    clock.t += H
    eng.cycle()
    assert eng.books["later"].status == "disabled" and fake.net("GBPUSD") == 0 and fake.net("EURUSD") > 0


# ------------------------------------------------------------------ economic calendar and the event rule
CAL_HEADER = ("value_id\tevent_id\ttime_server\ttime_mode\tcurrency\tcountry\timportance\tsector\tevent_code\tname\t"
              "actual\tforecast\tprev\trevised_prev\tunit\tmultiplier\n")


def _cal_line(vid: int, utc_ms: int, currency: str, importance: int = 3, time_mode: int = 0, actual: str = "") -> str:
    t = utc_to_server_s(utc_ms, "ny_close")
    return (f"{vid}\t{vid + 100}\t{t}\t{time_mode}\t{currency}\tXX\t{importance}\t4\tcode-{vid}\trelease {vid}\t"
            f"{actual}\t1500000\t\t\t0\t1\n")


def _write_cal(path: Path, lines: list[str], mtime_ms: int) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(CAL_HEADER + "".join(lines), encoding="utf-8")
    os.utime(path, (mtime_ms / 1000, mtime_ms / 1000))
    return path


def test_calendar_times_use_the_offset_at_export(tmp_path):
    # XM 2026-12-19 (winter, UTC+2): the summer NFP (12:30 UTC) reads 14:30, the winter one (13:30 UTC) 15:30
    from botterter.fx.calendar import read_tsv
    summer, winter = utc(2026, 7, 2, 12, 30), utc(2026, 12, 4, 13, 30)
    export = utc(2026, 12, 19, 2)
    lines = [_cal_line(1, summer, "USD").replace(f"\t{utc_to_server_s(summer, 'ny_close')}\t",
                                                 f"\t{summer // 1000 + 7200}\t"),
             _cal_line(2, winter, "USD")]
    p = _write_cal(tmp_path / "h.tsv", lines, export)
    assert read_tsv(p, "ny_close")["ts"].tolist() == [summer, winter]            # export time from the file's mtime
    assert read_tsv(p, "ny_close", export_ms=utc(2026, 7, 1))["ts"].tolist() == [summer - H, winter - H]


def test_calendar_files_ingest_windows_affected_and_freeze(tmp_path):
    from botterter.data.query import EQ_DATASETS
    from botterter.fx.calendar import (HISTORY, LAKE_FILE, ROLLING, affected, files_dir, freeze, ingest,
                                       read_tsv, upcoming, windows)

    cfg = load_fx_settings(_root(tmp_path))
    cfg["bridges"]["b1"]["terminal"] = str(tmp_path / "term" / "terminal64.exe")
    d = files_dir(cfg, "b1")
    assert d == tmp_path / "term" / "MQL5" / "Files" and ingest(cfg, tmp_path / "data") == 0     # nothing yet
    nfp = utc(2026, 12, 4, 13, 30)                       # 15:30 server time in winter
    _write_cal(d / HISTORY, [_cal_line(1, nfp, "USD"), _cal_line(2, nfp - 86_400_000, "EUR", 2)], NOW)
    _write_cal(d / ROLLING, [_cal_line(1, nfp, "USD", actual="227000000"), _cal_line(3, NOW + H, "JPY")], NOW)
    cal = read_tsv(d / HISTORY, "ny_close")
    assert cal["ts"].tolist() == [nfp, nfp - 86_400_000] and cal["forecast"].iloc[0] == pytest.approx(1.5)
    assert cal["actual"].isna().all() and read_tsv(d / "nope.tsv", "ny_close") is None
    assert ingest(cfg, tmp_path / "data") == 3
    lake = pd.read_parquet(tmp_path / "data" / LAKE_FILE).set_index("value_id")
    assert lake.loc[1, "actual"] == pytest.approx(227.0) and set(lake.index) == {1, 2, 3}  # the rolling file wins
    assert "fx_calendar" in EQ_DATASETS                                                    # research: bulk cut

    rows = pd.concat([cal, read_tsv(d / ROLLING, "ny_close"),
                      read_tsv(_write_cal(tmp_path / "x.tsv", [_cal_line(9, nfp, "GBP", time_mode=1)], NOW),
                               "ny_close")])
    w = windows(rows, nfp - 5 * 60_000, 3, 10 * 60_000, 15 * 60_000)
    assert set(w["value_id"]) == {1}                     # not the all-day GBP release, not the moderate EUR one
    assert windows(rows, nfp - 11 * 60_000, 3, 10 * 60_000, 15 * 60_000).empty
    assert set(windows(rows, nfp + 15 * 60_000, 3, 10 * 60_000, 15 * 60_000)["value_id"]) == {1}
    assert windows(None, nfp, 3, 1, 1).empty and upcoming(rows, NOW, 3)["value_id"].tolist() == [3]
    info = {"EURUSD": SymInfo("forex", "EUR", "USD", 1000), "USDJPY": SymInfo("forex", "USD", "JPY", 1000),
            "EURGBP": SymInfo("forex", "EUR", "GBP", 1000)}
    assert affected({"USD"}, info) == {"EURUSD", "USDJPY"} and affected({"ALL"}, info) == set(info)
    assert affected(set(), info) == set()
    assert freeze(1.0, 0.5, 0.0) == 0.0                  # flatten
    assert freeze(1.0, 0.5, 1.0) == 0.5                  # keep, never increase
    assert freeze(0.2, 0.5, 1.0) == 0.2                  # reductions go through
    assert freeze(-0.3, 0.5, 1.0) == 0.0                 # no flip
    assert freeze(1.0, 0.0, 1.0) == 0.0                  # no new position
    assert freeze(-1.0, -0.4, 0.5) == -0.4 and freeze(-1.0, -0.8, 0.5) == -0.5


def test_engine_flattens_a_currency_around_its_release_and_comes_back(tmp_path, monkeypatch):
    eng, fake, clock = _engine(tmp_path)
    boj = NOW + 30 * 60_000
    eng.e["calendar_file"] = str(_write_cal(tmp_path / "cal.tsv", [_cal_line(7, boj, "JPY")], NOW))
    eng.cycle()
    eu, uj = fake.net("EURUSD"), fake.net("USDJPY")
    assert eu > 0 and uj < 0 and eng.cal_state == "on" and not eng.event_hold
    clock.t = boj - 5 * 60_000                           # inside the window: JPY symbols to flat, EURUSD untouched
    eng.cycle()
    assert fake.net("USDJPY") == 0 and fake.net("EURUSD") == pytest.approx(eu) and eng.event_hold == {"USDJPY": ["JPY"]}
    assert eng.targets["USDJPY"] < 0                     # the strategy's target is unchanged
    n = len(fake.sent)
    eng.cycle()
    assert len(fake.sent) == n                           # nothing reopens inside the window
    ev = _db(tmp_path).execute("select kind, symbol from events where kind = 'event_window'").fetchall()
    assert ev == [("event_window", "JPY")]
    st = json.loads((tmp_path / "state" / "fx" / "engine_status.json").read_text())
    assert st["calendar"]["state"] == "on" and st["calendar"]["hold"] == {"USDJPY": ["JPY"]}
    from botterter.fx import cli as fxcli
    monkeypatch.setattr(fxcli, "STATE_DIR", tmp_path / "state" / "fx")
    assert "USDJPY (JPY)" in fxcli.engine_status_text()
    clock.t = boj + 16 * 60_000                          # after the window: back to the target
    eng.cycle()
    assert fake.net("USDJPY") == pytest.approx(eng.targets["USDJPY"]) and not eng.event_hold


def test_a_stale_or_missing_calendar_turns_the_rule_off_and_says_so(tmp_path):
    eng, fake, clock = _engine(tmp_path)
    eng.e["calendar_file"] = str(_write_cal(tmp_path / "cal.tsv", [_cal_line(7, NOW + 5 * 60_000, "JPY")],
                                            NOW - 40 * H))
    eng.cycle()
    assert eng.cal_state == "stale" and fake.net("USDJPY") < 0 and not eng.event_hold        # trades, rule off
    assert any("event rule is OFF" in e["msg"] for e in eng.errors)
    eng.e["calendar_file"] = str(tmp_path / "missing.tsv")
    eng.cal_loaded = None
    eng.cycle()
    assert eng.cal_state == "missing"
    st = json.loads((tmp_path / "state" / "fx" / "engine_status.json").read_text())
    assert st["calendar"]["state"] == "missing" and st["calendar"]["next"] == []
    os.utime(tmp_path / "cal.tsv", (NOW / 1000, NOW / 1000))                               # the export is back
    eng.e["calendar_file"] = str(tmp_path / "cal.tsv")
    eng.cal_loaded = None
    eng.cycle()
    assert eng.cal_state == "on" and fake.net("USDJPY") == 0


# ------------------------------------------------------------------ several timeframes
def test_align_uses_only_bars_closed_by_each_row():
    idx = pd.Index(np.arange(8) * H, dtype="int64")                  # H1 bars 00:00 .. 07:00
    close = pd.DataFrame({"A": np.arange(8.0)}, index=idx)
    bars = FxBars("H1", close, close, close, close, close * 0)
    h4 = pd.DataFrame({"A": [10.0, 14.0]}, index=pd.Index([0, 4 * H], dtype="int64"))
    a = bars.align(h4, "H4")["A"]
    assert a.iloc[:3].isna().all() and a.iloc[3:7].tolist() == [10.0] * 4 and a.iloc[7] == 14.0
    m15 = pd.Series(np.arange(32.0), index=pd.Index(np.arange(32) * 900_000, dtype="int64"))
    assert bars.align(m15, "M15").tolist() == [3.0 + 4 * i for i in range(8)]   # the last M15 bar of each hour
    assert bars.align(h4.iloc[:0], "H4").isna().all().all()
    with pytest.raises(ValueError, match="ascending"):
        bars.align(h4.iloc[::-1], "H4")
    with pytest.raises(KeyError, match="EXTRA_TIMEFRAMES"):
        bars.tf_bars("D1")
    assert bars.tf_bars("H1") is bars


MTF = '''
import pandas as pd
from botterter.fx.strategy import FxStrategy


class Mtf(FxStrategy):
    SYMBOLS = ["EURUSD"]
    TIMEFRAME = "H1"
    LOOKBACK = 10
    EXTRA_TIMEFRAMES = {"H4": 5, "D1": 3}

    def weights(self, bars):
        h4, d1 = bars.tf_bars("H4").close, bars.tf_bars("D1").close
        assert len(h4) == 5 and len(d1) == 3 and len(bars.close) == 10
        assert int(h4.index[-1]) + 4 * 3_600_000 <= int(bars.index[-1]) + 3_600_000     # closed bars only
        trend = bars.align(d1["EURUSD"], "D1")
        assert trend.notna().iloc[-1]
        assert (bars.volume["EURUSD"] == 10).all() and (bars.tf_bars("H4").volume["EURUSD"] == 10).all()  # ticks
        return pd.DataFrame({"EURUSD": 0.5}, index=bars.index)
'''


def test_engine_gives_a_strategy_its_extra_timeframes(tmp_path):
    root = _root(tmp_path)
    (root / "strategies" / "fx" / "mtf.py").write_text(MTF, encoding="utf-8")
    eng, fake, clock = _engine(tmp_path)
    eng.cycle()
    b = eng.books["mtf"]
    assert b.status == "active" and b.errors == 0 and b.w is not None and b.w["EURUSD"] == 0.5
    for bad in ('{"H1": 5}', '{"W1": 5}', '{"H4": 1}', '{"H4": 5, "D1": 5, "M5": 5, "M15": 5}', '[("H4", 5)]'):
        p = tmp_path / "bad_mtf.py"
        p.write_text(MTF.replace('{"H4": 5, "D1": 3}', bad), encoding="utf-8")
        with pytest.raises(StrategyError, match="EXTRA_TIMEFRAMES"):
            load(p)


# ------------------------------------------------------------------ config, limits, seed strategies
def test_limits_are_strict_and_protected(tmp_path):
    from botterter.fx.settings import OPTIONAL_LIMIT_KEYS

    lim = load_fx_limits(ROOT)
    assert set(LIMITS) <= set(lim) <= set(LIMITS) | OPTIONAL_LIMIT_KEYS
    assert lim["max_symbol_leverage"] <= lim["max_gross_leverage"]
    (tmp_path / "config").mkdir()
    src = (ROOT / "config" / "fx_risk_limits.yaml").read_text(encoding="utf-8")
    p = tmp_path / "config" / "fx_risk_limits.yaml"
    for text, what in ((src.replace("kelly_fraction: 1.0", "kely_fraction: 1.0"), "unknown keys"),
                       (src.replace("probe_sharpe: 0.5", "probe_sharpe: 9"), "probe_sharpe"),
                       (src.replace("max_symbol_leverage: 30", "max_symbol_leverage: 300"), "max_symbol")):
        p.write_text(text, encoding="utf-8")
        with pytest.raises(ValueError, match=what):
            load_fx_limits(tmp_path)
    from botterter.agent.integrity import protected_files
    assert "fx_risk_limits.yaml" in {q.name for q in protected_files(ROOT)}
    assert load_fx_settings(ROOT)["engine"]["bridge"] in load_fx_settings(ROOT)["bridges"]


def test_seed_strategies_and_template_produce_valid_weights(tmp_path):
    files = discover(ROOT / "strategies" / "fx")
    assert {f.stem for f in files} >= {"seed_trend_h4", "seed_revert_m15"}
    shutil.copy(ROOT / "strategies" / "fx" / "_template.py", tmp_path / "template_copy.py")
    rng = np.random.default_rng(3)
    for f in files + [tmp_path / "template_copy.py"]:
        ls = load(f)
        step = {"M15": 900_000, "H1": H, "H4": 4 * H, "D1": 24 * H}[ls.tf]
        idx = pd.Index(NOW - step * np.arange(ls.strategy.LOOKBACK, 0, -1), dtype="int64")
        close = pd.DataFrame({s: 1.1 * np.exp(np.cumsum(rng.normal(0, 0.002, len(idx)))) for s in ls.symbols},
                             index=idx)
        bars = FxBars(ls.tf, close, close * 1.001, close * 0.999, close, close * 0 + 1e-4)
        w = last_weights(ls, bars)
        assert w.abs().sum() <= 1 + 1e-9 and list(w.index) == ls.symbols


def test_release_scale_by_timeframe():
    """Human decision 2026-12-19 (design review C): H1 and faster flatten at releases, H4 / D1 keep and add nothing."""
    from botterter.fx.calendar import event_scale_for, window_target

    lim = dict(LIMITS, event_scale_slow=1.0, event_slow_min_tf_hours=4)
    assert [event_scale_for(lim, tf) for tf in ("M5", "H1", "H4", "D1")] == [0.0, 0.0, 1.0, 1.0]
    assert event_scale_for(LIMITS, "D1") == 0.0                      # without the keys: one scale for all
    # 3 lots held = 1 from H1 books + 2 from D1 books: the window keeps the D1 part only
    assert window_target(1.0, 2.0, 3.0, lim) == 2.0
    assert window_target(1.0, 2.0, 1.5, lim) == 1.5                  # never increases
    assert window_target(1.0, -2.0, 0.5, lim) == 0.0                 # no flip


def test_engine_keeps_slow_books_through_a_release(tmp_path):
    root = _root(tmp_path)
    p = root / "strategies" / "fx" / "hold.py"
    p.write_text(p.read_text(encoding="utf-8").replace('TIMEFRAME = "H1"', 'TIMEFRAME = "H4"'), encoding="utf-8")
    eng, fake, clock = _engine(root, limits=dict(LIMITS, event_scale_slow=1.0, event_slow_min_tf_hours=4))
    boj = NOW + 30 * 60_000
    eng.e["calendar_file"] = str(_write_cal(tmp_path / "cal.tsv", [_cal_line(7, boj, "JPY")], NOW))
    eng.cycle()
    uj = fake.net("USDJPY")
    assert uj < 0 and eng.targets_slow["USDJPY"] == pytest.approx(eng.targets["USDJPY"])
    clock.t = boj - 5 * 60_000
    eng.cycle()
    assert eng.event_hold == {"USDJPY": ["JPY"]} and fake.net("USDJPY") == pytest.approx(uj)   # kept, H4 book
