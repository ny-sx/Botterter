"""Paper runtime: runs every `paper` strategy on live data and simulates fills against the REAL Hyperliquid
order book (buy at ask, sell at bid, walking levels, + taker fee). The point is to measure what the
backtest can only assume: actual spreads/slippage and signal behaviour out of sample.

Ledger lives in secrets/runtime/paper.sqlite (agent cannot touch it). A readable summary is mirrored to
state/paper_summary.json for dashboards and the agent.
"""
from __future__ import annotations

import asyncio
import json
import logging
import sqlite3
import time
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from ..adapters.hyperliquid import HyperliquidAdapter
from ..backtest.data import MarketData
from ..config import PROJECT_ROOT, Settings
from ..data.query import range_sql
from ..data.store import write_rows
from ..pipeline.registry import Registry
from ..strategy import load_strategy
from .protected import RUNTIME_DIR, KillSwitch

log = logging.getLogger(__name__)
HOUR = 3_600_000

SCHEMA = """
create table if not exists books (strategy text primary key, capital real, cash real, started real,
    params_json text, last_bar integer);
create table if not exists positions (strategy text, symbol text, qty real, primary key (strategy, symbol));
create table if not exists fills (id integer primary key autoincrement, ts real, strategy text, symbol text,
    qty real, px real, mid real, fee real, slip_bps real, notional real);
create table if not exists funding (ts real, strategy text, symbol text, amount real);
create table if not exists equity (ts real, strategy text, equity real, gross real);
"""


@dataclass
class Fill:
    qty: float
    px: float
    mid: float

    @property
    def slip_bps(self) -> float:
        return (self.px / self.mid - 1) * 1e4 * np.sign(self.qty)


def simulate_taker_fill(qty: float, bids: list[tuple[float, float]], asks: list[tuple[float, float]]) -> Fill | None:
    """Walk the book for a market order of `qty` (base units, + buy / - sell). If the visible depth is
    insufficient, the remainder fills at the last visible level (conservative enough for tiny size)."""
    if not bids or not asks or qty == 0:
        return None
    mid = (bids[0][0] + asks[0][0]) / 2
    levels = asks if qty > 0 else bids
    remaining, cost = abs(qty), 0.0
    for px, sz in levels:
        take = min(remaining, sz)
        cost += take * px
        remaining -= take
        if remaining <= 1e-12:
            break
    if remaining > 1e-12:
        cost += remaining * levels[-1][0]
    return Fill(qty=qty, px=cost / abs(qty), mid=mid)


def aggregate_1h_from_1m(data_dir: Path, hour_open_ms: int, min_bars: int = 55) -> list[dict]:
    """Build the just-closed 1h bar for every HL symbol from collected 1m bars (no extra API weight)."""
    src = range_sql(data_dir, "candles", hour_open_ms, hour_open_ms + HOUR - 1, "hyperliquid")
    if src is None:
        return []
    import duckdb

    df = duckdb.connect().execute(f"""
        select symbol, arg_min(open, ts) as open, max(high) as high, min(low) as low,
               arg_max(close, ts) as close, sum(volume) as volume, sum(trades) as trades, count(*) as n
        from {src} t group by symbol""").df()
    return [{"ts": hour_open_ms, "symbol": r.symbol, "open": r.open, "high": r.high, "low": r.low,
             "close": r.close, "volume": r.volume, "trades": int(r.trades) if pd.notna(r.trades) else None}
            for r in df.itertuples() if r.n >= min_bars]


def compute_signal(row, hour_open_ms: int, lookback_days: float) -> tuple[pd.Series, pd.Series | None] | None:
    """Target weights for the bar that opened at hour_open_ms (uses data up to its close), and the previous
    bar's weights. None if the strategy produced no row for that bar (data lag)."""
    params = json.loads(row["params_json"] or "{}")
    cls = load_strategy(PROJECT_ROOT / row["path"])
    md = MarketData(cls.TIMEFRAME, hour_open_ms - int(lookback_days * 86_400_000), hour_open_ms)
    w = cls(**params).weights(md)
    if w.empty or w.index[-1].value // 1_000_000 != hour_open_ms:
        return None
    return w.iloc[-1].fillna(0.0), (w.iloc[-2].fillna(0.0) if len(w) > 1 else None)


