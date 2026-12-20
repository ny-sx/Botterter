"""Signal worker: the ONLY process that executes strategy code (security fix after the 2026-12-07 review).

Strategy files are written by the research agent. Before this split, the ops service (LocalSystem, holder of the
API-wallet key and the Discord token) imported them every hour, so one edited line in strategies/*.py ran with
SYSTEM rights and could read secrets/. Now:

  signal worker  (`botterter signals`, a service under its own low-privilege virtual account, no access to
                  secrets/): builds the just-closed 1h bar, executes each paper/live strategy, writes
                  state/signals/<name>.json = numbers only (+ the hash of the exact code bytes it executed),
                  and runs the weekly re-validation of live strategies (state/revalidation/<name>.json).
  ops service    (`botterter ops`, SYSTEM): reads those JSON files, validates them (finite numbers, gross cap,
                  known coins, approved code hash for live) and trades. It never imports strategy code.

A forged signal file can at worst ask for positions inside the risk limits (bot capital, account leverage, kill
switch); it cannot read keys or run code with SYSTEM rights.

Who can write a signal file (review round 2, 2026-12-09): the weights are NOT signed; ops trusts any file whose code
hash and params match the approval. Since 2026-12-09 state/signals/ and state/revalidation/ are writable only by
NT SERVICE\\botterter-signals, SYSTEM and Administrators (scripts/lock_signal_dirs.ps1, also run by
install_signal_service.ps1); the research agent and the interactive user can only read them.
Open (not done): (a) an HMAC over the whole file with a key only the worker and ops can read, so a file written by
any other account is rejected even if an ACL is loosened later; (b) the data lake (data/) is still writable by the
interactive user, so the INPUTS the worker reads could be altered (bounded by the same risk limits).
"""
from __future__ import annotations

import json
import logging
import math
import os
import time
from pathlib import Path

import pandas as pd

from .. import memstat
from ..fsutil import write_json
from ..config import PROJECT_ROOT, Settings
from ..pipeline.registry import Registry

log = logging.getLogger(__name__)
HOUR = 3_600_000
SIGNAL_DIR = PROJECT_ROOT / "state" / "signals"
REVAL_DIR = PROJECT_ROOT / "state" / "revalidation"
RUN_STATUSES = ("paper", "live_small", "live")
MAX_ABS_WEIGHT = 3.0          # per coin, fraction of bot capital (risk_limits.max_leverage caps the account anyway)


def _write_json(path: Path, data: dict) -> None:
    write_json(path, data)


# ---- worker side (executes strategy code) -----------------------------------------------------------------------
def compute_weights(path: str, params: dict, hour_open_ms: int, lookback_days: float,
                    root: Path | None = None) -> tuple[pd.Series, pd.Series | None, str] | None:
    """(weights for the bar that opened at hour_open_ms, previous bar's weights, code hash) or None if the
    strategy produced no row for that bar (data lag)."""
    from ..backtest.data import MarketData
    from ..strategy import load_strategy_verified

    cls, code_hash = load_strategy_verified(path, root)
    md = MarketData(cls.TIMEFRAME, hour_open_ms - int(lookback_days * 86_400_000), hour_open_ms,
                    respect_cutoff=False)
    w = cls(**params).weights(md)
    if w.empty or w.index[-1].value // 1_000_000 != hour_open_ms:
        return None
    prev = w.iloc[-2].fillna(0.0) if len(w) > 1 else None
    return w.iloc[-1].fillna(0.0), prev, code_hash


def write_signal(name: str, hour_open_ms: int, path: str, params: dict, res, error: str | None = None,
                 out_dir: Path | None = None) -> Path:
    d = {"name": name, "hour_open_ms": int(hour_open_ms), "path": path, "params": params,
         "created": time.time(), "error": error}
    if res is not None:
        w, prev, code_hash = res
        d.update({"code_hash": code_hash, "weights": {k: float(v) for k, v in w.items() if v != 0},
                  "prev_weights": None if prev is None else {k: float(v) for k, v in prev.items() if v != 0}})
    p = (out_dir or SIGNAL_DIR) / f"{name}.json"
    _write_json(p, d)
    return p


