"""Paper runtime: trades every `paper` strategy on live data and simulates fills against the REAL Hyperliquid
order book and trade tape. The point is to measure what the backtest can only assume: actual spreads/slippage,
maker fill rates and signal behaviour out of sample. Paper is the only truly out-of-sample test, so promotion to
live requires weeks of it (gate.yaml paper_min_*).

Target weights come from the signal worker (state/signals/*.json, see ops/signals.py); this process never
executes strategy code.

Execution (settings paper.execution):
  taker  buy at ask / sell at bid, walking the visible levels, taker fee.
  maker  post at our side's best price (post-only), wait `maker_wait_seconds`, count as filled the quantity that
         TRADED THROUGH our price on the real tape (strictly better than our price, so queue position does not
         matter), maker fee; the rest is taken at the then-current book. Same logic as the live executor.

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
from ..config import PROJECT_ROOT, Settings
from ..data.query import duck, range_sql
from ..pipeline.registry import Registry
from .alerts import Incident, Incidents, service_paused
from .protected import RUNTIME_DIR, KillSwitch

SIGNALS_SERVICE = "botterter-signals"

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
    liquidity: str = "taker"

    @property
    def slip_bps(self) -> float:
        return (self.px / self.mid - 1) * 1e4 * np.sign(self.qty)


STOPPED_FILE = "paper_only_stopped.json"
HIBERNATE_SUFFIX = "#hib"     # paper book of a hibernating (retired) strategy


def _stopped() -> dict:
    try:
        return json.loads((RUNTIME_DIR / STOPPED_FILE).read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def _save_stopped(d: dict) -> None:
    RUNTIME_DIR.mkdir(parents=True, exist_ok=True)
    (RUNTIME_DIR / STOPPED_FILE).write_text(json.dumps(d, indent=1), encoding="utf-8")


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


def traded_through(qty: float, post_px: float, trades: pd.DataFrame) -> float:
    """Base quantity of a resting order (+ buy at post_px / - sell) that would have filled: volume that printed
    strictly through our price. Conservative: prints AT our price are ignored (we may be behind the queue)."""
    if trades is None or trades.empty or qty == 0:
        return 0.0
    if qty > 0:
        vol = float(trades.loc[trades["px"] < post_px, "sz"].sum())
    else:
        vol = float(trades.loc[trades["px"] > post_px, "sz"].sum())
    return float(np.sign(qty) * min(abs(qty), vol))


def tape(data_dir: Path, coins: list[str], start_ms: int, end_ms: int) -> dict[str, pd.DataFrame]:
    """Trades per coin in [start, end] from the collector's lake (the WebSocket feed, flushed every ~60 s)."""
    src = range_sql(data_dir, "trades", start_ms, end_ms, "hyperliquid")
    if src is None or not coins:
        return {}
    quoted = ", ".join("'" + c.replace("'", "''") + "'" for c in coins)
    df = duck().execute(f"select symbol, px, sz from {src} t where symbol in ({quoted})").df()
    return {s: g for s, g in df.groupby("symbol")}


def aggregate_1h_from_1m(data_dir: Path, hour_open_ms: int, min_bars: int = 55) -> list[dict]:
    """Build the just-closed 1h bar for every HL symbol from collected 1m bars (no extra API weight)."""
    src = range_sql(data_dir, "candles", hour_open_ms, hour_open_ms + HOUR - 1, "hyperliquid")
    if src is None:
        return []
    df = duck().execute(f"""
        select symbol, arg_min(open, ts) as open, max(high) as high, min(low) as low,
               arg_max(close, ts) as close, sum(volume) as volume, sum(trades) as trades, count(*) as n
        from {src} t group by symbol""").df()
    return [{"ts": hour_open_ms, "symbol": r.symbol, "open": r.open, "high": r.high, "low": r.low,
             "close": r.close, "volume": r.volume, "trades": int(r.trades) if pd.notna(r.trades) else None}
            for r in df.itertuples() if r.n >= min_bars]


