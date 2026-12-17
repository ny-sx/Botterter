"""Forward watch of the HL factor sweep (2026-12-17, cross-domain adoption of equity/forward.py; human request
2026-12-15: do not miss short-lived edges).

The factor sweep (discovery/factors.py) judges every factor on Binance history older than a year, and research
sessions see HL-collected data only up to 45 days before now. An edge that appeared in the last months is invisible
to both by design. This module watches the sweep's tests FORWARD, on HL-collected data from after each test's
registration, so nothing here was ever searched:

- registration: every single-factor sweep row (factor x horizon x side) whose factor the live runtime can compute
  (factors.RUNTIME_FACTORS) at `discovery.factor_watch.horizons_minutes`, keyed factor|horizon|side, with
  the moment it was first registered (start_ms) and a prior weight: 20 for a sweep candidate (or BH q <= 0.05),
  5 for t_day >= 2 (or q <= 0.2), else 1.
- each run: the panel is rebuilt from the collector's data as the live runtime sees it (ml.panel_from_md: Binance
  reference bars, funding, OI and premium) and the factor's top-minus-bottom quintile book (the sweep's engine,
  discovery/cross.periods) is valued on HL prices (entry = HL open of the next bar), HL taker cost per coin on
  turnover and HL funding, for every rebalance decided after start_ms whose exit is known. Each period's net is
  standardized by the sweep's explore SD of that test.
- detection: a Shiryaev-Roberts statistic per test, R_n = (R_{n-1} + 1) x E_n, E_n = mean over LAMBDAS of
  (1 + l x). Alarm when R >= A_i = periods_per_year_i x W / (budget x w_i), so the expected number of false alarms
  per year across all tests is about `false_alarms_per_year`. candles_1h keeps ~200 days, so a test's statistic
  covers at most the last MAX_WINDOW_DAYS.
- an alarm is a lead: an event the ops service posts to the HL daily channel, reports/factor_leads.md, and (auto_paper)
  an auto-generated paper strategy strategies/lead_<factor>_<h>d_<side>.py (discovery/hl_leads.py). Leads are
  paper only: no gate run, so they can never be approved for live; the human is told when one qualifies.
Research sessions see only alarms and counts, never the forward statistics of other tests (they are not stored).
"""
from __future__ import annotations

import json
import logging
import math
import time
from datetime import date, datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd

from ..fsutil import replace_atomic
from ..config import PROJECT_ROOT, load_settings
from . import cross
from .factors import FACTORS, MIN_COINS, RUNTIME_FACTORS, _liquid

log = logging.getLogger(__name__)
STATE_FILE = PROJECT_ROOT / "state" / "discovery" / "factor_watch.json"
EVENTS_FILE = PROJECT_ROOT / "state" / "discovery" / "factor_watch_events.jsonl"
LAMBDAS = (0.05, 0.1, 0.2, 0.35, 0.5)
REALARM_DAYS = 60
WARMUP_DAYS = 35                 # the longest factor window is 30 days
MAX_WINDOW_DAYS = 180            # candles_1h keeps ~200 days
DAY = 86_400_000
HOUR = 3_600_000
DEFAULTS = {"enabled": True, "horizons_minutes": [1440, 4320], "false_alarms_per_year": 6.0, "auto_paper": True,
            "max_active_leads": 3, "lead_min_days": 14, "lead_min_e": 20.0, "lead_max_paper_days": 60}


def config(settings=None) -> dict:
    s = settings or load_settings()
    return {**DEFAULTS, **(s.get("discovery.factor_watch", {}) or {})}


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


def event(text: str, path: Path | None = None, **extra) -> None:
    """Append an event for the ops service to post (HL daily channel)."""
    p = path or EVENTS_FILE
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"ts": time.time(), "text": text, **extra}, ensure_ascii=False) + "\n")


def watchable(factor: str) -> bool:
    """Factors the live runtime can compute (only fields it can rebuild from MarketData: factors.RUNTIME_FACTORS)."""
    return factor in FACTORS and factor in RUNTIME_FACTORS


def _finite(x) -> float | None:
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def prior_weight(row: dict) -> float:
    q = _finite(row.get("q"))
    if q is not None:
        return 20.0 if q <= 0.05 else 5.0 if q <= 0.2 else 1.0
    if row.get("candidate"):
        return 20.0
    t = _finite(row.get("t_day"))
    return 5.0 if t is not None and t >= 2.0 else 1.0


def row_sd(row: dict) -> float | None:
    """Per-period SD of the test's explore net (bps): net_sd, or from the Sharpe for rows written before it."""
    sd = _finite(row.get("net_sd"))
    if sd is None:
        m, sr, h = _finite(row.get("mean_net")), _finite(row.get("sharpe")), _finite(row.get("horizon"))
        if m is not None and sr and h:
            sd = abs(m / sr * math.sqrt(365 * 1440 / h))
    return sd if sd and sd > 0 else None