def paper_only(settings: Settings) -> dict[str, str]:
    """{name: pinned code hash} of human paper-only exceptions (2026-12-12): `paper.human_paper_only` in
    config/settings.yaml (human-owned). A rejected strategy listed there runs in PAPER ONLY while its file still
    hashes to the pinned value. Its registry status stays `rejected`, so no approval, pilot or live path sees it."""
    cfg = settings.get("paper.human_paper_only", {}) or {}
    return {str(k): str((v or {}).get("code_hash", "")) for k, v in cfg.items() if (v or {}).get("code_hash")}


def paper_only_cfg(settings: Settings) -> dict[str, dict]:
    """Full entries of the pinned paper-only exceptions: code_hash, reason, regate_on (date of the one pre-registered
    re-gate of the same code), stop_drawdown (paper drawdown that ends the exception), capital_note."""
    cfg = settings.get("paper.human_paper_only", {}) or {}
    return {str(k): dict(v) for k, v in cfg.items() if isinstance(v, dict) and v.get("code_hash")}


def paper_only_deployability(name: str) -> str:
    """Whether the latest signal could be traded live at the current base (full and pilot size), numbers only."""
    from .live import RiskLimits, deployability

    L = RiskLimits.load()
    try:
        d = json.loads((SIGNAL_DIR / f"{name}.json").read_text(encoding="utf-8"))
        w = pd.Series(d.get("weights") or {}, dtype=float)
    except (FileNotFoundError, json.JSONDecodeError):
        return "no signal"
    if w.empty:
        return "empty signal"
    row = Registry().db.execute("select oos_json from runs where name = ? order by ts desc limit 1", (name,)).fetchone()
    dd = (json.loads(row[0]) or {}).get("max_drawdown") if row and row[0] else None
    full = L.bot_capital(dd)
    f_full = deployability(w, full, L.min_order_usd, L.round_up_ratio)[1]
    f_pilot = deployability(w, full * L.pilot_scale(), L.min_order_usd, L.round_up_ratio)[1]
    ok = "yes" if f_full >= L.min_deployable else "NO"
    return (f"at base ${L.capital_usd:,.0f}: bot capital ${full:,.0f}, gross kept full {f_full:.0%} / pilot {f_pilot:.0%} "
            f"(need {L.min_deployable:.0%}) -> deployable: {ok}")


def hibernating(settings: Settings, reg: Registry | None = None, now: float | None = None) -> dict[str, float]:
    """{name: retired_ts} of strategies the LIVE MONITOR retired within `paper.hibernate_days` (default 180; 0 =
    off): they keep running in paper on a separate book (survey proposal #6, 2026-12-16) so a returning edge can
    be seen; a human retirement or a reject is final. Reactivation is never automatic (ops/app.py alerts)."""
    days = float((settings.get("paper", {}) or {}).get("hibernate_days", 180))
    if days <= 0:
        return {}
    reg = reg or Registry()
    now = now or time.time()
    out = {}
    for r in reg.list():
        if r["status"] != "retired" or r["family"] == "hl_lead":     # factor-watch leads end for good
            continue
        t = reg.db.execute("select ts, actor, reason from transitions where name = ? and to_status = 'retired' "
                           "order by ts desc limit 1", (r["name"],)).fetchone()
        # Discord retire / reject buttons also use actor 'monitor' (the registry allows no other): a human decision
        # is final, so those do not hibernate (2026-12-17)
        if t and t[1] == "monitor" and "on discord by" not in str(t[2] or "") and now - float(t[0]) <= days * 86400:
            out[r["name"]] = float(t[0])
    return out


def paper_rows(settings: Settings) -> list:
    """Registry rows the paper engine runs: status `paper`, rejected rows pinned in `paper_only`, and
    hibernating (monitor-retired) strategies."""
    pinned = paper_only(settings)
    hib = hibernating(settings)
    return [r for r in Registry().list()
            if r["status"] == "paper" or (r["status"] == "rejected" and r["name"] in pinned) or r["name"] in hib]


