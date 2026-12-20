"""The FX engine (stage 3; human decisions 2026-12-18): every strategy in strategies/fx/ trades on ONE MT5 account,
from swing (D1, H4) and day (H1 .. M5) now to scalping later, with portfolio Kelly money management.

`botterter fx engine` runs this loop every `engine.poll_s` seconds (wiki/markets/mt5.md, "Engine"):
1. A bar of a strategy's timeframe closed (server clock) and the data has a new bar -> the strategy's closed bars from
   the bridge -> weights() -> new unlevered targets. Its shadow return since its previous decision (its own targets
   over its own bars, minus half the spread on every change) is booked: the evaluation series, independent of money.
   A bar that is not there yet is retried for `decide_retry_s` after the close (the terminal's history can lag).
2. Hourly: the symbols' covariance (EWMA of H1 returns), lot specs and instrument leverage, and the strategy folders
   (a changed file is a new version and starts afresh) with the FX gate's verdicts (state/fx_registry.sqlite), which
   decide each version's lane (fx/lab.py, human decision 2026-12-18): the main engine trades versions that passed
   the gate (at the gate's params), the plumbing seeds and human-promoted lab files; the lab engine (`--lane lab`, a
   second demo account, state/fx/lab/) trades everything else and writes the lab's evaluation. Without a lab
   (lab.bridge null) the main engine trades every file and skips versions the gate failed (engine.trade_rejected).
3. Allocation (fx/allocator.py): main = Kelly multiplier per strategy from its Sharpe (gate x haircut, or the probe
   Sharpe on demo for a never-gated file) and the current risk of what it holds; lab = the same fixed leverage for
   every strategy (lab.strategy_leverage); then the account caps -> target notional -> target lots per symbol.
4. Every cycle: the account's positions under the engine's magic number are reconciled with the target lots
   (fx/execution.py). A symbol waits when its quote is stale (market closed), its spread is abnormal, the clock is in
   the rollover window, or its last order failed less than retry_after_s ago. New tickets carry a server-side
   catastrophe stop; a ticket that disappears without the engine closing it (that stop, a broker stop-out) keeps its
   symbol flat until a strategy holding it decides again (no re-entry into the move that hit the stop).
   Economic releases (fx/calendar.py, mql5/BotterterCalendar.mq5): from event_before_min before to event_after_min
   after a release of importance >= event_min_importance, a symbol with that currency is held at most at event_scale x
   its target and never increased; the targets come back after the window. A missing or stale calendar turns this
   rule off and says so (status, log, events).
5. Guards: a strategy whose attributed loss reaches strategy_loss_limit x the equity it started with (lab: x its
   sleeve, strategy_leverage x that equity) is disabled; the account at account_stop_frac of its start equity is
   flattened and the engine stops opening (`fx engine --resume`, with `--lane lab` for the lab).

Attribution is a model: a strategy's P&L = its levered share of each symbol (after the caps) x the symbol's return;
fills, lot rounding and netting between strategies make the account differ (the account is in `marks`).

Strategy code runs inside this process, which can reach the bridge: acceptable while the bridge refuses everything but
demo accounts (stage 3). Real money (stage 4) needs the code split the HL runtime has (wiki/markets/mt5.md).
"""
from __future__ import annotations

import json
import logging
import math
import sqlite3
import time
from collections import defaultdict, deque
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from .. import memstat
from ..fsutil import replace_atomic
from .allocator import HOURS_PER_YEAR, Caps, SymInfo, combine, ewma_cov, fixed_multipliers, multipliers
from .calendar import ROLLING, affected, event_scale_for, files_dir, load_rolling, upcoming, window_target, windows
from .client import FxBridge, FxBridgeError
from .execution import LotSpec, catastrophe_stop, net_position, plan, target_lots
from .lab import LAB, MAIN, candidates, evaluate, lab_on, lane_of, write_eval
from .servertime import server_to_utc_ms, utc_to_server_s
from .settings import TIMEFRAMES_S
from .strategy import FxBars, LoadedStrategy, StrategyError, bar_ms, last_weights, load
from .symbols import asset_class, canonical, symbol_map

log = logging.getLogger(__name__)
RETCODE_DONE = 10009
DAY_S = 86400
DECIDED, NO_BAR, FAILED = "decided", "no_bar", "failed"


def entries(old: pd.Series | None, new: pd.Series) -> int:
    """Trades in a decision: symbols that go from flat to a position or reverse it (the lab counts them)."""
    prev = (old if old is not None else pd.Series(dtype=float)).reindex(new.index).fillna(0.0)
    o, n = np.sign(prev.to_numpy(dtype=float)), np.sign(new.to_numpy(dtype=float))
    return int(((n != 0) & (n != o)).sum())