def register(state: dict, rows: list[dict], now_ms: int, fcfg: dict) -> int:
    """Add the sweep's watchable tests not watched yet. Returns how many were added."""
    hz = {int(h) for h in fcfg.get("horizons_minutes", [1440, 4320])}
    tests = state.setdefault("tests", {})
    today = datetime.fromtimestamp(now_ms / 1000, timezone.utc).date().isoformat()
    added = 0
    for r in rows:
        if r.get("kind", "single") != "single":     # conditional / timing cells are research leads only
            continue
        f, side = r.get("factor"), r.get("side")
        try:
            h = int(r.get("horizon"))
        except (TypeError, ValueError):
            continue
        if not watchable(f) or h not in hz or side not in ("follow", "fade"):
            continue
        sd = row_sd(r)
        if sd is None:
            continue
        tid = f"{f}|{h}|{side}"
        w = prior_weight(r)
        if tid not in tests:
            tests[tid] = {"start": today, "start_ms": int(now_ms), "sd": sd, "w": w, "h": h, "factor": f,
                          "side": side}
            added += 1
        elif tests[tid]["start"] == today:
            tests[tid]["w"] = max(float(tests[tid]["w"]), w)
    return added


def sr_path(x: np.ndarray) -> np.ndarray:
    """Shiryaev-Roberts statistic after each standardized observation."""
    out = np.empty(len(x))
    r = 0.0
    for i, v in enumerate(np.clip(x, -1.9, 1.9)):
        e = float(np.mean([1.0 + lam * v for lam in LAMBDAS]))
        r = (r + 1.0) * max(e, 0.0)
        out[i] = r
    return out


def threshold(test: dict, total_w: float, budget: float) -> float:
    per_year = 365.0 * 1440 / max(1, int(test["h"]))
    return per_year * total_w / (budget * float(test["w"]))


def hl_panel(md, data_dir: Path | None = None):
    """(panel, entry prices, minutes traded, funding settled per bar) as the live runtime sees the market: features
    from ml.panel_from_md, the book valued on HL opens and HL funding."""
    from .ml import panel_from_md

    panel = panel_from_md(md, "binanceusdm", data_dir)
    cols = panel["close"].columns
    hl = md.bars("hyperliquid")
    first = hl["open"].reindex(index=md.index, columns=cols)
    nmin = hl["close"].reindex(index=md.index, columns=cols).notna().astype(float) * 60.0
    fpaid = md.funding_paid("hyperliquid").reindex(index=md.index, columns=cols).fillna(0.0)
    return panel, first, nmin, fpaid


