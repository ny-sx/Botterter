"""Equity live monitor (2026-12-17, cross-domain adoption #1: the HL live monitor's lifecycle for moomoo).

Before this, a live equity strategy was stopped only by the drawdown stop (strategy_max_drawdown of its base) and the
daily loss kill. Now, as for HL (ops/live_monitor.py, wiki/methods/live_safety_and_lifecycle.md):

- expected live performance = the gate's out-of-sample ALPHA (the quantity the equity gate judged: return - beta x
  SPY) x `monitor_expected_haircut` (0.5): published anomalies lose about half after discovery. Each complete
  trading day's alpha = the strategy's ledger return - beta x the benchmark's return between the same two snapshots
  (marks taken by the runtime; raw return when the benchmark mark is missing that day).
- daily one-sided CUSUM of the standardized shortfall, S = max(0, S + (mu - r) / sd - k). S > h after
  `monitor_min_days` -> the strategy's size is halved (`monitor_half_mult`) and the human is told; still above h
  `monitor_persist_days` trading days later -> retired (registry actor "monitor", approval revoked, flattened at the
  next execution); back below h -> full size again.
- hibernation: a strategy the monitor retired (this rule or the drawdown stop) keeps a paper book `<name>#hib` on
  SIMULATE for `hibernate_days`; when that post-retirement paper shows an edge again (e-value of its daily returns
  >= `hibernate_min_e`) the human is asked once. Reactivation is never automatic. A human stop is final.
- weekly re-validation: the signal worker re-runs the equity gate on the newest data for live strategies every
  `reval_days` (state/revalidation/eq/<name>.json, equity/gate.revalidate); the runtime reports a FAIL to the
  equity channel and keeps the size until the human decides.
- sequential paper evidence (paper_sequential): before live, paper's daily alpha against the gate's (no haircut) as
  e-values; e(edge) can replace the paper floors, e(below the backtest) blocks the approval and alerts once.
Everything here is pure (state dicts in, actions out) so it can be tested without moomoo.
"""
from __future__ import annotations

import json
import math
import time
from pathlib import Path

import numpy as np

from ..config import PROJECT_ROOT
from .live_monitor import cusum_update

HIB = "#hib"                         # SIMULATE book suffix of a hibernating strategy
MONITOR_TAG = "live monitor: "       # reason prefix of monitor retirements (only these hibernate)
EQ_REVAL_DIR = PROJECT_ROOT / "state" / "revalidation" / "eq"
DAYS_PER_YEAR = 252.0


def base_name(name: str) -> str:
    """The strategy behind a book name (`s#hib` -> `s`)."""
    return name[:-len(HIB)] if name.endswith(HIB) else name


def latest_oos(reg, name: str) -> dict:
    """oos_json of the strategy's latest PASSING gate run ({} when none)."""
    try:
        row = reg.db.execute("select oos_json from runs where name = ? and passed = 1 order by id desc limit 1",
                             (name,)).fetchone()
        return json.loads(row[0] or "{}") if row else {}
    except Exception:  # noqa: BLE001
        return {}


def _num(x) -> float | None:
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def expected_daily(oos: dict, haircut: float) -> dict | None:
    """{"mu", "sd", "beta", "kind"}: the expected daily alpha (mean x haircut) and its SD from the gate's
    out-of-sample alpha (alpha_total = sum of daily alpha over evidence_years, alpha_sharpe annualized). Falls back to
    the raw return (ann_return, ann_vol; beta 0) for runs without alpha statistics. None when neither is usable."""
    tot, sr, yrs = _num(oos.get("alpha_total")), _num(oos.get("alpha_sharpe")), _num(oos.get("evidence_years"))
    if tot is not None and sr is not None and yrs is not None and tot > 0 and sr > 0 and yrs > 0:
        mu = tot / (yrs * DAYS_PER_YEAR)
        return {"mu": mu * haircut, "sd": mu * math.sqrt(DAYS_PER_YEAR) / sr,
                "beta": _num(oos.get("beta")) or 0.0, "kind": "alpha"}
    r, v = _num(oos.get("ann_return")), _num(oos.get("ann_vol"))
    if r is not None and v is not None and v > 0:
        return {"mu": r / DAYS_PER_YEAR * haircut, "sd": v / math.sqrt(DAYS_PER_YEAR), "beta": 0.0, "kind": "return"}
    return None


def bench_return(bench: dict[str, float], prev_day: str | None, day: str) -> float | None:
    a, b = bench.get(prev_day or ""), bench.get(day)
    return (b / a - 1) if a and b and a > 0 and b > 0 else None