class Ledger:
    """state/fx/engine.sqlite: strategy versions, decisions, shadow returns, orders, account marks, stop events."""

    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.con = sqlite3.connect(path)
        self.con.executescript("""
            create table if not exists strategies (name text, version text, status text, started_ms integer,
                start_equity real, cum_pnl real default 0, errors integer default 0, reason text,
                primary key (name, version));
            create table if not exists decisions (ts integer, name text, version text, tf text, weights text);
            create table if not exists shadow (ts integer, name text, version text, ret real, lev_ret real,
                pnl real);
            create table if not exists orders (ts integer, symbol text, kind text, side text, volume real,
                price real, bid real, ask real, ticket integer, retcode integer, comment text);
            create table if not exists marks (ts integer, balance real, equity real, margin real,
                margin_level real, gross real);
            create table if not exists events (ts integer, kind text, symbol text, detail text);
        """)
        cols = {r[1] for r in self.con.execute("pragma table_info(strategies)")}
        if "trades" not in cols:                 # entries and reversals (added 2026-12-18 for the lab's judging)
            self.con.execute("alter table strategies add column trades integer default 0")
        self.con.commit()

    def x(self, sql: str, args=()) -> None:
        self.con.execute(sql, args)
        self.con.commit()

    def strategy_row(self, name: str, version: str) -> dict | None:
        r = self.con.execute("select status, started_ms, start_equity, cum_pnl, errors, reason, trades from "
                             "strategies where name = ? and version = ?", (name, version)).fetchone()
        return None if r is None else dict(zip(("status", "started_ms", "start_equity", "cum_pnl", "errors",
                                                "reason", "trades"), r))

    def close(self) -> None:
        self.con.close()


@dataclass
class Book:
    """One strategy version in the engine."""
    ls: LoadedStrategy
    status: str = "active"                      # active | disabled | rejected (by the FX gate; in memory only)
    w: pd.Series | None = None                  # unlevered targets after its last decision
    levw: pd.Series | None = None               # its levered share of the account after the last allocation
    last_bar: int = 0                           # open ts (UTC ms) of the last bar it decided on
    last_close: pd.Series | None = None         # its symbols' closes at that bar (shadow returns)
    equity_then: float = 0.0
    boundary: int = -1                          # last bar boundary (server clock) handled
    f: float = 0.0                              # Kelly multiplier of its full book (sum |w| = 1)
    conviction: float = 0.0                     # its sum |w|, capped at 1: the share of the full size it holds
    sigma: float = 0.0                          # volatility of its full book at leverage 1
    errors: int = 0
    gate_sharpe: float | None = None            # the FX gate's out-of-sample Sharpe of this exact file (PASS only)