class PaperLedger:
    def __init__(self, path: Path | None = None):
        self.path = path or RUNTIME_DIR / "paper.sqlite"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(self.path)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)

    def book(self, strategy: str, capital: float, params: dict) -> sqlite3.Row:
        row = self.db.execute("select * from books where strategy = ?", (strategy,)).fetchone()
        if row is None:
            self.db.execute("insert into books values (?,?,?,?,?,?)",
                            (strategy, capital, capital, time.time(), json.dumps(params), None))
            self.db.commit()
            row = self.db.execute("select * from books where strategy = ?", (strategy,)).fetchone()
        return row

    def positions(self, strategy: str) -> dict[str, float]:
        return {r["symbol"]: r["qty"] for r in
                self.db.execute("select symbol, qty from positions where strategy = ? and qty != 0", (strategy,))}

    def apply_fill(self, strategy: str, symbol: str, f: Fill, fee_rate: float) -> None:
        notional = abs(f.qty) * f.px
        fee = notional * fee_rate
        self.db.execute("update books set cash = cash - ? - ? where strategy = ?", (f.qty * f.px, fee, strategy))
        self.db.execute("insert into positions values (?,?,?) on conflict(strategy, symbol) do update set qty = qty + excluded.qty",
                        (strategy, symbol, f.qty))
        self.db.execute("insert into fills (ts, strategy, symbol, qty, px, mid, fee, slip_bps, notional) values (?,?,?,?,?,?,?,?,?)",
                        (time.time(), strategy, symbol, f.qty, f.px, f.mid, fee, f.slip_bps, notional))

    def apply_funding(self, strategy: str, symbol: str, amount: float) -> None:
        """amount > 0 = paid by us."""
        self.db.execute("update books set cash = cash - ? where strategy = ?", (amount, strategy))
        self.db.execute("insert into funding values (?,?,?,?)", (time.time(), strategy, symbol, amount))

    def mark(self, strategy: str, mids: dict[str, float]) -> tuple[float, float]:
        cash = self.db.execute("select cash from books where strategy = ?", (strategy,)).fetchone()["cash"]
        pos = self.positions(strategy)
        mtm = sum(q * mids[s] for s, q in pos.items() if s in mids)
        gross = sum(abs(q) * mids[s] for s, q in pos.items() if s in mids)
        eq = cash + mtm
        self.db.execute("insert into equity values (?,?,?,?)", (time.time(), strategy, eq, gross))
        return eq, gross

    def stats(self, strategy: str) -> dict:
        b = self.db.execute("select * from books where strategy = ?", (strategy,)).fetchone()
        if b is None:
            return {}
        f = self.db.execute("select count(*) n, avg(slip_bps) slip, sum(fee) fees, sum(notional) notional "
                            "from fills where strategy = ?", (strategy,)).fetchone()
        fund = self.db.execute("select coalesce(sum(amount), 0) from funding where strategy = ?", (strategy,)).fetchone()[0]
        eq = self.db.execute("select equity, gross from equity where strategy = ? order by ts desc limit 1", (strategy,)).fetchone()
        curve = [r[0] for r in self.db.execute("select equity from equity where strategy = ? order by ts", (strategy,))]
        peak = np.maximum.accumulate(curve) if curve else []
        dd = float(np.min(np.array(curve) / peak - 1)) if curve else 0.0
        equity = eq["equity"] if eq else b["capital"]
        return {"strategy": strategy, "capital": b["capital"], "equity": equity,
                "return": equity / b["capital"] - 1, "max_drawdown": dd, "gross": eq["gross"] if eq else 0.0,
                "days": (time.time() - b["started"]) / 86400, "fills": f["n"], "avg_slip_bps": f["slip"],
                "fees": f["fees"] or 0.0, "funding_paid": fund, "turnover": f["notional"] or 0.0,
                "started": b["started"]}

    def commit(self) -> None:
        self.db.commit()