class PaperLedger:
    def __init__(self, path: Path | None = None):
        self.path = path or RUNTIME_DIR / "paper.sqlite"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(self.path)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)
        cols = {r[1] for r in self.db.execute("pragma table_info(fills)")}
        if "liquidity" not in cols:
            self.db.execute("alter table fills add column liquidity text default 'taker'")
            self.db.commit()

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
        self.db.execute("insert into fills (ts, strategy, symbol, qty, px, mid, fee, slip_bps, notional, liquidity) "
                        "values (?,?,?,?,?,?,?,?,?,?)",
                        (time.time(), strategy, symbol, f.qty, f.px, f.mid, fee, f.slip_bps, notional, f.liquidity))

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
        f = self.db.execute("select count(*) n, avg(slip_bps) slip, sum(fee) fees, sum(notional) notional, "
                            "count(distinct cast(ts / 3600 as integer)) rebalances, "
                            "avg(case when liquidity = 'maker' then 1.0 else 0.0 end) maker_share "
                            "from fills where strategy = ?", (strategy,)).fetchone()
        fund = self.db.execute("select coalesce(sum(amount), 0) from funding where strategy = ?", (strategy,)).fetchone()[0]
        eq = self.db.execute("select equity, gross from equity where strategy = ? order by ts desc limit 1", (strategy,)).fetchone()
        rows = self.db.execute("select ts, equity from equity where strategy = ? order by ts", (strategy,)).fetchall()
        curve = [r[1] for r in rows]
        peak = np.maximum.accumulate(curve) if curve else []
        dd = float(np.min(np.array(curve) / peak - 1)) if curve else 0.0
        equity = eq["equity"] if eq else b["capital"]
        return {"strategy": strategy, "capital": b["capital"], "equity": equity,
                "return": equity / b["capital"] - 1, "max_drawdown": dd, "gross": eq["gross"] if eq else 0.0,
                "days": (time.time() - b["started"]) / 86400, "fills": f["n"], "avg_slip_bps": f["slip"],
                "fees": f["fees"] or 0.0, "funding_paid": fund, "turnover": f["notional"] or 0.0,
                "rebalances": f["rebalances"] or 0, "maker_share": f["maker_share"],
                "started": b["started"], "daily_log_returns": daily_log_returns(rows, b["capital"])}

    def commit(self) -> None:
        self.db.commit()


