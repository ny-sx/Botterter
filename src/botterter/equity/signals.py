"""Equity signals (stage 3/4): the signal worker executes equity strategy code, the ops service reads numbers only.

Same split as HL (ops/signals.py): `botterter signals` (low-privilege service) runs every equity strategy whose
status in state/eq_registry.sqlite is paper / live_small / live (and monitor-retired ones while they hibernate,
ops/eq_monitor.py) once per new daily bar and writes
state/signals/eq/<name>.json = {name, asof (the decision day, YYYY-MM-DD), weights, code_hash, params, path}. The
ops service validates the file (finite numbers, gross cap, known codes, asof = the previous US trading day of the
execution day, approved code hash for live) and never imports strategy code.

Weights are those of the strategy's row for the latest daily bar (decision at that close), zeroed where the gate's
tradability rule (trailing median dollar volume >= gate.min_day_dollar_volume) fails: the same rule the gate used.
"""
from __future__ import annotations

import json
import logging
import math
import os
import time
from pathlib import Path

import pandas as pd

from ..fsutil import write_json
from ..config import PROJECT_ROOT
from . import sessions

log = logging.getLogger(__name__)
EQ_SIGNAL_DIR = PROJECT_ROOT / "state" / "signals" / "eq"
RUN_STATUSES = ("paper", "live_small", "live")
MAX_ABS_WEIGHT = 1.0


class EqSignalError(ValueError):
    pass


def _write_json(path: Path, data: dict) -> None:
    write_json(path, data)


# ---- worker side ------------------------------------------------------------------------------------------------
def compute(path: str, params: dict, md, min_dollar_volume: float, root: Path | None = None
            ) -> tuple[str, dict, str, str, str | None]:
    """(asof day, weights {code: w}, code hash, execution point, exit point or None) for the latest bar of md."""
    from .gate import load_eq_strategy

    cls, code_hash = load_eq_strategy(path, root)
    point = sessions.check_point(getattr(cls, "EXECUTION", "close"))
    exit_ = sessions.check_exit(point, getattr(cls, "EXIT", None))
    md = md.for_execution(point, exit_)
    w = cls(**params).weights(md).reindex(index=md.index, columns=md.symbols).astype(float).fillna(0.0)
    w = w.where(md.tradable(min_dollar_volume), 0.0)
    last = w.iloc[-1]
    return (md.index[-1].strftime("%Y-%m-%d"), {k: float(v) for k, v in last.items() if v != 0}, code_hash, point,
            exit_)


def run_once(md=None, reg=None, out_dir: Path | None = None, root: Path | None = None, inputs: str | None = None
             ) -> dict[str, str]:
    """Write one signal per running equity strategy, only when the latest bar, the inputs (new filings) or the code
    changed."""
    from .gate import registry
    from .settings import load_moomoo_settings

    reg = reg if reg is not None else registry()
    hib = _hibernating(reg, root)
    rows = [r for r in reg.list() if r["status"] in RUN_STATUSES or r["name"] in hib]
    if not rows:
        return {}
    if md is None:
        from .data import EqMarketData

        md = EqMarketData.load(respect_cutoff=False)
    gcfg = (load_moomoo_settings(root) if root else load_moomoo_settings()).get("gate") or {}
    min_dv = float(gcfg.get("min_day_dollar_volume", 2e7))
    out_dir = out_dir or EQ_SIGNAL_DIR
    asof = md.index[-1].strftime("%Y-%m-%d")
    res = {}
    for r in rows:
        p = out_dir / f"{r['name']}.json"
        params = json.loads(r["params_json"] or "{}")
        try:
            old = json.loads(p.read_text(encoding="utf-8"))
        except (FileNotFoundError, json.JSONDecodeError):
            old = {}
        try:
            from ..strategy import file_hash
            from .gate import strategy_path

            h = file_hash(strategy_path(r["path"], root).read_bytes())
            if old.get("asof") == asof and old.get("code_hash") == h and old.get("params") == params \
                    and not old.get("error") and old.get("inputs") == inputs:
                res[r["name"]] = "unchanged"
                continue
            day, w, code_hash, point, exit_ = compute(r["path"], params, md, min_dv, root)
            _write_json(p, {"name": r["name"], "asof": day, "weights": w, "code_hash": code_hash, "params": params,
                            "execution": point, "exit": exit_, "inputs": inputs, "path": r["path"], "created": time.time(),
                            "error": None})
            res[r["name"]] = f"ok {day} ({len(w)} names)"
        except Exception as e:  # noqa: BLE001 - one strategy must not stop the others
            log.exception("equity signal %s failed", r["name"])
            _write_json(p, {"name": r["name"], "asof": asof, "error": f"{type(e).__name__}: {e}"[:300],
                            "params": params, "path": r["path"], "created": time.time()})
            res[r["name"]] = f"error: {e}"
    return res


