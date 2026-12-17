"""Forward watch of the factor sweep's tests: short-lived edges (human request 2026-12-15: do not miss them).

The daily sweep (equity/sweep.py) judges every feature on data older than a year. An edge that appeared recently is
invisible there by design (the newest year is reserved). This module watches every short-horizon test going
FORWARD, on data that did not exist when the test was registered, so nothing here was ever searched:

- registration: every single-feature test of the sweep at horizons forward.horizons (1 and 5 days) and every
  execution point, both directions, keyed feature|target|direction, with the day it was first registered (start)
  and a prior weight (20 if the sweep's q <= 0.05 in that direction, 5 if q <= 0.2, else 1).
- each day: the net return of a top-minus-bottom quintile book (as in the sweep, moomoo costs at that point) for
  every decision date since the test's start whose outcome is known, standardized by the test's explore SD.
- detection: a Shiryaev-Roberts change detector per test, R_n = (R_{n-1} + 1) x E_n with E_n a mixture of bets
  (1 + l x) over l in LAMBDAS. Without an edge, R stays small; when an edge switches on, R grows geometrically.
  Alarm when R >= A_i. A_i spends the false-alarm budget forward.false_alarms_per_year across tests by weight:
  A_i = obs_per_year_i x W / (budget x w_i), so the expected number of false alarms per year is about the budget.
  With ~1,500 watched tests only strong edges are detected quickly; a prior weight makes supported ones faster.
- an alarm is a lead: posted to the equity channel, listed in reports/eq_leads.md, and (forward.auto_paper) traded
  on the SIMULATE account as strategies/eq/lead_<...>.py (equity/leads.py). Nothing reaches money without the
  runtime's lead rules and a human approval (config/moomoo_risk_limits.yaml runtime lead_*).
Research sessions see only alarms and counts (reports/eq_leads.md), never the forward statistics of other tests.
"""
from __future__ import annotations

import json
import logging
import math
import time
from datetime import date, datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from ..fsutil import replace_atomic
from ..config import PROJECT_ROOT
from . import features as FT
from .costs import per_side_bps

log = logging.getLogger(__name__)
STATE_FILE = PROJECT_ROOT / "state" / "eq_forward.json"
EVENTS_FILE = PROJECT_ROOT / "state" / "eq_discovery.jsonl"
LAMBDAS = (0.05, 0.1, 0.2, 0.35, 0.5)
REALARM_DAYS = 60


def _load(p: Path) -> dict:
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def _save(p: Path, d: dict) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, indent=0, default=float), encoding="utf-8")
    replace_atomic(tmp, p)


def event(kind: str, text: str, path: Path | None = None, **extra) -> None:
    """Append a discovery event for the ops service to post (equity channel)."""
    p = path or EVENTS_FILE
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"ts": time.time(), "kind": kind, "text": text, **extra}, ensure_ascii=False) + "\n")


def prior_weight(q: float) -> float:
    return 20.0 if q <= 0.05 else 5.0 if q <= 0.2 else 1.0


def register(state: dict, rows: list[dict], today: str, fcfg: dict) -> int:
    """Add the sweep's short-horizon single tests not watched yet. Returns how many were added."""
    hz = {int(h) for h in fcfg.get("horizons", [1, 5])}
    tests = state.setdefault("tests", {})
    added = 0
    for r in rows:
        if r.get("kind") != "single" or int(r["h"]) not in hz:
            continue
        sd = r.get("net_sd_bps")
        if not (sd and np.isfinite(sd) and sd > 0):
            continue
        for d in ("high", "low"):
            tid = f"{r['feature']}|{r['target']}|{d}"
            w = prior_weight(r["q"]) if d == r["direction"] else 1.0
            if tid not in tests:
                tests[tid] = {"start": today, "sd": float(sd), "w": w, "h": int(r["h"]), "point": r["point"],
                              "exit": r.get("exit")}
                added += 1
            else:
                tests[tid]["w"] = max(tests[tid]["w"], w) if tests[tid]["start"] == today else tests[tid]["w"]
    return added


