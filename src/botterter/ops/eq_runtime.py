"""Equity runtime (moomoo, stage 3 paper + stage 4 live; added 2026-12-15). Runs inside the ops service.

Ladder (state/eq_registry.sqlite): gate PASS -> paper (moomoo SIMULATE account) -> human approval on Discord (equity
channel) -> live_small (REAL, pilot_fraction of full size) -> human approval -> live (full size) -> retired.

Every US trading day:
  close - exec_minutes_before_close  execute: for each environment (SIMULATE: paper strategies; REAL: approved ones)
      - kill switch (global /kill or /eq_kill): flatten every app position of that environment.
      - reconcile the account with the app's ledger; a mismatch halts that environment (alert).
      - per strategy: the signal of the previous trading day (signal worker), the approval (live: code hash and
        params must equal what the human approved; trading_enabled and trd_env REAL), sizing from the app's ledger
        (allotment / number of strategies, x pilot_fraction for live_small), whole-share targets, limit checks,
        account buying power / short power, marketable limit orders until the deadline.
      - strategies that hold positions but no longer run (retired, stopped, removed) are flattened.
  close + 20 min  snapshot: mark the books, record each strategy's day, drawdown stop, daily loss kill (REAL), the
      live monitor (ops/eq_monitor.py, 2026-12-17: CUSUM vs half the gate's alpha -> half size -> retire; weekly
      re-validation results; hibernating books of monitor-retired strategies on SIMULATE), the paper -> live and
      pilot -> full approval requests, a daily summary to the equity channel.
Every message goes to the equity Discord channel only (domain "moomoo").
"""
from __future__ import annotations

import asyncio
import json
import logging
import math
import os
import time
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from ..fsutil import replace_atomic
from ..config import PROJECT_ROOT, Settings
from ..equity import sessions
from . import eq_monitor as M

log = logging.getLogger(__name__)
NY = ZoneInfo("America/New_York")
DOMAIN = "moomoo"
POINT_LABEL = {"close": "引け前", "post": "時間外・引け後", "pre": "時間外・寄り前", "open": "寄り付き"}


def _load_json(p: Path) -> dict:
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def _write_json(p: Path, d: dict) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, indent=1, ensure_ascii=False, default=float), encoding="utf-8")
    replace_atomic(tmp, p)


class Calendar:
    """US trading days and closes (eq_calendar: kind WHOLE = 16:00, MORNING = 13:00 half day)."""

    def __init__(self, frame: pd.DataFrame):
        f = frame[frame["market"] == "US"].sort_values("date")
        self.days = list(f["date"])
        self.kind = dict(zip(f["date"], f["kind"]))

    @classmethod
    def load(cls, data_dir: Path) -> "Calendar":
        return cls(pd.read_parquet(data_dir / "eq_calendar.parquet"))

    def is_trading(self, day: str) -> bool:
        return day in self.kind

    def prev(self, day: str) -> str | None:
        import bisect

        i = bisect.bisect_left(self.days, day)
        return self.days[i - 1] if i > 0 else None

    def close_ts(self, day: str) -> float:
        h = 13 if self.kind.get(day) == "MORNING" else 16
        return datetime.fromisoformat(day).replace(hour=h, tzinfo=NY).timestamp()


def latest_usdjpy(data_dir: Path) -> float:
    x = pd.read_parquet(data_dir / "usdjpy.parquet")
    v = float(x.sort_values("ts")["rate"].dropna().iloc[-1])
    if not (50 < v < 500):
        raise ValueError(f"implausible USD/JPY {v}")
    return v