def _limit(key: str, root: Path | None = None) -> float:
    from .settings import RUNTIME_DEFAULTS, load_moomoo_limits

    try:
        return load_moomoo_limits(root).rt(key)
    except Exception:  # noqa: BLE001 - the runtime refuses a broken limits file anyway
        return float(RUNTIME_DEFAULTS[key])


def _hibernating(reg, root: Path | None = None) -> dict[str, float]:
    """Monitor-retired strategies that keep a SIMULATE book (ops/eq_monitor.py): their signals are still written."""
    from ..ops.eq_monitor import hibernating

    return hibernating(reg, _limit("hibernate_days", root))


def _reval_dir(out_dir: Path | None = None) -> Path:
    from ..ops.eq_monitor import EQ_REVAL_DIR

    return out_dir or EQ_REVAL_DIR


def reval_ts(name: str, out_dir: Path | None = None) -> float:
    """Time of the strategy's last re-validation record (0 = none)."""
    try:
        return float(json.loads((_reval_dir(out_dir) / f"{name}.json").read_text(encoding="utf-8")).get("ts", 0))
    except (FileNotFoundError, json.JSONDecodeError, ValueError):
        return 0.0


def _reval_rows(reg, now: float, out_dir: Path | None, root: Path | None) -> list[dict]:
    days = _limit("reval_days", root)
    return [r for r in reg.list() if r["status"] in ("live_small", "live")
            and now - reval_ts(r["name"], out_dir) >= days * 86400]


def revalidate_names_due(reg=None, now: float | None = None, out_dir: Path | None = None,
                         root: Path | None = None) -> list[str]:
    """Live equity strategies whose weekly re-gate is due (the registry and the result files only: the signal worker
    checks this before it starts the child that re-gates, 2026-12-20)."""
    from .gate import registry

    reg = reg if reg is not None else registry()
    return [r["name"] for r in _reval_rows(reg, now or time.time(), out_dir, root)]


def write_reval_error(name: str, msg: str, now: float, out_dir: Path | None = None) -> None:
    """The record a failed re-gate leaves (the same as an exception inside revalidate_due): next try a week later."""
    _write_json(_reval_dir(out_dir) / f"{name}.json",
                {"passed": False, "failed_checks": [f"error: {msg}"[:300]], "name": name, "ts": now})


def revalidate_due(reg=None, now: float | None = None, out_dir: Path | None = None, root: Path | None = None,
                   fn=None) -> list[dict]:
    """Weekly gate re-run of live equity strategies on the newest data (2026-12-17, the HL weekly re-validation).
    Heavy, so it runs in the signal worker's child process (`botterter signals --revalidate`, 2026-12-20); writes
    state/revalidation/eq/<name>.json, which the equity runtime reports (a FAIL asks the human; nothing changes
    automatically)."""
    from .gate import registry, revalidate

    reg = reg if reg is not None else registry()
    now = now or time.time()
    out_dir = _reval_dir(out_dir)
    fn = fn or revalidate
    done = []
    for r in _reval_rows(reg, now, out_dir, root):
        p = out_dir / f"{r['name']}.json"
        try:
            res = fn(r["path"])
        except Exception as e:  # noqa: BLE001
            log.exception("equity revalidation %s failed", r["name"])
            res = {"passed": False, "failed_checks": [f"error: {type(e).__name__}: {e}"[:300]]}
        res.update({"name": r["name"], "ts": now})
        _write_json(p, res)
        done.append(res)
    return done