def evaluate(panel: dict, first: pd.DataFrame, nmin: pd.DataFrame, fpaid: pd.DataFrame, cost: dict[str, float],
             state: dict, today: str, fcfg: dict, maker_fee_bps: float = 1.5) -> list[dict]:
    """Update every test's detector on the periods decided after its registration. Returns new alarms."""
    tests = state.get("tests") or {}
    if not tests:
        return []
    liquid = _liquid(panel)
    idx = panel["close"].index
    hi = int(idx[-1].value // 1_000_000) + HOUR - 1
    total_w = sum(float(t["w"]) for t in tests.values())
    budget = float(fcfg.get("false_alarms_per_year", 6.0))
    stats = state.setdefault("stats", {})
    by_factor: dict[str, list] = {}
    for tid, t in tests.items():
        if t["factor"] in FACTORS:
            by_factor.setdefault(t["factor"], []).append((tid, t))
    alarms = []
    for f, items in by_factor.items():
        fn = FACTORS[f][2]
        mod = SimpleNamespace(BAR_MINUTES=60, QUANTILE=0.2, MIN_COINS=MIN_COINS, WEIGHTING="equal",
                              scores=lambda p, fn=fn: fn(p).where(liquid))
        lo = min(int(t["start_ms"]) for _, t in items)
        try:
            p = cross.periods(mod, panel, first, nmin, sorted({int(t["h"]) for _, t in items}), lo, hi, cost, fpaid,
                              maker_fee_bps)
        except Exception as e:  # noqa: BLE001 - one broken factor must not stop the watch
            log.warning("factor watch %s failed: %s", f, e)
            continue
        if p.empty:
            continue
        for tid, t in items:
            live = p["active"] | (p["turnover"] > 0)            # an exit to flat pays its cost (cross.summarize)
            g = p[(p["horizon"] == int(t["h"])) & (p["ts"] > int(t["start_ms"])) & live].sort_values("ts")
            if g.empty:
                continue
            sgn = 1.0 if t["side"] == "follow" else -1.0
            net = (sgn * g["gross"] - g["cost"]).to_numpy(dtype=float)
            net = net[np.isfinite(net)]
            if not len(net):
                continue
            path = sr_path(net / float(t["sd"]))
            a = threshold(t, total_w, budget)
            if path[-1] < a and tid not in stats:
                continue                 # forward results of tests that never alarmed are not stored (research)
            s = stats.setdefault(tid, {})
            s.update({"n": int(len(net)), "r": float(path[-1]), "a": a, "mean_bps": float(net.mean())})
            last = s.get("alarm")
            recent = last and (date.fromisoformat(today) - date.fromisoformat(last)).days < REALARM_DAYS
            if path[-1] >= a and not recent:
                s["alarm"] = today
                alarms.append({"id": tid, "factor": f, "horizon": int(t["h"]), "side": t["side"], "n": int(len(net)),
                               "mean_bps": float(net.mean()), "r": float(path[-1]), "a": a, "since": t["start"]})
    return alarms


def run(settings=None, root: Path = PROJECT_ROOT, md=None, now: datetime | None = None,
        state_path: Path | None = None, events_path: Path | None = None, reg=None, cost: dict | None = None) -> dict:
    """Register the latest sweep's tests, update every detector, post alarms and (auto_paper) start paper leads."""
    from . import hl_leads

    s = settings or load_settings(root)
    fcfg = config(s)
    if not fcfg.get("enabled", True):
        return {"enabled": False}
    now = now or datetime.now(timezone.utc)
    now_ms = int(now.timestamp() * 1000)
    today = now.date().isoformat()
    sp = state_path or STATE_FILE
    state = _load(sp)
    sweep = _load(root / "state" / "discovery" / "factors.json")
    added = register(state, sweep.get("rows") or [], now_ms, fcfg)
    tests = state.get("tests") or {}
    alarms: list[dict] = []
    if tests:
        if md is None:
            from ..backtest.data import MarketData

            start = max(min(int(t["start_ms"]) for t in tests.values()) - WARMUP_DAYS * DAY,
                        now_ms - MAX_WINDOW_DAYS * DAY)
            md = MarketData("1h", start, (now_ms // HOUR) * HOUR - HOUR, respect_cutoff=False)
        panel, first, nmin, fpaid = hl_panel(md, s.data_dir)
        if cost is None:
            from .screen import hl_costs

            cost = hl_costs(s.data_dir, list(panel["close"].columns), root)
        maker = float(s.get("paper.maker_fee_bps", 1.5) or 1.5)        # as screen.maker_fee_bps
        alarms = evaluate(panel, first, nmin, fpaid, cost, state, today, fcfg, maker)
    made = []
    for al in alarms:
        text = (f"🔎 HL 短期リード（因子の前向き監視）: **{al['factor']}** {al['side']} @ {al['horizon'] // 1440}日 — "
                f"{al['since']} 以降の forward {al['n']} 回で平均 {al['mean_bps']:+.1f} bps（コスト・HL funding 控除後、"
                f"検出統計 {al['r']:.0f} ≥ しきい値 {al['a']:.0f}）")
        if fcfg.get("auto_paper", True):
            try:
                name = hl_leads.create(al, fcfg, root, reg)
                if name:
                    made.append(name)
                    text += f"\n→ paper に入れました: `{name}`（paper 専用。本番に出すには戦略を書いて gate へ）"
            except Exception as e:  # noqa: BLE001
                log.exception("lead %s", al["id"])
                text += f"\n（paper 登録に失敗: {e}）"
        event(text, events_path, lead=al["id"])
    state["last_run"] = today
    _save(sp, state)
    write_report(state, root, fcfg)
    return {"watched": len(tests), "added": added, "alarms": len(alarms), "papered": made}


def write_report(state: dict, root: Path, fcfg: dict) -> Path:
    tests = state.get("tests") or {}
    stats = state.get("stats") or {}
    active = sorted(((tid, s) for tid, s in stats.items() if s.get("alarm")), key=lambda x: x[1]["alarm"], reverse=True)
    lines = [f"# HL short-term leads ({date.today()})", "",
             f"Forward watch of {len(tests)} factor-sweep tests (discovery/factor_watch.py): each is judged only on HL "
             f"data after its registration (book on HL prices, HL taker costs and funding). False-alarm budget "
             f"{fcfg.get('false_alarms_per_year', 6)} per year across all tests. Only alarms are listed (other tests' "
             f"forward results stay hidden from research). Alarmed tests run as paper leads `strategies/lead_*.py` "
             f"(FAMILY hl_lead): never edit or gate those files; to trade a lead, write your own strategy for it and "
             f"gate it (gate-direct).", "",
             "| alarm | factor | horizon | side | forward n | mean net bps | statistic / threshold | watched since |",
             "|---|---|---|---|---|---|---|---|"]
    for tid, s in active[:50]:
        f, h, side = tid.split("|")
        lines.append(f"| {s['alarm']} | {f} | {int(h) // 1440}d | {side} | {s['n']} | {s['mean_bps']:+.1f} | "
                     f"{s['r']:.0f} / {s['a']:.0f} | {tests.get(tid, {}).get('start')} |")
    if not active:
        lines.append("| - | none yet | | | | | | |")
    p = root / "reports" / "factor_leads.md"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return p