def daily_log_returns(rows, capital: float, now: float | None = None) -> list[float]:
    """Log return of each COMPLETE UTC day from (ts seconds, equity) marks; the first day is measured from the
    starting capital. The current day is left out until it ends."""
    today = int((now or time.time()) // 86400)
    last: dict[int, float] = {}
    for ts, eq in rows:
        d = int(ts // 86400)
        if d < today and eq is not None and eq > 0:
            last[d] = float(eq)
    out, prev = [], float(capital)
    for d in sorted(last):
        out.append(float(np.log(last[d] / prev)))
        prev = last[d]
    return out


class PaperRuntime:
    def __init__(self, settings: Settings, events: asyncio.Queue | None = None,
                 ledger: PaperLedger | None = None, kill: KillSwitch | None = None):
        import yaml

        self.s = settings
        p = settings.get("paper", {}) or {}
        self.capital = float(p.get("capital_usd", 1000))
        self.fee_rate = float(p.get("fee_bps", 4.5)) / 1e4
        self.maker_fee_rate = float(p.get("maker_fee_bps", 1.5)) / 1e4
        self.execution = str(p.get("execution", "maker"))
        self.maker_wait_s = float(p.get("maker_wait_seconds", 120))
        self.tape_lag_s = float(p.get("tape_lag_seconds", 90))
        self.signal_wait_s = float(p.get("signal_wait_seconds", 300))
        self.min_trade_usd = float(p.get("min_trade_usd", 1.0))
        self.events = events
        self.ledger = ledger or PaperLedger()
        self.kill = kill or KillSwitch()
        self.hl = HyperliquidAdapter(weight_per_minute=float(p.get("hl_weight_per_minute", 200)))
        risk = yaml.safe_load((PROJECT_ROOT / "config" / "risk_limits.yaml").read_text(encoding="utf-8"))
        self.max_gross = float(risk.get("max_leverage", 3))
        say = lambda text: self.emit("alert", text, once=True)   # noqa: E731
        # hourly jobs without money: told when two runs in a row fail (a bug: at once)
        self.cycle_incident = Incident(say, "ペーパー運用の定時処理", "ペーパーの記録がその時間だけ欠けます（実際の注文はありません）",
                                       grace_s=3000, settle_s=0, remind_s=86400)
        self.incidents = Incidents(say, grace_s=3000, settle_s=0, remind_s=86400)

    async def emit(self, kind: str, text: str, **extra) -> None:
        log.info("[%s] %s", kind, text)
        if self.events is not None:
            await self.events.put({"kind": kind, "text": text, **extra})

    # ---- one hourly cycle -----------------------------------------------------
    async def cycle(self, hour_open_ms: int) -> None:
        from .signals import paper_rows

        strategies = paper_rows(self.s)
        if not strategies:
            return
        ctx = await self.hl.meta_and_ctxs()
        mids = {a["symbol"]: float(a["midPx"]) for a in ctx if a.get("midPx")}
        funding = {a["symbol"]: float(a["funding"]) for a in ctx if a.get("funding") is not None}
        for row in strategies:
            try:
                await self._run_strategy(row, hour_open_ms, mids, funding)
                await self.incidents.ok(row["name"])
            except Exception as e:
                await self.incidents.fail(row["name"], f"戦略 `{row['name']}` のペーパー運用", e)
        self.write_summary()

    async def _run_strategy(self, row, hour_open_ms: int, mids: dict, funding: dict) -> None:
        from .signals import SignalError, wait_for_signal

        name = row["name"]
        # hibernating (retired by the live monitor, survey proposal #6): a separate book from the retirement on,
        # so its statistics are post-retirement evidence only (signals.hibernating)
        signal_name, name = name, (f"{name}{HIBERNATE_SUFFIX}" if row["status"] == "retired" else name)
        params = json.loads(row["params_json"] or "{}")
        book = self.ledger.book(name, self.capital, params)
        if book["last_bar"] is not None and book["last_bar"] >= hour_open_ms:
            return
        # hourly funding on open positions (HL settles every hour; ctx funding is the rate for this hour)
        for sym, qty in self.ledger.positions(name).items():
            if sym in funding and sym in mids:
                self.ledger.apply_funding(name, sym, qty * mids[sym] * funding[sym])

        try:
            sig = await wait_for_signal(signal_name, hour_open_ms, self.max_gross, self.signal_wait_s)
        except SignalError as e:
            self.ledger.commit()
            if service_paused(SIGNALS_SERVICE):      # no signals on purpose: the ops monitor said so once
                log.info("paper %s: no signal, %s is paused: %s", name, SIGNALS_SERVICE, e)
                return
            await self.incidents.fail(f"signal:{name}", f"戦略 `{name}` のペーパー用シグナルの取得", e,
                                      "この戦略のペーパー運用は止まっています。botterter-signals サービスを確認してください",
                                      hard_grace_s=3000)
            return
        await self.incidents.ok(f"signal:{name}")
        stop_now = False
        if row["status"] == "rejected":         # human paper-only exception: the signal must be the pinned code
            from .signals import paper_only_cfg

            pc = paper_only_cfg(self.s).get(name) or {}
            pin = pc.get("code_hash")
            if not pin or sig["code_hash"] != pin:
                self.ledger.commit()
                await self.emit("alert", f"⚠ ペーパー限定の `{name}` を見送りました: 戦略コード（{sig['code_hash']}）が登録時の"
                                         f"もの（{pin}）と違います。")
                return
            # pre-registered stop (2026-12-12): paper drawdown beyond stop_drawdown ends the exception (flatten once)
            stopped = _stopped()
            if name in stopped:
                self.ledger.commit()
                return
            lim = pc.get("stop_drawdown")
            dd = self.ledger.stats(name).get("max_drawdown", 0.0)
            if lim is not None and dd <= -abs(float(lim)):
                stop_now = True
                stopped[name] = {"ts": time.time(), "max_drawdown": dd}
                _save_stopped(stopped)
                await self.emit("alert", f"⏹ ペーパー限定の `{name}` を終了しました: ドローダウン {dd:.1%} が事前登録の停止線 "
                                         f"{-abs(float(lim)):.1%} を超えました（config の paper.human_paper_only から"
                                         f"外してください）。")
        target_w, prev_w = sig["weights"], sig["prev_weights"]
        if stop_now:
            target_w, prev_w = pd.Series(dtype=float), None
        current = self.ledger.positions(name)
        if self.kill.engaged:
            target_w = pd.Series(dtype=float)  # kill switch: flatten
        elif current and prev_w is not None and target_w.sub(prev_w, fill_value=0.0).abs().max() < 1e-9:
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
        fills = await self.execute(orders)
        for sym, f in fills:
            self.ledger.apply_fill(name, sym, f, self.maker_fee_rate if f.liquidity == "maker" else self.fee_rate)
        self.ledger.db.execute("update books set last_bar = ? where strategy = ?", (hour_open_ms, name))
        eq, gross = self.ledger.mark(name, mids)
        self.ledger.commit()
        if fills:
            st = self.ledger.stats(name)
            slips = [f.slip_bps for _, f in fills]
            mk = sum(1 for _, f in fills if f.liquidity == "maker")
            from .report_text import previous_balance, trade_report

            prev = previous_balance(f"paper:{name}", eq)
            await self.emit("paper", trade_report(
                "paper", f"戦略 `{name}`：{len(orders)}銘柄をリバランス",
                None if prev is None else eq - prev, "前回のリバランスから" if prev is not None else "前回の記録なし",
                eq, start=st["capital"],
                extra=[f"約定 {len(fills)}件（うち指値 {mk}件）、平均スリッページ {np.mean(slips):+.2f} bps、"
                       f"建玉 ${gross:,.0f}"]))

    async def _book(self, sym: str) -> tuple[list, list]:
        l2 = await self.hl.info({"type": "l2Book", "coin": sym}, weight=2)
        return ([(float(x["px"]), float(x["sz"])) for x in l2["levels"][0]],
                [(float(x["px"]), float(x["sz"])) for x in l2["levels"][1]])

    async def execute(self, orders: dict[str, float]) -> list[tuple[str, Fill]]:
        out: list[tuple[str, Fill]] = []
        if not orders:
            return out
        if self.execution != "maker":
            for sym, dq in orders.items():
                bids, asks = await self._book(sym)
                f = simulate_taker_fill(dq, bids, asks)
                if f:
                    out.append((sym, f))
            return out
        # maker: post every order at our best price, wait, read what traded through on the real tape
        posted = {}
        t0 = int(time.time() * 1000)
        for sym, dq in orders.items():
            bids, asks = await self._book(sym)
            if not bids or not asks:
                continue
            posted[sym] = (dq, bids[0][0] if dq > 0 else asks[0][0], (bids[0][0] + asks[0][0]) / 2)
        await asyncio.sleep(self.maker_wait_s)
        t1 = int(time.time() * 1000)
        await asyncio.sleep(self.tape_lag_s)                 # let the collector flush the tape of the window
        tp = await asyncio.to_thread(tape, self.s.data_dir, list(posted), t0, t1)
        for sym, (dq, px, mid) in posted.items():
            got = traded_through(dq, px, tp.get(sym))
            if got:
                out.append((sym, Fill(qty=got, px=px, mid=mid, liquidity="maker")))
            rest = dq - got
            if abs(rest) * px >= max(self.min_trade_usd, 0.01) or (abs(rest) > 0 and abs(got) < 1e-12 and dq):
                bids, asks = await self._book(sym)
                f = simulate_taker_fill(rest, bids, asks)
                if f:
                    out.append((sym, f))
        return out

    def write_summary(self) -> None:
        names = [r["strategy"] for r in self.ledger.db.execute("select strategy from books")]
        out = {"updated": time.time(), "capital_per_strategy": self.capital, "execution": self.execution,
               "strategies": [self.ledger.stats(n) for n in names]}
        p = PROJECT_ROOT / "state" / "paper_summary.json"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(out, indent=1, default=float), encoding="utf-8")

    async def run(self) -> None:
        """Run once per hour, after the signal worker (HH:11) has written this hour's signals."""
        delay_ms = int(float((self.s.get("paper", {}) or {}).get("run_minute_offset", 13)) * 60_000)
        while True:
            now = int(time.time() * 1000)
            hour_open = (now - delay_ms) // HOUR * HOUR - HOUR      # last fully closed hour
            next_run = (hour_open + 2 * HOUR) + delay_ms
            try:
                await self.cycle(hour_open)
                await self.cycle_incident.ok()
            except Exception as e:
                await self.cycle_incident.fail(e)
            await asyncio.sleep(max(30.0, (next_run - int(time.time() * 1000)) / 1000))