def due_stamp(settings, state: dict) -> str | None:
    """The inputs stamp when the equity data update finished since the last run (state["eq_data_update"]), else None.
    Cheap (two state files): the signal worker checks it every minute and runs `signals --eq-run STAMP` when due."""
    from .update import load_state

    from . import fundamentals

    st = load_state(settings.data_dir)
    daily = st.get("daily_update") or st.get("last_update")
    if not daily:
        return None
    try:
        fund = fundamentals._load_state(settings.data_dir).get("last_update")
    except Exception:  # noqa: BLE001
        fund = None
    stamp = f"{daily}|{fund}"           # new daily bars, or new filings (the pre-market refresh before pre / open)
    return None if state.get("eq_data_update") == stamp else stamp


def run_if_due(settings, state: dict) -> dict | None:
    """In-process form of the worker's equity step: recompute when the equity data update finished since the last
    run."""
    stamp = due_stamp(settings, state)
    if stamp is None:
        return None
    out = run_once(inputs=stamp)
    state["eq_data_update"] = stamp
    return out


# ---- consumer side (ops) ------------------------------------------------------------------------------------------
def read(name: str, expected_asof: str, max_gross: float, known: set[str] | None = None,
         sig_dir: Path | None = None) -> dict:
    """Validated signal. Raises EqSignalError when missing, stale, malformed or out of limits."""
    p = (sig_dir or EQ_SIGNAL_DIR) / f"{name}.json"
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
    except FileNotFoundError as e:
        raise EqSignalError("no signal file (is the botterter-signals service running?)") from e
    except (json.JSONDecodeError, UnicodeDecodeError) as e:
        raise EqSignalError(f"unreadable signal file: {e}") from e
    if d.get("name") != name:
        raise EqSignalError("signal file names another strategy")
    if d.get("error"):
        raise EqSignalError(str(d["error"])[:300])
    if d.get("asof") != expected_asof:
        raise EqSignalError(f"signal is for {d.get('asof')}, need {expected_asof} (equity data update late?)")
    w = d.get("weights") or {}
    if not isinstance(w, dict):
        raise EqSignalError("weights must be an object")
    out = {}
    for k, v in w.items():
        if not isinstance(k, str) or not k.startswith("US.") or len(k) > 16:
            raise EqSignalError(f"bad code {k!r}")
        if known is not None and k not in known:
            raise EqSignalError(f"unknown code {k}")
        v = float(v)
        if not math.isfinite(v) or abs(v) > MAX_ABS_WEIGHT:
            raise EqSignalError(f"{k}: weight {v} out of range")
        out[k] = v
    s = pd.Series(out, dtype=float)
    if s.abs().sum() > max_gross + 1e-9:
        raise EqSignalError(f"gross {s.abs().sum():.3f} exceeds max {max_gross}")
    point = d.get("execution") or "close"
    if point not in sessions.POINTS:
        raise EqSignalError(f"bad execution point {point!r}")
    exit_ = d.get("exit")
    if exit_ is not None and (exit_ not in sessions.POINTS or exit_ == point):
        raise EqSignalError(f"bad exit point {exit_!r}")
    return {"weights": s, "code_hash": str(d.get("code_hash") or ""), "params": d.get("params") or {},
            "path": d.get("path"), "execution": point, "exit": exit_}