def sr_path(x: np.ndarray) -> np.ndarray:
    """Shiryaev-Roberts statistic after each observation of standardized returns x."""
    out = np.empty(len(x))
    r = 0.0
    for i, v in enumerate(np.clip(x, -1.9, 1.9)):
        e = float(np.mean([1.0 + lam * v for lam in LAMBDAS]))
        r = (r + 1.0) * max(e, 0.0)
        out[i] = r
    return out


def threshold(test: dict, total_w: float, budget: float) -> float:
    obs_per_year = 252.0 / max(1, int(test["h"]))
    return obs_per_year * total_w / (budget * float(test["w"]))


def book_series(X: np.ndarray, y: np.ndarray, cost: np.ndarray, rows: list[int], sign: float, q: float = 0.2,
                round_trip: bool = False) -> list[float]:
    """Net bps of a top-minus-bottom quintile book at each decision row (0.5 gross per leg, turnover costs; session
    holding pays both sides every row)."""
    out, prev = [], None
    for i in rows:
        a, b, c = X[i] * sign, y[i], cost[i]
        ok = ~(np.isnan(a) | np.isnan(b))
        if ok.sum() < 30:
            out.append(np.nan)
            continue
        k = max(1, int(ok.sum() * q))
        valid = np.argsort(np.where(ok, a, np.nan))[: ok.sum()]
        w = np.zeros(len(a))
        w[valid[-k:]] += 0.5 / k
        w[valid[:k]] -= 0.5 / k
        g = float(np.nansum(w * np.where(ok, b, 0.0))) * 1e4
        dw = 2 * np.abs(w) if round_trip else np.abs(w - (prev if prev is not None else 0.0))
        out.append(g - float(np.nansum(dw * np.where(np.isnan(c), 25.0, c))))
        prev = w
    return out


def evaluate(md, state: dict, mcfg: dict, today: str) -> list[dict]:
    """Update every test's detector on the data since its start. Returns the new alarms."""
    from .sweep import targets

    fcfg = mcfg.get("forward") or {}
    tests = state.get("tests") or {}
    if not tests:
        return []
    ccfg, gcfg = mcfg.get("costs") or {}, mcfg.get("gate") or {}
    stocks = [s for s in md.symbols if s not in FT.ETFS]
    mask = md.tradable(float(gcfg.get("min_day_dollar_volume", 2e7)))[stocks].to_numpy()
    idx = md.index
    tg = targets(md, horizons=tuple(sorted({t["h"] for t in tests.values()})))
    Y = {k: np.where(mask, v[0][stocks].to_numpy(dtype=np.float32), np.nan).astype(np.float32) for k, v in tg.items()}
    del tg
    feats_needed = sorted({k.split("|")[0] for k in tests})
    feats = FT.build(md, [f for f in feats_needed if f in FT.FEATURES])
    Xs = {}
    for f in list(feats):                # float32 arrays of the tradable stocks only (memory)
        Xs[f] = np.where(mask, feats.pop(f)[stocks].to_numpy(dtype=np.float32), np.nan).astype(np.float32)
    del feats
    costs = {p: per_side_bps(md.for_execution(p), ccfg)[stocks].to_numpy(dtype=np.float32)
             for p in ("close", "open", "pre", "post")}
    from .sweep import target_cost
    total_w = sum(float(t["w"]) for t in tests.values())
    budget = float(fcfg.get("false_alarms_per_year", 2.0))
    alarms = []
    stats = state.setdefault("stats", {})
    for tid, t in tests.items():
        fname, tname, d = tid.split("|")
        if fname not in Xs or tname not in Y:
            continue
        y, X = Y[tname], Xs[fname]
        start = int(idx.searchsorted(pd.Timestamp(t["start"], tz="UTC")))
        known = [i for i in range(start, len(idx), int(t["h"])) if np.isfinite(y[i]).sum() >= 30]
        if not known:
            continue
        net = np.asarray(book_series(X, y, target_cost(costs, t["point"], t.get("exit")), known,
                                     1.0 if d == "high" else -1.0, round_trip=t.get("exit") is not None))
        net = net[np.isfinite(net)]
        if not len(net):
            continue
        path = sr_path(net / float(t["sd"]))
        a = threshold(t, total_w, budget)
        if path[-1] < a and tid not in stats:
            continue                     # forward results of tests that never alarmed are not stored (research)
        s = stats.setdefault(tid, {})
        s.update({"n": int(len(net)), "r": float(path[-1]), "a": a, "mean_bps": float(net.mean())})
        last = s.get("alarm")
        recent = last and (date.fromisoformat(today) - date.fromisoformat(last)).days < REALARM_DAYS
        if path[-1] >= a and not recent:
            s["alarm"] = today
            alarms.append({"id": tid, "feature": fname, "target": tname, "direction": d, "point": t["point"],
                           "exit": t.get("exit"),
                           "h": int(t["h"]), "n": int(len(net)), "mean_bps": float(net.mean()), "r": float(path[-1]),
                           "a": a, "since": t["start"]})
    return alarms