def run_signals_once(settings: Settings, hour_open_ms: int) -> dict[str, str]:
    """Aggregate the closed 1h bar, then write one signal file per paper/live strategy (and paper-only exception)."""
    from ..data.store import write_rows
    from .paper import aggregate_1h_from_1m

    bars = aggregate_1h_from_1m(settings.data_dir, hour_open_ms)
    if bars:
        write_rows(settings.data_dir, "candles_1h", "hyperliquid", bars)
    lookback = float((settings.get("paper", {}) or {}).get("lookback_days", 30))
    out = {}
    pinned = paper_only(settings)
    hib = hibernating(settings)
    for r in Registry().list():
        if r["status"] not in RUN_STATUSES and not (r["status"] == "rejected" and r["name"] in pinned)                 and r["name"] not in hib:
            continue
        params = json.loads(r["params_json"] or "{}")
        try:
            res = compute_weights(r["path"], params, hour_open_ms, lookback)
            if r["status"] == "rejected" and res is not None and res[2] != pinned[r["name"]]:
                write_signal(r["name"], hour_open_ms, r["path"], params, None,
                             f"code {res[2]} differs from the human's paper-only pin {pinned[r['name']]}")
                out[r["name"]] = "error: pin mismatch"
                continue
            write_signal(r["name"], hour_open_ms, r["path"], params, res,
                         None if res is not None else "no row for this bar (data lag?)")
            out[r["name"]] = "ok" if res is not None else "no row"
        except Exception as e:
            log.exception("signal %s failed", r["name"])
            write_signal(r["name"], hour_open_ms, r["path"], params, None, f"{type(e).__name__}: {e}"[:300])
            out[r["name"]] = f"error: {e}"
    return out


def revalidate_due(settings: Settings, now: float | None = None) -> list[dict]:
    """Weekly gate re-run for live strategies (heavy: runs here, not in the trading process)."""
    from ..agent.research import _revalidate
    from ..backtest.gate import rules_hash

    now = now or time.time()
    days = float(((settings.get("signals", {}) or {}).get("reval_days")) or 7)
    done = []
    for r in Registry().list():
        if r["status"] not in ("live_small", "live"):
            continue
        p = REVAL_DIR / f"{r['name']}.json"
        try:
            last = json.loads(p.read_text(encoding="utf-8")).get("ts", 0)
        except (FileNotFoundError, json.JSONDecodeError):
            last = 0
        if now - last < days * 86400:
            continue
        try:
            res = _revalidate(r["name"], r["path"])
        except Exception as e:
            res = {"name": r["name"], "passed": False, "failed_checks": [f"error: {type(e).__name__}: {e}"],
                   "oos_return": float("nan"), "dsr": float("nan")}
        res.update({"ts": now, "rules": rules_hash()})
        _write_json(p, res)
        done.append(res)
    return done


def run_worker(settings: Settings) -> None:
    """Long-running loop: signals at HH:<run_minute_offset> for the hour that just closed, then re-validation."""
    cfg = settings.get("signals", {}) or {}
    delay_ms = int(float(cfg.get("run_minute_offset", 11)) * 60_000)
    from .events import start_event_thread

    start_event_thread(settings)          # 15-minute event detection for event bots (phase 3a, 2026-12-12)
    eq_state: dict = {}
    while True:
        now = int(time.time() * 1000)
        hour_open = (now - delay_ms) // HOUR * HOUR - HOUR
        try:
            with memstat.job(log, "hourly signals"):
                res = run_signals_once(settings, hour_open)
            log.info("signals for %s: %s", pd.Timestamp(hour_open, unit="ms", tz="UTC"), res)
            # mem: this process's memory now and its lifetime peak (2026-12-20, operating-PC memory work)
            _write_json(SIGNAL_DIR / "_worker.json", {"updated": time.time(), "hour_open_ms": hour_open, "result": res,
                                                      "mem": memstat.snapshot()})
        except Exception:
            log.exception("signal cycle failed")
        try:
            with memstat.job(log, "revalidation"):
                for r in revalidate_due(settings):
                    log.info("revalidated %s: passed=%s", r["name"], r["passed"])
        except Exception:
            log.exception("revalidation failed")
        try:                       # equity: weekly re-gate of live strategies (2026-12-17)
            from ..equity.signals import revalidate_due as eq_revalidate_due

            with memstat.job(log, "equity revalidation"):
                for r in eq_revalidate_due():
                    log.info("equity revalidated %s: passed=%s", r["name"], r["passed"])
        except Exception:
            log.exception("equity revalidation failed")
        next_run = hour_open + 2 * HOUR + delay_ms
        while True:                # moomoo equities: checked every minute (post-market trades the same evening)
            _equity_signals(settings, eq_state)
            left = (next_run - int(time.time() * 1000)) / 1000
            if left <= 0:
                break
            time.sleep(min(60.0, max(1.0, left)))