class PaperRuntime:
    def __init__(self, settings: Settings, events: asyncio.Queue | None = None,
                 ledger: PaperLedger | None = None, kill: KillSwitch | None = None):
        self.s = settings
        p = settings.get("paper", {}) or {}
        self.capital = float(p.get("capital_usd", 1000))
        self.fee_rate = float(p.get("fee_bps", 4.5)) / 1e4
        self.min_trade_usd = float(p.get("min_trade_usd", 1.0))
        self.lookback_days = float(p.get("lookback_days", 30))
        self.events = events
        self.ledger = ledger or PaperLedger()
        self.kill = kill or KillSwitch()
        self.hl = HyperliquidAdapter(weight_per_minute=float(p.get("hl_weight_per_minute", 200)))

    async def emit(self, kind: str, text: str, **extra) -> None:
        log.info("[%s] %s", kind, text)
        if self.events is not None:
            await self.events.put({"kind": kind, "text": text, **extra})

    # ---- one hourly cycle -----------------------------------------------------
    async def cycle(self, hour_open_ms: int) -> None:
        bars = await asyncio.to_thread(aggregate_1h_from_1m, self.s.data_dir, hour_open_ms)
        if bars:
            await asyncio.to_thread(write_rows, self.s.data_dir, "candles_1h", "hyperliquid", bars)
        strategies = [r for r in Registry().list() if r["status"] == "paper"]
        ctx = await self.hl.meta_and_ctxs()
        mids = {a["symbol"]: float(a["midPx"]) for a in ctx if a.get("midPx")}
        funding = {a["symbol"]: float(a["funding"]) for a in ctx if a.get("funding") is not None}
        for row in strategies:
            try:
                await self._run_strategy(row, hour_open_ms, mids, funding)
            except Exception as e:
                log.exception("paper %s failed", row["name"])
                await self.emit("alert", f"paper runtime error in {row['name']}: {type(e).__name__}: {e}")
        self.write_summary()

    async def _run_strategy(self, row, hour_open_ms: int, mids: dict, funding: dict) -> None:
        name = row["name"]
        params = json.loads(row["params_json"] or "{}")
        book = self.ledger.book(name, self.capital, params)
        if book["last_bar"] is not None and book["last_bar"] >= hour_open_ms:
            return
        # hourly funding on open positions (HL settles every hour; ctx funding is the rate for this hour)
        for sym, qty in self.ledger.positions(name).items():
            if sym in funding and sym in mids:
                self.ledger.apply_funding(name, sym, qty * mids[sym] * funding[sym])

        sig = await asyncio.to_thread(compute_signal, row, hour_open_ms, self.lookback_days)
        if sig is None:
            await self.emit("alert", f"paper {name}: no signal row for bar {pd.Timestamp(hour_open_ms, unit='ms', tz='UTC')} (data lag?)")
            return
        target_w, prev_w = sig
        current = self.ledger.positions(name)
        killed = self.kill.engaged
        if killed:
            target_w[:] = 0.0  # kill switch: flatten
        elif current and prev_w is not None and (target_w - prev_w).abs().max() < 1e-9:
            # unchanged target: hold quantities (the backtest only pays cost when weights change)
            self.ledger.db.execute("update books set last_bar = ? where strategy = ?", (hour_open_ms, name))
            self.ledger.mark(name, mids)
            self.ledger.commit()
            return
        equity, _ = self.ledger.mark(name, mids)
        orders = {}
        for sym in set(current) | set(target_w[target_w != 0].index):
            if sym not in mids:
                continue
            tgt_qty = float(target_w.get(sym, 0.0)) * equity / mids[sym]
            dq = tgt_qty - current.get(sym, 0.0)
            if abs(dq) * mids[sym] >= self.min_trade_usd or (tgt_qty == 0 and current.get(sym)):
                orders[sym] = dq
        n_fills, slips = 0, []
        for sym, dq in orders.items():
            l2 = await self.hl.info({"type": "l2Book", "coin": sym}, weight=2)
            bids = [(float(x["px"]), float(x["sz"])) for x in l2["levels"][0]]
            asks = [(float(x["px"]), float(x["sz"])) for x in l2["levels"][1]]
            f = simulate_taker_fill(dq, bids, asks)
            if f:
                self.ledger.apply_fill(name, sym, f, self.fee_rate)
                n_fills += 1
                slips.append(f.slip_bps)
        self.ledger.db.execute("update books set last_bar = ? where strategy = ?", (hour_open_ms, name))
        eq, gross = self.ledger.mark(name, mids)
        self.ledger.commit()
        if n_fills:
            st = self.ledger.stats(name)
            await self.emit("paper", f"{name}: rebalanced {n_fills} orders, avg slip {np.mean(slips):+.2f} bps "
                                     f"| equity ${eq:,.2f} ({st['return']:+.2%} since start), gross ${gross:,.0f}")

    def write_summary(self) -> None:
        names = [r["strategy"] for r in self.ledger.db.execute("select strategy from books")]
        out = {"updated": time.time(), "capital_per_strategy": self.capital,
               "strategies": [self.ledger.stats(n) for n in names]}
        p = PROJECT_ROOT / "state" / "paper_summary.json"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(out, indent=1, default=float), encoding="utf-8")

    async def run(self) -> None:
        """Run once per hour, ~12 min after the hour (1m bars through the close are collected by then)."""
        delay_ms = int(float((self.s.get("paper", {}) or {}).get("run_minute_offset", 12)) * 60_000)
        while True:
            now = int(time.time() * 1000)
            hour_open = (now - delay_ms) // HOUR * HOUR - HOUR      # last fully closed hour
            next_run = (hour_open + 2 * HOUR) + delay_ms
            try:
                await self.cycle(hour_open)
            except Exception as e:
                log.exception("paper cycle failed")
                await self.emit("alert", f"paper cycle failed: {type(e).__name__}: {e}")
            await asyncio.sleep(max(30.0, (next_run - int(time.time() * 1000)) / 1000))