class Engine:
    def __init__(self, cfg: dict, limits: dict, bridge: FxBridge, root: Path, now_ms=None, sleep=time.sleep,
                 clock=time.monotonic, lane: str = MAIN):
        if lane not in (MAIN, LAB):
            raise ValueError(f"lane must be {MAIN} or {LAB}, got {lane!r}")
        self.cfg, self.lim, self.br, self.root = cfg, limits, bridge, Path(root)
        self.lane = lane
        self.lab = cfg["lab"]
        if lane == LAB:
            if not lab_on(cfg):
                raise ValueError("config/fx.yaml lab.bridge is not set: there is no lab account")
            self.e = {**cfg["engine"], "bridge": self.lab["bridge"], "magic": self.lab["magic"]}
            self.state_dir = self.root / "state" / "fx" / "lab"
        else:
            self.e = cfg["engine"]
            self.state_dir = self.root / "state" / "fx"
        self.cal_bridge = cfg["engine"]["bridge"] or bridge.name     # the lab reads the main terminal's calendar
        self.rule = cfg["server_time"]
        self.prefix = f"{cfg.get('comment_prefix', 'botterter')}:{'lab' if lane == LAB else 'eng'}"
        self.magic = int(self.e["magic"])
        self.now_ms = now_ms or (lambda: int(time.time() * 1000))
        self.sleep, self.clock = sleep, clock
        self.ledger = Ledger(self.state_dir / "engine.sqlite")
        self.state = self._load_state()
        self.books: dict[str, Book] = {}
        self.sym_map: dict[str, str] = {}           # canonical -> mt5 name
        self.specs: dict[str, LotSpec] = {}
        self.info: dict[str, SymInfo] = {}
        self.cov: pd.DataFrame = pd.DataFrame()
        self.account_ccy = "JPY"
        self.targets: dict[str, float] = {k: float(v) for k, v in (self.state.get("targets") or {}).items()}
        self.target_notional: dict[str, float] = {}
        self.targets_slow: dict[str, float] = {}   # lots of the targets that come from H4 / D1 books (release rule)
        self.tickets: dict[str, str] = dict(self.state.get("tickets") or {})     # ticket -> canonical symbol
        self.closed_by_us: set[int] = set()
        self.stopped_syms: dict[str, int] = dict(self.state.get("stopped_syms") or {})
        self.spreads: dict[str, deque] = defaultdict(lambda: deque(maxlen=500))
        self.backoff: dict[str, float] = {}
        self.last_refresh: float | None = None
        self.errors: deque = deque(maxlen=20)
        self.cal: pd.DataFrame | None = None        # the rolling economic calendar (fx/calendar.py)
        self.cal_path: Path | None = None
        self.cal_mtime: float | None = None
        self.cal_loaded: float | None = None
        self.cal_state = "not read"                 # on | missing | stale | unreadable
        self.event_hold: dict[str, list[str]] = {}  # symbol -> currencies whose release window holds it now
        self.windows_seen: set[int] = set()
        self.noted: set[str] = set()

    # ------------------------------------------------------------------ state
    def _load_state(self) -> dict:
        try:
            return json.loads((self.state_dir / "engine_state.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def _write_json(self, name: str, obj) -> None:
        p = self.state_dir / name
        tmp = p.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(obj, indent=1, default=float), encoding="utf-8")
        replace_atomic(tmp, p)

    def _save_state(self) -> None:
        self.state["targets"] = self.targets
        self.state["tickets"] = self.tickets
        self.state["stopped_syms"] = self.stopped_syms
        self.state["books"] = {n: {"version": b.ls.version, "last_bar": b.last_bar,
                                   "w": None if b.w is None else b.w.to_dict(),
                                   "last_close": None if b.last_close is None else b.last_close.to_dict(),
                                   "equity_then": b.equity_then}
                               for n, b in self.books.items()}
        self._write_json("engine_state.json", self.state)

    def _event(self, kind: str, symbol: str | None, detail: str) -> None:
        self.ledger.x("insert into events values (?, ?, ?, ?)", (self.now_ms(), kind, symbol, detail))

    def _error(self, msg: str) -> None:
        log.warning("%s", msg)
        self.errors.append({"ts": self.now_ms(), "msg": msg})

    # ------------------------------------------------------------------ periodic refresh
    def refresh(self, equity: float, positions: list[dict]) -> None:
        """Strategy files, symbol map, lot specs, instrument leverage and covariance (hourly)."""
        sc = self.cfg["symbols"]
        self.sym_map = symbol_map(self.br.symbols(), sc["suffixes"])
        verdicts = self._verdicts()
        self._load_books(equity, verdicts)
        if self.lane == MAIN:
            self._apply_gate(verdicts)               # before `used`: a rejected version needs no specs or covariance
        inv = {v: k for k, v in self.sym_map.items()}
        used = {s for b in self.books.values() if b.status == "active" for s in b.ls.symbols if s in self.sym_map}
        held = {inv[p["symbol"]] for p in positions if p["magic"] == self.magic and p["symbol"] in inv}
        need = sorted(used | held)                   # held: positions of a removed strategy must still be closed
        if need:
            for d in self.br.specs([self.sym_map[s] for s in need]):
                s = canonical(d["name"], sc["suffixes"])
                if not (d.get("price") and d.get("notional_1lot") and d.get("margin_1lot")):
                    continue
                self.specs[s] = LotSpec(d["name"], float(d["notional_1lot"]), float(d["price"]),
                                        float(d["volume_min"]), float(d["volume_step"]), float(d["volume_max"]),
                                        int(d["digits"]), float(d["point"]), int(d.get("trade_stops_level") or 0))
                self.info[s] = SymInfo(asset_class(s, d.get("path") or "", d.get("trade_calc_mode"),
                                                   d.get("currency_base") or "", sc["class_overrides"]),
                                       d.get("currency_base") or "", d.get("currency_profit") or "",
                                       float(d["notional_1lot"]) / float(d["margin_1lot"]))
        self.cov = self._covariance(sorted(used & set(self.specs)))
        self.last_refresh = self.clock()
        if self.lane == LAB:
            try:                                      # the lab's judging (fx/lab.py): state/fx/lab, reports/fx_lab.md
                write_eval(evaluate(self.ledger.con, self.cfg, self.now_ms(),
                                    {n: b.ls.version for n, b in self.books.items()}), self.root)
            except Exception as e:  # noqa: BLE001 - the evaluation must not stop trading
                self._error(f"lab evaluation: {e!r}")

    def _verdicts(self) -> dict:
        try:
            from .gate import gate_verdicts
            return gate_verdicts(self.root)
        except Exception as e:  # noqa: BLE001 - a broken registry must not stop trading; unvalidated then
            self._error(f"fx registry: {e!r}")
            return {}

    def _note(self, msg: str) -> None:
        if msg not in self.noted:
            self.noted.add(msg)
            self._error(msg)

    def _apply_gate(self, val: dict) -> None:
        """Main lane. A strategy whose exact file version passed the FX gate (state/fx_registry.sqlite) trades the
        gate's params at the gate's out-of-sample Sharpe; a never-gated version (a seed, a promoted lab file) trades
        at the probe Sharpe with its PARAMS. Without a lab, a version the gate failed or its reviewer rejected is not
        traded (status 'rejected', unless engine.trade_rejected); with a lab it trades there instead."""
        skip_rejected = not self.e.get("trade_rejected", False)
        for n, b in self.books.items():
            v = val.get(n)
            mine = bool(v) and str(v["code_hash"]).startswith(b.ls.version)     # a verdict on THIS file version
            ok = mine and v["validated"]
            rejected = mine and not ok and skip_rejected
            sharpe = float(v["sharpe"]) if ok else None
            if rejected and b.status == "active":
                b.status, b.w, b.levw = "rejected", None, None   # in memory only: a new version starts active
                self._event("gate", None, f"{n} v{b.ls.version}: the FX gate rejected this version "
                                          f"({v['status']}): not traded")
            elif not rejected and b.status == "rejected":
                b.status = "active"
            if sharpe != b.gate_sharpe:
                cls = type(b.ls.strategy)
                b.ls.strategy = cls(**(v.get("params") or {})) if ok else cls()
                self._event("gate", None, f"{n} v{b.ls.version}: " + (
                    f"validated, Sharpe {sharpe:.2f}, params {v.get('params')}" if ok else "unvalidated (probe)"))
                b.gate_sharpe = sharpe

    def _load_books(self, equity: float, verdicts: dict) -> None:
        """The strategy files of this lane (fx/lab.py lane_of): a changed file is a new version; a file that left
        the lane (deleted, passed the gate, changed) loses its book and its exposure."""
        seen = set()
        cands, notes = candidates(self.root, self.cfg)
        for msg in notes:
            self._note(msg)
        cap = int(self.lab["max_strategies"]) if self.lane == LAB else None
        active = sum(1 for b in self.books.values() if b.status == "active")
        for c in cands:
            if lane_of(c, self.cfg, verdicts) != self.lane:
                continue
            old = self.books.get(c.name)
            if old is not None and old.ls.version == c.version:
                seen.add(c.name)
                continue
            if cap is not None and old is None and active >= cap:
                self._note(f"lab full ({cap} strategies, lab.max_strategies): {c.name} v{c.version} waits")
                continue
            try:
                ls = load(c.path)
            except StrategyError as e:
                self._error(f"load {c.path.name}: {e}")
                continue
            seen.add(ls.name)
            row = self.ledger.strategy_row(ls.name, ls.version)
            if row is None:
                self.ledger.x("insert into strategies (name, version, status, started_ms, start_equity) values "
                              "(?, ?, 'active', ?, ?)", (ls.name, ls.version, self.now_ms(), equity))
                row = self.ledger.strategy_row(ls.name, ls.version)
            b = Book(ls, status=row["status"], errors=row["errors"] or 0, equity_then=equity)
            st = (self.state.get("books") or {}).get(ls.name) or {}
            if st.get("version") == ls.version and b.status == "active":   # a restart continues where it stopped
                b.last_bar = int(st.get("last_bar") or 0)
                b.w = pd.Series(st["w"], dtype=float) if st.get("w") else None
                b.last_close = pd.Series(st["last_close"], dtype=float) if st.get("last_close") else None
                b.equity_then = float(st.get("equity_then") or equity)
            missing = [s for s in ls.symbols if s not in self.sym_map]
            if missing and b.status == "active":
                self._disable(b, f"symbols not at this broker: {missing}")
            log.info("strategy %s version %s (%s lane): %s (%s, %d symbols)", ls.name, ls.version, self.lane,
                     b.status, ls.tf, len(ls.symbols))
            if b.status == "active" and (old is None or old.status != "active"):
                active += 1
            self.books[ls.name] = b
        for n in [n for n in self.books if n not in seen]:           # file deleted: its exposure goes
            log.info("strategy %s removed", n)
            del self.books[n]

    def _covariance(self, syms: list[str]) -> pd.DataFrame:
        n = int(self.e["cov_bars"])
        rets = {}
        for s in syms:
            try:
                d = self._bars(s, "H1", n)
            except FxBridgeError as e:
                if e.status is None or e.status == 503:
                    raise
                self._error(f"H1 bars {s}: {e}")
                continue
            if len(d) > 2:
                rets[s] = d.set_index("ts")["close"]
        if not rets:
            return pd.DataFrame()
        r = pd.DataFrame(rets).sort_index().pct_change(fill_method=None).iloc[1:]
        return ewma_cov(r, float(self.e["cov_halflife_h"])) * HOURS_PER_YEAR

    # ------------------------------------------------------------------ bars
    def _bars(self, sym: str, tf: str, n: int) -> pd.DataFrame:
        """The last n closed bars of a symbol: ts (UTC ms, bar open), open, high, low, close, spread_price, volume
        (MT5's tick volume)."""
        now = self.now_ms()
        span_s = min(int(n * TIMEFRAMES_S[tf] * 3) + 4 * DAY_S, 3 * 365 * DAY_S)
        to_s = utc_to_server_s(now, self.rule) + 60
        rows = self.br.rates(self.sym_map[sym], tf, to_s - span_s, to_s)
        cols = ["ts", "open", "high", "low", "close", "spread_price", "volume"]
        if not rows:
            return pd.DataFrame(columns=cols)
        d = pd.DataFrame(rows)
        d["ts"] = server_to_utc_ms(d["time"].to_numpy(dtype="int64") * 1000, self.rule)
        d = d[d["ts"] + bar_ms(tf) <= now].copy()
        point = self.specs[sym].point if sym in self.specs else 0.0
        d["spread_price"] = d["spread"].astype(float) * point
        d["volume"] = d["tick_volume"].astype(float) if "tick_volume" in d.columns else np.nan
        return d[cols].tail(n).reset_index(drop=True)

    # ------------------------------------------------------------------ decisions
    def decide(self, b: Book, equity: float) -> str:
        """New targets for a strategy if its timeframe has a new closed bar: DECIDED, NO_BAR or FAILED."""
        ls = b.ls
        try:
            rows = {s: self._bars(s, ls.tf, ls.strategy.LOOKBACK) for s in ls.symbols}
            bars = FxBars.from_rows(ls.tf, rows)
            if bars.close.empty or int(bars.index[-1]) <= b.last_bar:
                return NO_BAR
            bars.extra = {tf: FxBars.from_rows(tf, {s: self._bars(s, tf, n) for s in ls.symbols})
                          for tf, n in ls.extra_tfs.items()}
        except KeyError as e:                                # the broker no longer lists a symbol
            self._disable(b, f"symbol {e} is no longer listed")
            return FAILED
        except FxBridgeError as e:
            if e.status is None or e.status == 503:          # the terminal is down: the whole cycle waits
                raise
            self._error(f"{ls.name} bars: {e}")
            return NO_BAR
        try:
            w = last_weights(ls, bars)
        except Exception as e:  # noqa: BLE001 - a broken strategy must not stop the others
            b.errors += 1
            self.ledger.x("update strategies set errors = ? where name = ? and version = ?",
                          (b.errors, ls.name, ls.version))
            self._error(f"{ls.name}: {e!r}")
            if b.errors >= int(self.e["max_strategy_errors"]):
                self._disable(b, f"{b.errors} errors, last {e!r}")
            return FAILED
        close = bars.close.ffill().iloc[-1].reindex(ls.symbols)
        if b.w is not None and b.last_close is not None:
            self._book_shadow(b, w, close, bars)
            if b.status != "active":                         # its loss limit was reached: the allocation drops it
                return DECIDED
        n = entries(b.w, w)
        if n:
            self.ledger.x("update strategies set trades = coalesce(trades, 0) + ? where name = ? and version = ?",
                          (n, ls.name, ls.version))
        b.w, b.last_close, b.last_bar, b.equity_then = w, close, int(bars.index[-1]), equity
        self.ledger.x("insert into decisions values (?, ?, ?, ?, ?)",
                      (b.last_bar, ls.name, ls.version, ls.tf, json.dumps({k: round(v, 6) for k, v in w.items()})))
        for s in ls.symbols:                                 # a fresh decision lifts a stop-out pause
            if self.stopped_syms.pop(s, None) is not None:
                self._event("resume", s, f"{ls.name} decided again")
        return DECIDED

    def _book_shadow(self, b: Book, w_new: pd.Series, close: pd.Series, bars: FxBars) -> None:
        r = (close / b.last_close.reindex(close.index) - 1).replace([np.inf, -np.inf], np.nan).fillna(0.0)
        if bars.spread.empty:
            half = pd.Series(0.0, index=close.index)
        else:
            half = (bars.spread.ffill().iloc[-1].reindex(close.index) / close / 2).fillna(0.0)
        w_old = b.w.reindex(close.index).fillna(0.0)
        ret = float((w_old * r).sum() - ((w_new.reindex(close.index).fillna(0.0) - w_old).abs() * half).sum())
        lev = b.levw.reindex(close.index).fillna(0.0) if b.levw is not None else pd.Series(0.0, index=close.index)
        lev_ret = float((lev * r).sum())
        pnl = lev_ret * b.equity_then
        self.ledger.x("insert into shadow values (?, ?, ?, ?, ?, ?)",
                      (int(bars.index[-1]), b.ls.name, b.ls.version, ret, lev_ret, pnl))
        self.ledger.x("update strategies set cum_pnl = cum_pnl + ? where name = ? and version = ?",
                      (pnl, b.ls.name, b.ls.version))
        row = self.ledger.strategy_row(b.ls.name, b.ls.version)
        # main: of the equity it started with; lab: of its own sleeve (strategy_leverage x that equity)
        base = (row or {}).get("start_equity") or 0.0
        if self.lane == LAB:
            base *= float(self.lab["strategy_leverage"])
        if base and row["cum_pnl"] <= -self.lim["strategy_loss_limit"] * base:
            self._disable(b, f"attributed loss {row['cum_pnl']:,.0f} reached strategy_loss_limit "
                             f"({self.lim['strategy_loss_limit']:.0%} of {base:,.0f})")

    def _sharpe(self, b: Book) -> float:
        """A strategy that passed the FX gate: its out-of-sample Sharpe x sharpe_haircut; any other: the probe Sharpe
        (demo only)."""
        if b.gate_sharpe is not None:
            return max(b.gate_sharpe, 0.0) * self.lim["sharpe_haircut"]
        return self.lim["probe_sharpe"]

    def _disable(self, b: Book, reason: str) -> None:
        b.status, b.w, b.levw = "disabled", None, None
        self.ledger.x("update strategies set status = 'disabled', reason = ? where name = ? and version = ?",
                      (reason, b.ls.name, b.ls.version))
        self._event("disable", None, f"{b.ls.name}: {reason}")
        self._error(f"{b.ls.name} disabled: {reason}")

    # ------------------------------------------------------------------ allocation
    def allocate(self, equity: float) -> None:
        live = {n: b for n, b in self.books.items() if b.status == "active" and b.w is not None}
        syms = sorted({s for b in live.values() for s in b.w.index if s in self.info})
        no_cov = self.cov.empty and self.lane == MAIN        # Kelly needs the covariance; the lab's fixed size not
        if self.state.get("stopped") or not live or not syms or no_cov or equity <= 0:
            self.targets = {s: 0.0 for s in self.targets}
            self.target_notional = {}
            self.targets_slow = {}
            for b in self.books.values():
                b.levw = None
            return
        W = pd.DataFrame({n: b.w.reindex(syms).fillna(0.0) for n, b in live.items()}).T
        if self.lane == LAB:
            m, f_full, conv = fixed_multipliers(W, float(self.lab["strategy_leverage"]))
        else:
            sr = pd.Series({n: self._sharpe(b) for n, b in live.items()})
            m, f_full, conv = multipliers(W, sr, self.cov, k=self.lim["kelly_fraction"])
        caps = Caps(self.lim["max_gross_leverage"], self.lim["max_symbol_leverage"],
                    self.lim["max_currency_leverage"], self.lim["min_margin_level_pct"])
        x, scale = combine(W, m, equity, caps, self.info, self.account_ccy)
        S = self.cov.reindex(index=syms, columns=syms).fillna(0.0).to_numpy()
        for n, b in live.items():
            g = float(W.loc[n].abs().sum())
            uv = W.loc[n].to_numpy() / (g if g > 0 else 1.0)          # the full book (sum |w| = 1)
            b.f, b.conviction = float(f_full[n]), float(conv[n])
            b.sigma = float(math.sqrt(max(uv @ S @ uv, 0.0)))
            b.levw = W.loc[n].reindex(scale.index).fillna(0.0) * float(m[n]) * scale
        for s in self.stopped_syms:                        # paused after a stop-out: flat until a fresh decision
            if s in x.index:
                x[s] = 0.0
        self.target_notional = {s: float(v) for s, v in x.items()}
        # the part of each target that H4 / D1 books hold: kept through release windows (event_scale_slow)
        slow_books = [b for b in live.values() if event_scale_for(self.lim, b.ls.tf) != float(self.lim["event_scale"])]
        x_slow = pd.Series(0.0, index=x.index)
        for b in slow_books:
            if b.levw is not None:
                x_slow = x_slow.add(b.levw.reindex(x.index).fillna(0.0) * equity, fill_value=0.0)
        for s in self.stopped_syms:
            if s in x_slow.index:
                x_slow[s] = 0.0
        quotes = self._quotes(list(x.index))
        tl = {s: 0.0 for s in self.targets}
        ts = {}
        for s, v in x.items():
            q = quotes.get(s)
            if s in self.specs and q and q["bid"] > 0 and q["ask"] > 0:
                mid = (q["bid"] + q["ask"]) / 2
                tl[s] = target_lots(v, self.specs[s], mid)
                if x_slow.get(s, 0.0):
                    ts[s] = target_lots(float(x_slow[s]), self.specs[s], mid)
        self.targets = tl
        self.targets_slow = ts

    # ------------------------------------------------------------------ execution
    def _quotes(self, syms: list[str]) -> dict[str, dict]:
        names = {self.sym_map[s]: s for s in syms if s in self.sym_map}
        return {names[q["symbol"]]: q for q in (self.br.quotes(list(names)) if names else [])}

    def _tradable(self, sym: str, q: dict | None, now: int) -> str | None:
        if q is None or not (q["bid"] > 0 and q["ask"] > q["bid"]):
            return "no quote"
        now_server_ms = utc_to_server_s(now, self.rule) * 1000
        if now_server_ms - int(q["time_msc"]) > float(self.e["quote_stale_s"]) * 1000:
            return "market closed (stale quote)"
        sp = self.spreads[sym]
        spread = q["ask"] - q["bid"]
        if len(sp) >= int(self.e["spread_guard_min_samples"]) and \
                spread > float(self.e["spread_guard_mult"]) * float(np.median(sp)):
            return f"spread {spread:g} > {self.e['spread_guard_mult']} x median"
        before, after = self.e["rollover_quiet_min"]
        tod = (now_server_ms // 1000) % DAY_S
        if tod >= DAY_S - before * 60 or tod < after * 60:
            return "rollover window"
        if self.backoff.get(sym, 0.0) > self.clock():
            return "retry later"
        return None

    # ------------------------------------------------------------------ economic calendar
    def _calendar(self) -> pd.DataFrame | None:
        """The rolling calendar, re-read every calendar_refresh_min; None while it is missing, unreadable or older
        than calendar_stale_h (the export stopped): the event rule is then off, which the status and the log say."""
        if self.cal_loaded is None or self.clock() - self.cal_loaded >= float(self.e["calendar_refresh_min"]) * 60:
            self.cal_loaded = self.clock()
            try:
                p = self.e.get("calendar_file")
                self.cal_path = (Path(p) if Path(p).is_absolute() else self.root / p) if p else \
                    files_dir(self.cfg, self.cal_bridge) / ROLLING
                self.cal, self.cal_mtime = load_rolling(self.cfg, self.cal_bridge, self.cal_path)
                state = "missing" if self.cal is None else "on"
            except Exception as e:  # noqa: BLE001 - a bad file turns the rule off; trading goes on and says so
                self.cal, self.cal_mtime, state = None, None, "unreadable"
                log.warning("calendar %s: %r", self.cal_path, e)
            if state == "on" and self.now_ms() / 1000 - self.cal_mtime > float(self.e["calendar_stale_h"]) * 3600:
                state = "stale"
            if state != self.cal_state:
                if state != "on":
                    self._error(f"economic calendar {state} ({self.cal_path}): the event rule is OFF until the "
                                "MQL5 service BotterterCalendar writes it again")
                self._event("calendar", None, f"{self.cal_state} -> {state}")
                self.cal_state = state
        return self.cal if self.cal_state == "on" else None

    def _event_hold(self, now: int) -> dict[str, list[str]]:
        """Symbols inside a release window -> the releases' currencies (config/fx_risk_limits.yaml event_*)."""
        win = windows(self._calendar(), now, int(self.lim["event_min_importance"]),
                      int(self.lim["event_before_min"] * 60_000), int(self.lim["event_after_min"] * 60_000))
        for r in win.itertuples(index=False):
            if int(r.value_id) not in self.windows_seen:
                self.windows_seen.add(int(r.value_id))
                self._event("event_window", r.currency,
                            f"{r.name} ({r.country}, importance {r.importance}) at "
                            f"{pd.Timestamp(int(r.ts), unit='ms'):%Y-%m-%d %H:%M} UTC")
        cur = set(win["currency"])
        return {s: sorted(c for c in cur if c == "ALL" or c in (self.info[s].base, self.info[s].quote))
                for s in affected(cur, self.info)}

    def _watch_tickets(self, ours: list[dict], inv: dict[str, str]) -> None:
        """Tickets that disappeared without the engine closing them: the catastrophe stop or a stop-out."""
        now_t = {str(p["ticket"]): inv.get(p["symbol"], p["symbol"]) for p in ours}
        for t, s in self.tickets.items():
            if t not in now_t and int(t) not in self.closed_by_us:
                self.stopped_syms[s] = self.now_ms()
                self.targets[s] = 0.0
                self._event("stopped_out", s, f"ticket {t} closed outside the engine; {s} stays flat until a "
                                              "strategy holding it decides again")
                self._error(f"{s}: ticket {t} closed outside the engine (stop / stop-out)")
        self.tickets = now_t
        self.closed_by_us.clear()

    def reconcile(self, equity: float, positions: list[dict]) -> int:
        inv = {v: k for k, v in self.sym_map.items()}
        ours = [p for p in positions if p["magic"] == self.magic]
        self._watch_tickets(ours, inv)
        by_sym: dict[str, list] = defaultdict(list)
        for p in ours:
            by_sym[inv.get(p["symbol"], p["symbol"])].append(p)
        syms = sorted(set(self.targets) | set(by_sym))
        quotes = self._quotes(syms)
        now = self.now_ms()
        for s, q in quotes.items():
            if q["ask"] > q["bid"] > 0:
                self.spreads[s].append(q["ask"] - q["bid"])
        self.event_hold = self._event_hold(now)
        sent = 0
        for s in syms:
            spec = self.specs.get(s)
            if spec is None:
                continue
            target = self.targets.get(s, 0.0)
            if s in self.event_hold:          # a release window: only toward flat (scale by timeframe), never more
                slow = self.targets_slow.get(s, 0.0)
                target = window_target(target - slow, slow, net_position(by_sym.get(s, [])), self.lim)
            orders = plan(target, by_sym.get(s, []), spec)
            if not orders:
                continue
            why = self._tradable(s, quotes.get(s), now)
            if why:
                log.debug("%s waits: %s", s, why)
                continue
            q = quotes[s]
            lev = abs(self.target_notional.get(s, 0.0)) / equity if equity > 0 else 0.0
            for o in orders:
                body = {"magic": self.magic, "comment": self.prefix, "deviation": int(self.e["deviation_points"])}
                if o.kind == "close":
                    body.update(close_ticket=o.ticket, volume=o.volume)
                else:
                    px = q["ask"] if o.side == "buy" else q["bid"]
                    body.update(symbol=o.mt5_symbol, side=o.side, volume=o.volume,
                                sl=catastrophe_stop(o.side, px, max(lev, 1.0), self.lim["catastrophe_loss_frac"],
                                                    spec))
                try:
                    r = self.br.order(**body)
                except FxBridgeError as e:
                    self._error(f"order {s} {o}: {e}")
                    self.backoff[s] = self.clock() + float(self.e["retry_after_s"])
                    if e.status is None or e.status == 503:
                        raise
                    break
                res = r.get("result") or {}
                quote = r.get("quote") or {}
                self.ledger.x("insert into orders values (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                              (now, s, o.kind, o.side, o.volume, res.get("price"), quote.get("bid"),
                               quote.get("ask"), o.ticket or res.get("order"), res.get("retcode"),
                               res.get("comment")))
                if res.get("retcode") != RETCODE_DONE:
                    self._error(f"order {s} {o}: retcode {res.get('retcode')} {res.get('comment')}")
                    self.backoff[s] = self.clock() + float(self.e["retry_after_s"])
                    break
                if o.kind == "close":
                    self.closed_by_us.add(int(o.ticket))
                elif res.get("order"):              # MT5: a position's ticket is the ticket of the order that opened it
                    self.tickets[str(res["order"])] = s
                sent += 1
        return sent

    # ------------------------------------------------------------------ guards, status
    def _account_guard(self, acct: dict) -> None:
        eq = float(acct.get("equity") or 0.0)
        if eq > 0:
            self.state.setdefault("start_equity", eq)
        start = float(self.state.get("start_equity") or 0.0)
        if not self.state.get("stopped") and start > 0 and eq <= self.lim["account_stop_frac"] * start:
            self.state["stopped"] = True
            self._event("account_stop", None,
                        f"equity {eq:,.0f} <= {self.lim['account_stop_frac']:.0%} of {start:,.0f}")
            self._error(f"account equity {eq:,.0f} <= {self.lim['account_stop_frac']:.0%} of the start {start:,.0f}: "
                        "flattening, no new positions until `botterter fx engine --resume`")
        if self.state.get("stopped"):
            self.targets = {s: 0.0 for s in set(self.targets) | set(self.specs)}
            self.target_notional = {}

    def write_status(self, acct: dict) -> None:
        books = {}
        for n, b in self.books.items():
            row = self.ledger.strategy_row(n, b.ls.version) or {}
            books[n] = {"version": b.ls.version, "tf": b.ls.tf, "status": b.status, "f": round(b.f, 3),
                        "conviction": round(b.conviction, 3),
                        "sigma": round(b.sigma, 4), "sharpe_used": None if self.lane == LAB else self._sharpe(b),
                        "validated": b.gate_sharpe is not None, "last_bar": b.last_bar,
                        "cum_pnl": row.get("cum_pnl"), "start_equity": row.get("start_equity"),
                        "reason": row.get("reason"), "trades": row.get("trades") or 0,
                        "file": str(b.ls.path.relative_to(self.root)).replace("\\", "/")
                        if b.ls.path.is_relative_to(self.root) else str(b.ls.path),
                        "weights": None if b.w is None else {k: round(v, 4) for k, v in b.w.items() if v}}
        nxt = upcoming(self.cal if self.cal_state == "on" else None, self.now_ms(),
                       int(self.lim["event_min_importance"]))
        calendar = {"state": self.cal_state, "file": None if self.cal_path is None else str(self.cal_path),
                    "written_ms": None if self.cal_mtime is None else int(self.cal_mtime * 1000),
                    "hold": self.event_hold,
                    "next": [{"ts": int(r.ts), "currency": r.currency, "name": r.name, "importance": int(r.importance)}
                             for r in nxt.itertuples(index=False)]}
        self._write_json("engine_status.json", {
            "ts": self.now_ms(), "lane": self.lane, "bridge": self.br.name,
            "strategy_leverage": float(self.lab["strategy_leverage"]) if self.lane == LAB else None,
            "account": acct, "stopped": bool(self.state.get("stopped")),
            "start_equity": self.state.get("start_equity"), "targets": {k: v for k, v in self.targets.items() if v},
            "target_notional": {k: round(v) for k, v in self.target_notional.items() if v},
            "paused_after_stop": self.stopped_syms, "calendar": calendar, "books": books,
            "errors": list(self.errors), "mem": memstat.snapshot()})

    # ------------------------------------------------------------------ the cycle
    def cycle(self) -> dict:
        acct = self.br.account()
        equity = float(acct.get("equity") or 0.0)
        self.account_ccy = acct.get("currency") or self.account_ccy
        positions = self.br.positions()
        changed = False
        if self.last_refresh is None or self.clock() - self.last_refresh >= float(self.e["refresh_min"]) * 60:
            self.refresh(equity, positions)
            changed = True
        now_server_s = utc_to_server_s(self.now_ms(), self.rule)
        settle, retry = int(self.e["settle_s"]), int(self.e["decide_retry_s"])
        for b in list(self.books.values()):
            if b.status != "active":
                continue
            tf_s = TIMEFRAMES_S[b.ls.tf]
            boundary = (now_server_s - settle) // tf_s
            if b.boundary == boundary:
                continue
            res = self.decide(b, equity)
            changed |= res == DECIDED or b.status != "active"     # a strategy disabled now loses its targets now
            # a missing bar is retried for `retry` s after the close (history lag); the first pass after a start once
            if res != NO_BAR or b.boundary < 0 or now_server_s - settle - boundary * tf_s >= retry:
                b.boundary = boundary
        if changed:
            self.allocate(equity)
        self._account_guard(acct)
        sent = self.reconcile(equity, positions)
        gross = sum(abs(v) for v in self.target_notional.values()) / equity if equity > 0 else 0.0
        self.ledger.x("insert into marks values (?, ?, ?, ?, ?, ?)",
                      (self.now_ms(), acct.get("balance"), equity, acct.get("margin"), acct.get("margin_level"),
                       gross))
        self._save_state()
        self.write_status(acct)
        return {"changed": changed, "sent": sent, "equity": equity}

    def run_forever(self, stop=lambda: False) -> None:  # pragma: no cover - wall-clock loop
        h = self.br.health()
        if not h.get("demo"):
            raise SystemExit(f"bridge {self.br.name} is not on a DEMO account: the engine runs on demo only (stage 3)")
        log.info("%s engine on %s (%s 1:%s)", self.lane, self.br.name, h.get("currency"), h.get("leverage"))
        while not stop():
            try:
                self.cycle()
            except FxBridgeError as e:
                self._error(f"bridge: {e}")
                self.sleep(30)
            except Exception as e:  # noqa: BLE001 - keep running; the error is in the status and the log
                log.exception("engine cycle failed")
                self._error(repr(e))
                self.sleep(30)
            self.sleep(float(self.e["poll_s"]))

    def resume(self) -> None:
        """Clear the account stop; the current equity becomes the new start."""
        self.state.pop("stopped", None)
        self.state.pop("start_equity", None)
        self._event("resume_account", None, "human: fx engine --resume")
        self._write_json("engine_state.json", self.state)     # not _save_state: the books are not loaded yet