def _equity_signals(settings, eq_state: dict) -> None:
    """Once per new daily bar or new filings (state/signals/eq/, 2026-12-15)."""
    try:
        from ..equity.signals import run_if_due

        before = memstat.snapshot()
        r = run_if_due(settings, eq_state)
        if r:
            log.info("equity signals: %s", r)
        if r is not None and before:              # it ran (not merely checked): what did it cost
            log.info("mem equity signals: before %s | after %s", memstat.fmt(before), memstat.fmt(memstat.snapshot()))
    except Exception:
        log.exception("equity signals failed")


# ---- consumer side (ops service: numbers only, never code) --------------------------------------------------------
class SignalError(ValueError):
    pass


def _clean_weights(d: dict | None, max_gross: float) -> pd.Series:
    if d is None:
        return pd.Series(dtype=float)
    if not isinstance(d, dict):
        raise SignalError("weights must be an object")
    out = {}
    for k, v in d.items():
        if not isinstance(k, str) or not (1 <= len(k) <= 20):
            raise SignalError(f"bad coin name {k!r}")
        v = float(v)
        if not math.isfinite(v) or abs(v) > MAX_ABS_WEIGHT:
            raise SignalError(f"{k}: weight {v} out of range")
        out[k] = v
    s = pd.Series(out, dtype=float)
    if s.abs().sum() > max_gross + 1e-9:
        raise SignalError(f"gross {s.abs().sum():.3f} exceeds max {max_gross}")
    return s


def read_signal(name: str, hour_open_ms: int, max_gross: float, sig_dir: Path | None = None) -> dict:
    """Validated signal for this strategy and bar. Raises SignalError when missing, stale or malformed.
    Returns {"weights": Series, "prev_weights": Series|None, "code_hash", "params", "path"}."""
    p = (sig_dir or SIGNAL_DIR) / f"{name}.json"
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
    except FileNotFoundError as e:
        raise SignalError("no signal file (is the botterter-signals service running?)") from e
    except (json.JSONDecodeError, UnicodeDecodeError) as e:
        raise SignalError(f"unreadable signal file: {e}") from e
    if d.get("name") != name or int(d.get("hour_open_ms", -1)) != int(hour_open_ms):
        raise SignalError(f"signal is for bar {d.get('hour_open_ms')}, need {hour_open_ms}")
    if d.get("error"):
        raise SignalError(str(d["error"])[:300])
    prev = d.get("prev_weights")
    return {"weights": _clean_weights(d.get("weights") or {}, max_gross),
            "prev_weights": None if prev is None else _clean_weights(prev, max_gross),
            "code_hash": str(d.get("code_hash") or ""), "params": d.get("params") or {}, "path": d.get("path")}


async def wait_for_signal(name: str, hour_open_ms: int, max_gross: float, wait_s: float = 300,
                          sig_dir: Path | None = None) -> dict:
    """read_signal, retrying for up to wait_s while the worker may still be writing this hour's file."""
    import asyncio

    deadline = time.time() + wait_s
    while True:
        try:
            return read_signal(name, hour_open_ms, max_gross, sig_dir)
        except SignalError as e:
            if time.time() >= deadline or "out of range" in str(e) or "exceeds" in str(e):
                raise
            await asyncio.sleep(15)