class EqRuntime:
    def __init__(self, settings: Settings, events: asyncio.Queue, *, broker_factory=None, quotes_fn=None,
                 reg=None, limits_fn=None, mcfg=None, clock=time.time, state_path: Path | None = None,
                 paper_ledger: Path | None = None, live_ledger: Path | None = None, sig_dir: Path | None = None,
                 approvals_path: Path | None = None, kill=None, eq_kill=None, calendar: Calendar | None = None,
                 fx_fn=None, secrets_fn=None, sleep=time.sleep, split_fn=None, reval_dir: Path | None = None,
                 reviews_path: Path | None = None):
        from . import protected as P

        self.s = settings
        self.events = events
        self.clock = clock
        self.sleep = sleep
        self._broker_factory = broker_factory
        self._quotes_fn = quotes_fn
        self._split_fn = split_fn
        self._reg = reg
        self._limits_fn = limits_fn
        self._mcfg = mcfg
        self.state_path = state_path or P.EQ_RUNTIME_FILE
        self.ledger_paths = {"SIMULATE": paper_ledger or PROJECT_ROOT / "state" / "eq_paper.sqlite",
                             "REAL": live_ledger or P.EQ_LIVE_LEDGER}
        if sig_dir is None:                # production: point_of / exit_of read it directly (was None -> TypeError)
            from ..equity.signals import EQ_SIGNAL_DIR as sig_dir
        self.sig_dir = sig_dir
        self.approvals_path = approvals_path
        self.kill = kill or P.KillSwitch()
        self.eq_kill = eq_kill or P.KillSwitch(P.EQ_KILL_FILE)
        self._calendar = calendar
        self._fx_fn = fx_fn or (lambda: latest_usdjpy(self.s.data_dir))
        self._secrets_fn = secrets_fn or P.load_secrets
        self.reval_dir = reval_dir or M.EQ_REVAL_DIR
        self.reviews_path = reviews_path
        self.state = _load_json(self.state_path)
        # monitor: live strategy -> CUSUM state and size multiplier; bench: day -> benchmark mark at the snapshot;
        # hib_told: hibernating strategies the human was already asked about; short_told: paper strategies already
        # reported significantly below their backtest
        for k in ("executed", "snapshotted", "asked", "stopped", "peaks", "alerted", "monitor", "bench", "hib_told",
                  "short_told"):
            self.state.setdefault(k, {})
        self._ledgers: dict = {}

    # ------------------------------------------------------------------------------------------------ plumbing
    def registry(self):
        if self._reg is None:
            from ..equity.gate import registry

            self._reg = registry()
        return self._reg

    def limits(self):
        if self._limits_fn:
            return self._limits_fn()
        from ..equity.settings import load_moomoo_limits

        return load_moomoo_limits()

    def mcfg(self) -> dict:
        if self._mcfg is None:
            from ..equity.settings import load_moomoo_settings

            self._mcfg = load_moomoo_settings()
        return self._mcfg

    def calendar(self) -> Calendar:
        if self._calendar is None:
            self._calendar = Calendar.load(self.s.data_dir)
        return self._calendar

    def ledger(self, env: str):
        from ..equity.ledger import EqLedger

        if env not in self._ledgers:
            self._ledgers[env] = EqLedger(self.ledger_paths[env])
        return self._ledgers[env]

    def broker(self, env: str, limits):
        if self._broker_factory:
            return self._broker_factory(env)
        from ..equity.broker import MoomooBroker

        o = self.mcfg()["opend"]
        b = MoomooBroker(env, o["host"], o["port"], jp_acc_type=limits.jp_acc_type,
                         allow_real=limits.trading_enabled and limits.trd_env == "REAL",
                         remark_prefix=limits.order_remark_prefix)
        if env == "REAL":
            sec = self._secrets_fn()
            b.unlock(sec.get("MOOMOO_TRADE_PASSWORD") or None, sec.get("MOOMOO_TRADE_PASSWORD_MD5") or None)
        return b

    def point_of(self, name: str) -> str:
        """The execution point a strategy's latest signal file declares (close when unknown)."""
        try:
            p = json.loads((self.sig_dir / f"{M.base_name(name)}.json").read_text(encoding="utf-8")).get("execution") \
                or "close"
        except (OSError, ValueError, TypeError):
            p = "close"
        return p if p in sessions.POINTS else "close"

    def exit_of(self, name: str) -> str | None:
        """The session-holding exit point a strategy's latest signal file declares (None: hold to the next entry)."""
        try:
            p = json.loads((self.sig_dir / f"{M.base_name(name)}.json").read_text(encoding="utf-8")).get("exit")
        except (OSError, ValueError):
            p = None
        return p if p in sessions.POINTS else None

    def windows(self, day: str, limits) -> dict[str, tuple[float, float]]:
        """point -> (start, deadline) epoch seconds of today's order windows (post: whole days only)."""
        cal = self.calendar()
        close = cal.close_ts(day)
        out = {"close": (close - 60 * limits.rt("exec_minutes_before_close"),
                         close - 60 * limits.rt("order_deadline_minutes_before_close"))}
        for p in ("pre", "open", "post"):
            if p == "post" and cal.kind.get(day) != "WHOLE":
                continue
            out[p] = sessions.live_window(day, p, close)
        return out

    def busy(self, now: float | None = None, margin: float = 600.0) -> bool:
        """True within `margin` seconds of today's order windows or the snapshot (an ops restart then would miss the
        window: post_merge waits). False when there is no trading day or the calendar cannot be read."""
        now = self.clock() if now is None else now
        try:
            day = datetime.fromtimestamp(now, NY).strftime("%Y-%m-%d")
            cal = self.calendar()
            if not cal.is_trading(day):
                return False
            snap = cal.close_ts(day) + 20 * 60
            spans = list(self.windows(day, self.limits()).values()) + [(snap, snap + 300)]
        except Exception:  # noqa: BLE001
            return False
        return any(s - margin <= now <= e + margin for s, e in spans)

    def quotes(self, codes: list[str], point: str = "close") -> dict[str, dict]:
        if not codes:
            return {}
        if self._quotes_fn:
            return self._quotes_fn(codes)
        from ..equity.client import MoomooQuote

        o = self.mcfg()["opend"]
        q = MoomooQuote(o["host"], o["port"])
        try:
            s = q.snapshots(sorted(codes))
        finally:
            q.close()
        out = {}
        for _, r in s.iterrows():
            q = {"bid": r.get("bid_price"), "ask": r.get("ask_price"), "last": r.get("last_price"),
                 "suspended": bool(r.get("suspension"))}
            sess = {"pre": "pre_price", "post": "after_price"}.get(point)
            if sess:                       # extended hours: the session's last trade; the book only if it agrees
                last = r.get(sess)
                if last and last > 0:
                    q["last"] = float(last)
                    try:
                        mid = (float(q["bid"]) + float(q["ask"])) / 2
                    except (TypeError, ValueError):
                        mid = 0.0
                    if not (mid > 0 and abs(mid / q["last"] - 1) < 0.02):
                        q["bid"] = q["ask"] = 0.0
            out[r["code"]] = q
        return out

    def save(self) -> None:
        _write_json(self.state_path, self.state)

    async def emit(self, text: str, kind: str = "daily", **extra) -> None:
        await self.events.put({"kind": kind, "text": text, "domain": DOMAIN, **extra})

    async def alert_once(self, key: str, text: str, every_s: float = 6 * 3600) -> None:
        if self.clock() - float(self.state["alerted"].get(key, 0)) >= every_s:
            self.state["alerted"][key] = self.clock()
            await self.emit(text, kind="alert")

    # ------------------------------------------------------------------------------------------------ who runs
    def running(self, limits) -> dict[str, list]:
        """env -> registry rows that trade there today, plus the reasons others do not."""
        from .protected import approval_matches, eq_approvals

        rows = self.registry().list()
        appr = eq_approvals(self.approvals_path)
        n_max = int(limits.rt("max_strategies"))
        out = {"SIMULATE": [], "REAL": [], "_blocked": []}
        leads: list = []
        for r in sorted(rows, key=lambda r: (r["updated"] or 0)):
            if r["name"] in self.state["stopped"]:
                continue
            if r["status"] == "paper" and r["family"] == "eq_lead":
                leads.append(r)
            elif r["status"] == "paper":
                out["SIMULATE"].append(r)
            elif r["status"] in ("live_small", "live"):
                if not (limits.trading_enabled and limits.trd_env == "REAL"):
                    out["_blocked"].append((r["name"], "trading_enabled is false or trd_env is not REAL"))
                    continue
                a = appr.get(r["name"])
                why = "not approved" if a is None else None
                if a is not None and (a.get("decision") == "eq_full") != (r["status"] == "live"):
                    why = f"approval {a.get('decision')} does not match status {r['status']}"
                if why is None:
                    why = approval_matches(a, a.get("code_hash", ""), json.loads(r["params_json"] or "{}"))
                if why:
                    out["_blocked"].append((r["name"], why))
                    continue
                out["REAL"].append(r)
        for env in ("SIMULATE", "REAL"):
            if len(out[env]) > n_max:
                out["_blocked"] += [(r["name"], f"max_strategies {n_max} reached") for r in out[env][n_max:]]
                out[env] = out[env][:n_max]
        n_leads = int(limits.rt("max_paper_leads"))
        out["_blocked"] += [(r["name"], f"max_paper_leads {n_leads} reached") for r in leads[n_leads:]]
        out["SIMULATE"] += leads[:n_leads]
        # hibernation: monitor-retired strategies keep a SIMULATE book "<name>#hib" (status "hibernating")
        hib = M.hibernating(self.registry(), limits.rt("hibernate_days"), self.clock())
        hrows = [{**dict(r), "name": r["name"] + M.HIB, "status": "hibernating"}
                 for r in sorted(rows, key=lambda r: (r["updated"] or 0))
                 if r["name"] in hib and r["name"] + M.HIB not in self.state["stopped"]]
        n_hib = int(limits.rt("max_hibernating"))
        out["_blocked"] += [(r["name"], f"max_hibernating {n_hib} reached") for r in hrows[n_hib:]]
        out["SIMULATE"] += hrows[:n_hib]
        return out

    def base_usd(self, limits, env: str, row, n: int, fx: float) -> float:
        full = limits.capital_jpy / fx / max(1, n)
        mult = float(self.state["monitor"].get(row["name"], {}).get("mult", 1.0)) if env == "REAL" else 1.0
        return full * mult * (limits.rt("pilot_fraction") if row["status"] == "live_small" else 1.0)

    # ------------------------------------------------------------------------------------------------ execution
    def execute_env(self, env: str, rows: list, day: str, deadline_ts: float, limits, point: str = "close",
                    all_names: list[str] | None = None, exits: list[str] | None = None) -> list[str]:
        """Blocking (runs in a thread). rows = the strategies trading at `point`; all_names = every running strategy of
        the environment (others are flattened); exits = session-holding strategies whose EXIT is `point` (closed
        now). Returns message lines."""
        from ..equity import execution as X
        from ..equity.signals import EqSignalError, read

        msgs: list[str] = []
        led = self.ledger(env)
        held = led.positions()
        names = [r["name"] for r in rows] if all_names is None else list(all_names)
        exits = [n for n in (exits or []) if n in held]
        killed = self.kill.engaged or self.eq_kill.engaged
        if not rows and not exits and not any(killed or n not in names for n in held):
            return msgs
        broker = self.broker(env, limits)
        try:
            for line in X.recover(broker, led, self.mcfg().get("costs") or {}):
                msgs.append(f"[{env}] {line}")
            held = led.positions()
            acct = broker.net_positions()
            app = {c: q for c, q in led.totals().items() if abs(q) > 1e-9}
            mism = self.reconcile(env, acct, app)
            if mism:
                fixed = self.repair_splits(env, led, acct, app, mism)
                msgs += fixed
                if fixed:
                    held = led.positions()
                    app = {c: q for c, q in led.totals().items() if abs(q) > 1e-9}
                    mism = self.reconcile(env, acct, app)
            if mism:
                msgs.append(f"⚠ [{env}] 口座と台帳が一致しません。この環境は発注を止めます: {mism}")
                return msgs
            info = broker.account_info()
            fx = self._fx_fn()
            asof = day if point == "post" else self.calendar().prev(day)       # post trades the same evening
            known = set()
            try:
                from ..equity import universe as U

                known = set(U.load_selected(self.s.data_dir))
            except Exception:  # noqa: BLE001
                known = set()
            plans = []                     # (strategy, current, target, equity_usd, orders)
            sigs = {}
            for r in rows:
                if killed:
                    break
                try:
                    sig = read(M.base_name(r["name"]), asof, limits.rt("max_gross"), known or None, self.sig_dir)
                except EqSignalError as e:
                    msgs.append(f"⚠ [{env}] {r['name']}: シグナルなし（ポジション維持）: {e}")
                    continue
                if sig["execution"] != point:
                    msgs.append(f"⚠ [{env}] {r['name']}: 執行タイミングが変わりました（{sig['execution']}）。今回は見送り")
                    continue
                if env == "REAL":
                    from .protected import approval_matches, eq_approvals

                    why = approval_matches(eq_approvals(self.approvals_path).get(r["name"]), sig["code_hash"],
                                           sig["params"])
                    if why:
                        msgs.append(f"⚠ [REAL] {r['name']}: {why}（発注しません）")
                        continue
                sigs[r["name"]] = sig
            codes = set(c for p in held.values() for c in p)
            for s in sigs.values():
                codes |= set(s["weights"].index)
            quotes = self.quotes(sorted(codes), point)
            mids = {c: X.mid_of(q) for c, q in quotes.items() if X.mid_of(q)}
            todo = [(n, {}) for n in held if killed or n not in names or n in exits]   # flatten: kill / gone / exit
            todo += [(r["name"], r) for r in rows if r["name"] in sigs and not killed]
            buy_usd = short_usd = 0.0
            for name, r in todo:
                cur = held.get(name, {})
                try:
                    if not r:
                        target = {}
                        eq_usd = None
                    else:
                        base = self.base_usd(limits, env, r, len(names), fx)   # all running, any point
                        eq_usd = base + led.pnl(name, mids)
                        target = X.target_shares(sigs[name]["weights"], eq_usd, mids, limits.rt)
                    orders = X.plan(cur, target)
                    if r:
                        bad = X.check(target, orders, mids, eq_usd, limits.rt, limits.allow_short)
                        if bad:
                            msgs.append(f"⚠ [{env}] {name}: 上限違反のため見送り: {'; '.join(bad)}")
                            continue
                    for c, side, q in orders:
                        if quotes.get(c, {}).get("suspended"):
                            raise X.SkipDay(f"{c} is suspended")
                        if side == "BUY":
                            buy_usd += q * mids[c]
                        elif side == "SELL_SHORT":
                            short_usd += q * mids[c]
                    plans.append((name, orders))
                except (X.SkipDay, ValueError) as e:
                    msgs.append(f"⚠ [{env}] {name}: 本日は見送り: {e}")
            power, spower = info.get("power"), info.get("max_power_short")
            if env == "REAL" and ((power is not None and buy_usd > power) or
                                  (short_usd and spower is not None and short_usd > spower)):
                msgs.append(f"⚠ [REAL] 余力不足: 買い {buy_usd:.0f} USD（余力 {power}）、空売り {short_usd:.0f} USD"
                            f"（余力 {spower}）。新規の買い・空売りを見送り、決済だけ行います")
                plans = [(n, [o for o in od if o[1] in ("SELL", "BUY_BACK")]) for n, od in plans]
            lots = broker.positions() if env == "REAL" else None
            ccfg = self.mcfg().get("costs") or {}
            ext = sessions.SPEC[point]["moomoo_session"] == "ETH"
            offset = limits.rt("ext_limit_offset_bps") if ext else limits.rt("limit_offset_bps")
            for name, orders in plans:
                if not orders:
                    continue
                try:
                    legs = X.legs_for(orders, quotes, offset, lots)
                except X.SkipDay as e:
                    msgs.append(f"⚠ [{env}] {name}: 本日は見送り: {e}")
                    continue
                rep = X.execute(broker, led, name, legs, day, deadline_ts,
                                f"{limits.order_remark_prefix}:{name}", ccfg, sleep=self.sleep, now=self.clock,
                                session=sessions.SPEC[point]["moomoo_session"])
                filled = sum(1 for x in rep.legs if x[3])
                msgs.append(f"[{env}] {name}: 注文 {len(legs)} 件、約定 {filled} 件"
                            + (f"、エラー {'; '.join(rep.errors)}" if rep.errors else ""))
                if env == "REAL" and lots is not None:
                    lots = broker.positions()
            after = broker.net_positions()
            mism = self.reconcile(env, after, {c: q for c, q in led.totals().items() if abs(q) > 1e-9})
            if mism:
                msgs.append(f"⚠ [{env}] 約定後に口座と台帳が一致しません: {mism}")
        finally:
            broker.close()
        return msgs

    def split_ratio(self, code: str) -> float | None:
        """New shares per old share when `code` split (or reverse-split) in the last ~15 trading days, from the jump of
        the daily bars' backward-adjustment factor; None otherwise."""
        if self._split_fn is not None:
            return self._split_fn(code)
        files = sorted((self.s.data_dir / "eq_klines" / "ktype=1d").glob(f"year=*/{code}.parquet"))[-2:]
        if not files:
            return None
        d = pd.concat([pd.read_parquet(p, columns=["date", "adj_factor"]) for p in files]).dropna()
        d = d.sort_values("date").tail(16)
        if len(d) < 2 or not (d["adj_factor"] > 0).all():
            return None
        r = float(d["adj_factor"].iloc[-1] / d["adj_factor"].iloc[0])
        for den in (1, 2, 3, 4):
            for x in (r, 1 / r):
                if abs(x - 1) > 0.2 and abs(x * den - round(x * den)) < 0.02 * x * den:
                    return r
        return None

    def repair_splits(self, env: str, led, acct: dict, app: dict, mism: dict) -> list[str]:
        """Scale the ledger's shares of a code that split, when the account shows exactly that ratio. The rest of a
        fractional result (cash in lieu) goes to the strategy holding the most."""
        out = []
        held = led.positions()
        for code in mism:
            a, b = float(acct.get(code, 0)), float(app.get(code, 0))
            if not b or a * b <= 0:
                continue
            r = self.split_ratio(code)
            if r is None or abs(a / b / r - 1) > 0.02 + 1.0 / abs(b):
                continue
            owners = {n: p[code] for n, p in held.items() if abs(p.get(code, 0)) > 1e-9}
            new = {n: float(int(q * r)) for n, q in owners.items()}
            if env == "REAL":
                big = max(owners, key=lambda n: abs(owners[n]))
                new[big] += a - sum(new.values())
            for n, q in owners.items():
                if new[n] != q:
                    led.adjust(n, code, new[n] - q, f"split x{r:g}")
            out.append(f"[{env}] {code}: 株式分割（x{r:g}）を検出し、台帳の株数を補正しました"
                       f"（{b:g} → {sum(new.values()):g}）")
        return out

    @staticmethod
    def reconcile(env: str, account: dict[str, float], app: dict[str, float]) -> dict:
        """REAL: the dedicated margin account must hold exactly the app's positions. SIMULATE (moomoo's paper account,
        which a human might also use): it must hold at least the app's positions, same sign."""
        bad = {}
        for c in set(account) | set(app):
            a, b = float(account.get(c, 0)), float(app.get(c, 0))
            if env == "REAL":
                if abs(a - b) > 1e-6:
                    bad[c] = {"account": a, "app": b}
            elif b and (a * b <= 0 or abs(a) + 1e-6 < abs(b)):
                bad[c] = {"account": a, "app": b}
        return bad

    # ------------------------------------------------------------------------------------------------ snapshot
    def snapshot_env(self, env: str, rows: list, day: str, limits) -> list[str]:
        led = self.ledger(env)
        held = led.positions()
        names = sorted(set(held) | {r["name"] for r in rows})
        if not names:
            return []
        codes = sorted({c for p in held.values() for c in p})
        quotes = self.quotes(codes)
        marks = {c: float(q.get("last") or 0) for c, q in quotes.items()}
        if rows and day not in self.state["bench"]:     # paper's alpha needs it too (since 2026-12-17: any env)
            self.mark_bench(day)
        fx = self._fx_fn()
        by = {r["name"]: r for r in rows}
        msgs = []
        for name in names:
            try:
                pnl = led.pnl(name, marks)
            except ValueError as e:
                msgs.append(f"⚠ [{env}] {name}: 評価できません: {e}")
                continue
            r = by.get(name)
            # the same base as the execution: split over every strategy running in this environment; a strategy that
            # no longer runs (flattened at the next execution) has none (before 2026-12-17 this raised TypeError)
            base = self.base_usd(limits, env, r, len(rows), fx) if r is not None else 0.0
            eq_usd = base + pnl
            gross = sum(abs(q) * marks[c] for c, q in held.get(name, {}).items())
            traded = led.db.execute("select count(*) from fills where strategy = ? and exec_day = ?",
                                    (name, day)).fetchone()[0] > 0
            led.record_day(name, day, eq_usd, pnl, gross, base, traded)
            key = f"{env}:{name}"
            peak = max(float(self.state["peaks"].get(key, 0.0)), pnl)        # peak cumulative P&L
            self.state["peaks"][key] = peak
            dd = (peak - pnl) / base if base > 0 else 0.0                   # drawdown over the base capital
            msgs.append(f"[{env}] {name}: 評価額 {eq_usd:,.0f} USD（損益 {pnl:+,.2f}、建玉 {gross:,.0f}、"
                        f"最大損益からの下落 {dd:.1%}）")
            if r is not None and dd >= limits.rt("strategy_max_drawdown") and name not in self.state["stopped"]:
                self.state["stopped"][name] = f"{day}: drawdown {dd:.1%} >= {limits.rt('strategy_max_drawdown'):.0%}"
                if r["status"] in ("live_small", "live"):
                    self.retire_live(name, self.state["stopped"][name])      # hibernates on SIMULATE from here
                msgs.append(f"🛑 [{env}] {name}: 損益が最大時から資金の {dd:.1%} 減ったため停止します（次の執行で決済）")
        if env == "REAL":
            total = sum(float(d["pnl_usd"]) for n in names for d in led.days(n)[-1:] if d["day"] == day)
            prev = 0.0
            for n in names:
                ds = [d for d in led.days(n) if d["day"] < day]
                prev += float(ds[-1]["pnl_usd"]) if ds else 0.0
            loss = prev - total
            cap_usd = limits.capital_jpy / fx
            if loss > limits.rt("daily_loss_pct") * cap_usd:
                self.eq_kill.engage(f"daily loss {loss:.0f} USD > {limits.rt('daily_loss_pct'):.0%} of allotment",
                                    "eq_runtime")
                msgs.append(f"🛑 [REAL] 本日の損失 {loss:,.0f} USD が上限を超えました。株のキルスイッチを ON にし、"
                            f"次の執行で全ポジションを決済します")
        return msgs

    def paper_seq(self, name: str, days: list | None = None) -> tuple[dict | None, dict | None]:
        """(the latest passing gate run's expected daily alpha, no haircut; the sequential paper evidence)."""
        days = self.ledger("SIMULATE").days(name) if days is None else days
        exp = M.expected_daily(M.latest_oos(self.registry(), name), 1.0)
        return exp, M.paper_sequential(days, self.state["bench"], exp)

    def paper_verdict(self, name: str, limits) -> tuple[bool, str]:
        """Is this paper strategy ready for a live approval request? Since 2026-12-17 paper is judged on the quantity
        the gate judged (daily alpha = return - beta x SPY, raw return for runs without alpha statistics), and
        sequential e-values (as HL): e(edge) >= 1/paper_seq_alpha after paper_seq_min_days / _rebalances replaces
        the paper_min_days / paper_min_rebalances floors; e(below the backtest) >= 1/paper_seq_alpha blocks."""
        led = self.ledger("SIMULATE")
        days = led.days(name)
        row = self.registry().get(name)
        if row is not None and row["family"] == "eq_lead":
            return self.lead_verdict(days, limits)
        n = len(days)
        reb = sum(int(d["traded"]) for d in days)
        exp, seq = self.paper_seq(name, days)
        need = 1.0 / limits.rt("paper_seq_alpha")
        early = bool(seq and seq["e_edge"] >= need and n >= limits.rt("paper_seq_min_days")
                     and reb >= limits.rt("paper_seq_min_rebalances"))
        seq_txt = (f"、逐次検定 e(エッジあり) {seq['e_edge']:.3g}・e(バックテスト未満) {seq['e_short']:.3g}"
                   if seq else "")
        if seq and seq["e_short"] >= need:
            return False, (f"paper がバックテストを有意に下回っています（e(バックテスト未満) {seq['e_short']:.3g} ≥ "
                           f"{need:.0f}、{n} 日）")
        if not early and (n < limits.rt("paper_min_days") or reb < limits.rt("paper_min_rebalances")):
            return False, (f"{n}/{limits.rt('paper_min_days'):.0f} 日、リバランス {reb}/"
                           f"{limits.rt('paper_min_rebalances'):.0f} 回{seq_txt}")
        rets = np.array(M.daily_alpha(days, self.state["bench"], exp["beta"] if exp else 0.0), dtype=float)
        mu, sd = (exp["mu"], exp["sd"]) if exp else (0.0, 0.0)
        what = "alpha" if exp and exp["kind"] == "alpha" else "損益"
        mean = float(rets.mean()) if len(rets) else float("nan")
        z = (mean - mu) / (sd / math.sqrt(len(rets))) if len(rets) > 1 and sd > 0 else float("nan")
        fills = led.fills(name)
        slip = [1e4 * (f["px"] / f["arrival_mid"] - 1) * (1 if f["qty"] > 0 else -1)
                for f in fills if f["arrival_mid"] and f["px"]]
        med = float(np.median(slip)) if slip else float("nan")
        mult = float(((self.mcfg().get("costs") or {}).get("session_spread_mult") or {}).get(self.point_of(name), 1.0))
        max_slip = limits.rt("paper_max_slippage_bps") * mult          # pre / post: the wider spread the gate charged
        ok = (math.isfinite(z) and z >= limits.rt("paper_min_z")
              and (not slip or med <= max_slip) and row is not None)
        return ok, (f"{n} 日、リバランス {reb} 回{'（逐次検定で早期判定）' if early else ''}、paper 日次{what}平均 "
                    f"{mean:+.3%}（バックテスト {mu:+.3%}、z {z:+.2f}）、約定スリッページ中央値 {med:+.1f} bps{seq_txt}")

    def paper_shortfall_alerts(self, rows_sim: list, limits) -> list[dict]:
        """Tell the equity channel once when a paper strategy falls significantly below its backtest (it then never
        gets an approval request on this evidence; the human decides whether to retire it)."""
        out = []
        need = 1.0 / limits.rt("paper_seq_alpha")
        for r in rows_sim:
            name = r["name"]
            if r["status"] != "paper" or r["family"] == "eq_lead" or name in self.state["short_told"]:
                continue
            _, seq = self.paper_seq(name)
            if seq and seq["e_short"] >= need:
                self.state["short_told"][name] = self.clock()
                out.append({"kind": "alert", "text": f"⚠ 株の戦略 **{name}** の paper がバックテストを有意に下回って"
                                                     f"います（日次平均 {seq['mean'] * 1e4:+.1f} bps、e(バックテスト"
                                                     f"未満) {seq['e_short']:.3g} ≥ {need:.0f}、{seq['days']} 日）。"
                                                     f"本番の提案は出しません。"})
        return out

    @staticmethod
    def paper_e(rets: list[float]) -> float:
        """E-value that the daily returns have a positive mean: a mixture of bets sized by the SD of the returns
        before each day (predictable), so no day's own return sets its bet (discovery/estats.self_scaled_e)."""
        from ..discovery.estats import self_scaled_e

        return self_scaled_e(rets)

    def lead_verdict(self, days: list, limits) -> tuple[bool, str]:
        n = len(days)
        rets = [float(d["ret"]) for d in days if d["ret"] is not None]
        e = self.paper_e(rets)
        if n < limits.rt("lead_min_days"):
            return False, f"{n}/{limits.rt('lead_min_days'):.0f} 日（e {e:.1f}）"
        if e < limits.rt("lead_min_e"):
            return False, f"paper の e 値 {e:.1f} < {limits.rt('lead_min_e'):.0f}（{n} 日）"
        return True, f"paper {n} 日で e 値 {e:.1f}（平均 {np.mean(rets) * 1e4:+.1f} bps/日）"

    # ------------------------------------------------------------------------------------------------ live monitor
    def mark_bench(self, day: str) -> None:
        """The benchmark's mark at today's snapshot (the live monitor's alpha = return - beta x its change)."""
        bench = str((self.mcfg().get("gate") or {}).get("benchmark", "US.SPY"))
        try:
            px = float((self.quotes([bench]).get(bench) or {}).get("last") or 0)
        except Exception as e:  # noqa: BLE001 - without it the monitor judges raw returns that day
            log.warning("benchmark mark %s failed: %s", bench, e)
            return
        if px > 0:
            self.state["bench"][day] = px
            for d in sorted(self.state["bench"])[:-400]:      # covers a paper run's whole life (alpha per day)
                del self.state["bench"][d]

    def retire_live(self, name: str, reason: str) -> None:
        """Monitor retirement of a live strategy: registry -> retired (tagged, so it hibernates), approval revoked;
        the next execution flattens it."""
        from . import protected as P
        from .live_monitor import LiveMonitor

        row = self.registry().get(name)
        if row is not None and row["status"] in ("live_small", "live"):
            self.registry().transition(name, "retired", "monitor", M.MONITOR_TAG + reason)
        P.record_approval(P.EQ_PREFIX + name, "eq_stop", 0, None, None, self.approvals_path)
        try:
            LiveMonitor._wiki_note(name, f"株の本番を自動退役: {reason}")
        except OSError:
            log.exception("wiki note for %s", name)

    def monitor_live(self, rows_real: list, limits) -> list[dict]:
        """After the snapshot: each live strategy's CUSUM vs half the gate's alpha (shrink / restore / retire), and
        new weekly re-validation results. Returns events."""
        out: list[dict] = []
        led = self.ledger("REAL")
        h, haircut = limits.rt("monitor_cusum_h"), limits.rt("monitor_expected_haircut")
        persist = limits.rt("monitor_persist_days")
        now = self.clock()
        for r in rows_real:
            name = r["name"]
            s = self.state["monitor"].setdefault(name, {"mult": 1.0})
            s.setdefault("since", now)
            exp = M.expected_daily(M.latest_oos(self.registry(), name), haircut)
            if exp is None:
                out.append({"kind": "alert", "text": f"⚠ 株の戦略 {name}: 合格した gate の記録がないため、成績監視が"
                                                     f"できません"})
            elif M.advance(s, led.days(name), self.state["bench"], exp, limits.rt("monitor_cusum_k")):
                act = M.decide(s, limits)
                why = (f"CUSUM {s['cusum']:.1f} > {h:g}、{'alpha' if exp['kind'] == 'alpha' else '日次損益'}を"
                       f"バックテストの {haircut:.0%} と比較、本番 {s['n']} 日")
                if act == "shrink":
                    s["warn_n"], s["mult"] = s["n"], limits.rt("monitor_half_mult")
                    out.append({"kind": "alert", "text": f"⚠ 株の戦略 **{name}** の本番成績が想定を有意に下回りました"
                                                         f"（{why}）。次の執行から建玉を {s['mult']:g} 倍にします。"
                                                         f"{persist:.0f} 取引日後も下回っていれば退役します。"})
                elif act == "retire":
                    reason = f"成績が {persist:.0f} 取引日、想定を有意に下回り続けた（{why}）"
                    self.retire_live(name, reason)
                    out.append({"kind": "alert", "text": f"🪦 株の戦略 **{name}** を退役させました: {reason}。次の執行で"
                                                         f"決済し、SIMULATE で休眠運用（最長 "
                                                         f"{limits.rt('hibernate_days'):.0f} 日）を続けます。"})
                    continue
                elif act == "restore":
                    s["warn_n"], s["mult"] = None, 1.0
                    out.append({"kind": "alert", "text": f"✅ 株の戦略 **{name}** の成績が想定の範囲に戻りました"
                                                         f"（CUSUM {s['cusum']:.1f}）。次の執行から建玉を元に戻します。"})
            # weekly re-validation (signal worker): report new results; alert when none arrives
            rv = M.read_revalidation(name, self.reval_dir)
            if rv is not None and float(rv.get("ts", 0)) > float(s.get("last_reval", 0)):
                s["last_reval"] = float(rv["ts"])
                text, failed = M.revalidation_text(name, rv)
                out.append({"kind": "eq_live", "strategy": name, "text": text} if failed
                           else {"kind": "daily", "text": text})
            elif now - max(float(s.get("last_reval", 0)), float(s["since"])) > (limits.rt("reval_days") + 2) * 86400 \
                    and now - float(s.get("reval_stale_alert", 0)) > 86400:
                s["reval_stale_alert"] = now
                out.append({"kind": "alert", "text": f"⚠ 株の戦略 {name}: 週次再検証の結果が "
                                                     f"{limits.rt('reval_days') + 2:.0f} 日以上ありません"
                                                     f"（botterter-signals サービスを確認してください）"})
        live = {r["name"] for r in rows_real}
        for name in [n for n in self.state["monitor"] if n not in live]:
            del self.state["monitor"][name]          # retired or stopped by the human: start fresh if it returns
        return out

    def hibernation_messages(self, rows_sim: list, limits) -> list[dict]:
        """Ask the human once when a hibernating book shows an edge again (never reactivates by itself)."""
        out = []
        need = limits.rt("hibernate_min_e")
        for r in rows_sim:
            if r["status"] != "hibernating":
                continue
            name = M.base_name(r["name"])
            if name in self.state["hib_told"]:
                continue
            rets = [float(d["ret"]) for d in self.ledger("SIMULATE").days(r["name"]) if d["ret"] is not None]
            e = self.paper_e(rets)
            if e >= need:
                self.state["hib_told"][name] = self.clock()
                out.append({"kind": "daily", "text": f"🌱 退役中の株の戦略 **{name}** の休眠 paper（退役後 {len(rets)} 日）"
                                                     f"で、エッジが戻った証拠が出ました（e 値 {e:.1f} ≥ {need:.0f}、平均 "
                                                     f"{np.mean(rets) * 1e4:+.1f} bps/日）。自動では再開しません。退役した"
                                                     f"名前は gate を再実行できないため、再開するなら同じコードを新しい"
                                                     f"名前のファイルにして eq backtest から通してください。"})
        return out

    def review_line(self, name: str) -> str:
        """The latest independent review (agent/review.py, equity since 2026-12-17) for the approval message."""
        from ..agent.review import latest_review

        try:
            rv = latest_review(name, "eq", self.reviews_path)
        except Exception as e:  # noqa: BLE001
            return f"独立レビュー: 読めません（{type(e).__name__}）"
        if rv is None:
            return "独立レビュー: 記録なし"
        mark = {"ok": "✅ ok", "concern": "⚠ concern", "reject": "❌ reject"}.get(rv.get("verdict"), rv.get("verdict"))
        return f"独立レビュー: {mark} — {str(rv.get('summary') or '')[:400]}（{rv.get('file', '')}）"

    def approval_requests(self, rows_sim: list, rows_real: list, limits) -> list[dict]:
        out = []
        for r in rows_sim:
            if r["name"] in self.state["asked"] or r["status"] == "hibernating":
                continue
            ok, why = self.paper_verdict(r["name"], limits)
            if r["family"] == "eq_lead":
                n = len(self.ledger("SIMULATE").days(r["name"]))
                if ok and not limits.rt("lead_live_enabled"):
                    self.state["asked"][r["name"]] = self.clock()
                    out.append({"kind": "daily", "text": f"🔎 短期リード **{r['name']}** は paper の基準を満たしました"
                                                         f"（{why}）。lead_live_enabled が 0 なので本番の提案はしません。"})
                    continue
                if not ok and n >= limits.rt("lead_max_paper_days"):
                    try:
                        self.registry().transition(r["name"], "retired", "monitor", f"lead did not qualify: {why}")
                    except (KeyError, ValueError, PermissionError):
                        log.exception("retire lead %s", r["name"])
                    self.state["asked"][r["name"]] = self.clock()
                    out.append({"kind": "daily", "text": f"🔎 短期リード {r['name']} は {n} 日で基準に届かず終了しました"
                                                         f"（{why}）。ポジションは次の執行で閉じます。"})
                    continue
            if ok:
                self.state["asked"][r["name"]] = self.clock()
                cap = limits.capital_jpy * limits.rt("pilot_fraction") / max(1, len(rows_real) + 1)
                out.append({"kind": "eq_approval", "strategy": r["name"],
                            "text": f"🟢 株の戦略 **{r['name']}** が paper の基準を満たしました: {why}\n"
                                    f"{self.review_line(r['name'])}\n"
                                    f"承認すると、本番口座で少額（約 {cap:,.0f} 円）から始めます。"
                                    f"本番の発注には config/moomoo_risk_limits.yaml の trading_enabled: true と "
                                    f"trd_env: REAL も必要です。"})
        for r in rows_real:
            if r["status"] != "live_small" or f"full:{r['name']}" in self.state["asked"]:
                continue
            cur = self.registry().get(r["name"])
            if cur is None or cur["status"] != "live_small":            # e.g. the monitor retired it just now
                continue
            days = self.ledger("REAL").days(r["name"])
            if len(days) >= limits.rt("pilot_min_days"):
                self.state["asked"][f"full:{r['name']}"] = self.clock()
                out.append({"kind": "eq_full", "strategy": r["name"],
                            "text": f"🟢 株の戦略 **{r['name']}** は少額本番を {len(days)} 日続けました。"
                                    f"フルサイズ（割当額の均等割り）に上げますか？"})
        return out

    # ------------------------------------------------------------------------------------------------ loop
    async def tick(self) -> None:
        now = self.clock()
        day = datetime.fromtimestamp(now, NY).strftime("%Y-%m-%d")
        cal = self.calendar()
        if not cal.is_trading(day):
            return
        limits = self.limits()
        close = cal.close_ts(day)
        run = self.running(limits)
        done = self.state["executed"]
        for point, (start, deadline) in self.windows(day, limits).items():
            if done.get(point) == day:
                continue
            here = {env: [r for r in run[env] if self.point_of(r["name"]) == point] for env in ("SIMULATE", "REAL")}
            outs = {env: [r["name"] for r in run[env] if self.exit_of(r["name"]) == point] for env in ("SIMULATE", "REAL")}
            if start <= now < deadline - 120:
                done[point] = day
                self.save()
                for name, why in run["_blocked"]:
                    await self.alert_once(f"blocked:{name}:{why}", f"⏸ 株の戦略 {name} は本番で動いていません: {why}",
                                          86400)
                for env in ("SIMULATE", "REAL"):
                    try:
                        msgs = await asyncio.to_thread(self.execute_env, env, here[env], day, deadline, limits, point,
                                                       [r["name"] for r in run[env]], outs[env])
                    except Exception as e:  # noqa: BLE001
                        log.exception("equity execution %s %s failed", env, point)
                        msgs = [f"⚠ [{env}] 執行に失敗しました: {type(e).__name__}: {e}"]
                    if msgs:
                        await self.emit(f"📈 株の執行 {day}（{POINT_LABEL[point]}）\n" + "\n".join(msgs))
            elif deadline - 120 <= now < deadline + 1800:
                done[point] = day
                if here["SIMULATE"] or here["REAL"] or outs["SIMULATE"] or outs["REAL"]:
                    await self.alert_once(f"missed:{point}:{day}", f"⚠ 株の執行時刻（{day} {POINT_LABEL[point]}）を"
                                                                   f"逃しました（ops 停止中?）。この回は発注しません。", 86400)
        if now >= close + 20 * 60 and self.state["snapshotted"].get("day") != day:
            self.state["snapshotted"]["day"] = day
            lines = []
            for env in ("SIMULATE", "REAL"):
                try:
                    lines += await asyncio.to_thread(self.snapshot_env, env, run[env], day, limits)
                except Exception as e:  # noqa: BLE001
                    log.exception("equity snapshot %s failed", env)
                    lines.append(f"⚠ [{env}] 評価に失敗しました: {type(e).__name__}: {e}")
            events = []
            for fn, args in ((self.monitor_live, (run["REAL"], limits)),
                             (self.hibernation_messages, (run["SIMULATE"], limits)),
                             (self.paper_shortfall_alerts, (run["SIMULATE"], limits)),
                             (self.approval_requests, (run["SIMULATE"], run["REAL"], limits))):
                try:
                    events += fn(*args)
                except Exception as e:  # noqa: BLE001 - one failing check must not hide the others
                    log.exception("equity %s failed", fn.__name__)
                    events.append({"kind": "alert", "text": f"⚠ 株の {fn.__name__} に失敗しました: "
                                                            f"{type(e).__name__}: {e}"})
            for req in events:
                await self.emit(req.pop("text"), **req)
            if lines:
                await self.emit(f"📊 株の日次 {day}\n" + "\n".join(lines))
        self.save()

    async def run(self) -> None:
        while True:
            try:
                await self.tick()
            except Exception:
                log.exception("equity runtime tick failed")
                await self.alert_once("tick_failed", "⚠ 株の runtime でエラーが起きました（logs/ops.log）", 3600)
            await asyncio.sleep(30)

    # ------------------------------------------------------------------------------------------------ status
    def status_text(self) -> str:
        out = [f"株 runtime: キルスイッチ global={'ON' if self.kill.engaged else 'off'} "
               f"eq={'ON' if self.eq_kill.engaged else 'off'}"]
        for env in ("SIMULATE", "REAL"):
            try:
                led = self.ledger(env)
            except Exception:  # noqa: BLE001
                continue
            for n in led.strategies():
                d = led.days(n)
                last = d[-1] if d else None
                pos = led.positions(n)
                out.append(f"[{env}] {n}: " + (f"{last['day']} 評価額 {last['equity_usd']:,.0f} USD 損益 "
                                                f"{last['pnl_usd']:+,.2f}" if last else "記録なし")
                           + f"、保有 {len(pos)} 銘柄" + (f"（停止: {self.state['stopped'][n]}）"
                                                          if n in self.state["stopped"] else "")
                           + (f"、監視 CUSUM {m.get('cusum', 0.0):.1f}・建玉倍率 {m.get('mult', 1.0):g}"
                              if env == "REAL" and (m := self.state["monitor"].get(n)) else ""))
        return "\n".join(out)