def run(mcfg: dict, sweep_rows: list[dict] | None, root: Path = PROJECT_ROOT, md=None, now: datetime | None = None,
        state_path: Path | None = None, events_path: Path | None = None) -> dict:
    from .data import EqMarketData
    from . import leads

    fcfg = mcfg.get("forward") or {}
    now = now or datetime.now(timezone.utc)
    today = now.date().isoformat()
    sp = state_path or STATE_FILE
    state = _load(sp)
    added = register(state, sweep_rows or [], today, fcfg)
    starts = [t["start"] for t in (state.get("tests") or {}).values()]
    alarms: list[dict] = []
    if starts:
        if md is None:
            first = (pd.Timestamp(min(starts)) - pd.Timedelta(days=500)).date().isoformat()
            md = EqMarketData.load(respect_cutoff=False, start=first)
        alarms = evaluate(md, state, mcfg, today)
    made = []
    for al in alarms:
        text = (f"🔎 株の短期リード: **{al['feature']}**（{'高い' if al['direction'] == 'high' else '低い'}銘柄が有利）"
                f" → {al['target']}。{al['since']} 以降の forward {al['n']} 回で平均 {al['mean_bps']:+.1f} bps"
                f"（検出統計 {al['r']:.0f} ≥ しきい値 {al['a']:.0f}）")
        if fcfg.get("auto_paper", False):
            try:
                name = leads.create(al, mcfg, root)
                if name:
                    made.append(name)
                    text += f"\n→ 模擬口座の paper に入れました: `{name}`"
            except Exception as e:  # noqa: BLE001
                log.exception("lead %s", al["id"])
                text += f"\n（paper 登録に失敗: {e}）"
        event("eq_lead", text, events_path, lead=al["id"])
    state["last_run"] = today
    _save(sp, state)
    write_report(state, alarms, root, fcfg)
    return {"watched": len(state.get("tests") or {}), "added": added, "alarms": len(alarms), "papered": made}


def write_report(state: dict, alarms: list[dict], root: Path, fcfg: dict) -> Path:
    tests = state.get("tests") or {}
    stats = state.get("stats") or {}
    active = sorted(((tid, s) for tid, s in stats.items() if s.get("alarm")), key=lambda x: x[1]["alarm"], reverse=True)
    lines = [f"# Equity short-term leads ({date.today()})", "",
             f"Forward watch of {len(tests)} sweep tests (equity/forward.py): each is judged only on data after its "
             f"registration. False-alarm budget {fcfg.get('false_alarms_per_year', 2.0)} per year across all tests. "
             f"Only alarms are listed (other tests' forward results stay hidden from research).", "",
             "| alarm | feature (side) | target | forward n | mean net bps | statistic / threshold | watched since |",
             "|---|---|---|---|---|---|---|"]
    for tid, s in active[:50]:
        f, tg, d = tid.split("|")
        lines.append(f"| {s['alarm']} | {f} ({d}) | {tg} | {s['n']} | {s['mean_bps']:+.1f} | {s['r']:.0f} / "
                     f"{s['a']:.0f} | {tests.get(tid, {}).get('start')} |")
    if not active:
        lines.append("| - | none yet | | | | | |")
    p = root / "reports" / "eq_leads.md"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return p