def advance(s: dict, days: list, bench: dict[str, float], exp: dict, k: float) -> int:
    """Advance the CUSUM state `s` (keys cusum, n, last_day) over ledger days not seen yet. Returns how many."""
    seen = s.get("last_day") or ""
    prev = None
    done = 0
    for d in days:
        day, ret = d["day"], d["ret"]
        if day > seen and ret is not None:
            br = bench_return(bench, prev, day) if exp["beta"] else None
            r = float(ret) - (exp["beta"] * br if br is not None else 0.0)
            s["cusum"] = cusum_update(float(s.get("cusum", 0.0)), r, exp["mu"], exp["sd"], k)
            s["n"] = int(s.get("n", 0)) + 1
            s["last_day"] = day
            done += 1
        prev = day
    return done


def daily_alpha(days: list, bench: dict[str, float], beta: float) -> list[float]:
    """Each ledger day's return minus beta x the benchmark's return between the same two snapshots (the raw return
    when a benchmark mark is missing that day)."""
    out, prev = [], None
    for d in days:
        if d["ret"] is not None:
            br = bench_return(bench, prev, d["day"]) if beta else None
            out.append(float(d["ret"]) - (beta * br if br is not None else 0.0))
        prev = d["day"]
    return out


def paper_sequential(days: list, bench: dict[str, float], exp: dict | None) -> dict | None:
    """Anytime-valid paper evidence (as HL ops/app.paper_sequential, 2026-12-17): each paper day's alpha, scaled by
    the backtest's daily SD (exp from expected_daily with no haircut). e_edge against 'no edge' (mean <= 0), e_short
    against 'as good as the backtest' (mean >= its daily alpha). E-processes: checking daily inflates nothing."""
    from ..discovery.estats import batch_evidence

    if exp is None or not exp.get("sd") or exp["sd"] <= 0:
        return None
    r = np.asarray(daily_alpha(days, bench, exp["beta"]), dtype=float)
    if len(r) == 0:
        return None
    se, zero = np.full(len(r), exp["sd"]), np.zeros(len(r))
    return {"days": len(r), "mean": float(r.mean()), "e_edge": batch_evidence(r, zero, se).e_follow,
            "e_short": batch_evidence(exp["mu"] - r, zero, se).e_follow}


def decide(s: dict, limits) -> str:
    """'ok' | 'shrink' | 'hold' | 'retire' | 'restore' from the CUSUM state (trading days, not hours)."""
    n = int(s.get("n", 0))
    if n < limits.rt("monitor_min_days"):
        return "ok"
    below = float(s.get("cusum", 0.0)) > limits.rt("monitor_cusum_h")
    warned = s.get("warn_n")
    if below and warned is None:
        return "shrink"
    if below and n - int(warned) >= limits.rt("monitor_persist_days"):
        return "retire"
    if below:
        return "hold"
    return "restore" if warned is not None else "ok"


def hibernating(reg, days: float, now: float | None = None) -> dict[str, float]:
    """{name: retired_ts} of equity strategies the monitor retired (reason starts with MONITOR_TAG) within `days`.
    A human stop (eqstop) and a lead that did not qualify do not hibernate."""
    if days <= 0:
        return {}
    now = now or time.time()
    out = {}
    for r in reg.list():
        if r["status"] != "retired":
            continue
        t = reg.db.execute("select ts, actor, reason from transitions where name = ? and to_status = 'retired' "
                           "order by ts desc limit 1", (r["name"],)).fetchone()
        if t and t[1] == "monitor" and str(t[2] or "").startswith(MONITOR_TAG) and now - float(t[0]) <= days * 86400:
            out[r["name"]] = float(t[0])
    return out


def read_revalidation(name: str, reval_dir: Path | None = None) -> dict | None:
    try:
        return json.loads(((reval_dir or EQ_REVAL_DIR) / f"{name}.json").read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return None


def revalidation_text(name: str, r: dict) -> tuple[str, bool]:
    """(message, failed): failed = the gate was judged and not passed (asks the human)."""
    from .signals import reval_error

    err = reval_error(r)
    if err is not None:
        return (f"⚠ 株の戦略 {name} の週次再検証がエラーで終わり、判定できていません（{err}）。"
                "今のサイズで続け、次は1週間後に再検証します"), False
    def f(x, spec):
        v = _num(x)
        return "?" if v is None else format(v, spec)

    stats = f"alpha {f(r.get('alpha_total'), '+.4f')}、alpha SR {f(r.get('alpha_sharpe'), '.2f')}、DSR {f(r.get('dsr'), '.2f')}"
    if r.get("passed"):
        return f"🔁 株の戦略 {name} の週次再検証: 合格（{stats}）", False
    return (f"🔁 **株の戦略 {name} の週次再検証: 不合格**（{', '.join(map(str, r.get('failed_checks') or []))}；{stats}）\n"
            f"最新のデータではエッジを確認できません。続けますか？（判断するまでは今のサイズで続けます）"), True
