"""Exploration tests and the gate of the GOLD EA lane (human decision 2026-12-20).

`botterter fx gold test <module>` runs MT5's tester once, synchronously, for exploration. In a research session its
end date is cut where the gate's holdout starts (BOTTERTER_GOLD_CUTOFF_MS, the newest gold.holdout_days, like Python's
GOLD data) and it counts against two budgets (gold.budget: per research run, per file version). Every run is recorded.

`botterter fx gold gate <module>` records the one gate call of that file version (state/fx/gold/registry.sqlite,
unique name + version), pins the file (state/fx/gold/modules/) and queues a job. The worker (`fx gold worker`, every
15 min on the operating PC) runs it:
  1. lint again, not tainted, compiles;
  2. every grid point (<= 8) on XM's real ticks from gold.history.from to the gate day, fixed lots, the fixed delay;
  3. walk-forward on the trade lists: the history before the newest `holdout_days` in 1 + wfo_folds chunks, each
     test window traded with the point whose daily Sharpe was best on everything before it;
  4. the checks below (values in gold.gate), a report in reports/fx_gold/gate/<name>_<ver>.md and one gate_results
     row. A pass enters the forward lane (fx/gold/forward.py) and the independent reviewer reads it. Since
     2026-12-21 (human decision: weigh the recent past, send more to the forward demo) a pass needs only
     gold.gate.required (the newest `recent_folds` windows, also with one more spread, and the holdout, besides the
     data checks); the older windows and the DSR are reported. The forward lane's rules decide what is asked for live.
     Since 2026-12-24 (human decision) a slow module, 15 .. 49 holdout trades instead of 50, passes when it also made
     money in 2021-2023, which no research run sees: one more tester run at the chosen point (old_years.py).
The raw trade logs (holdout included) stay in state/fx/gold/runs/, which research agents cannot read.

The worker writes nothing while state/fx/gold/research.lock exists (a gold research run is going on): the research
wrapper deletes worker-only records written during its run, so the worker must not write then.
"""
from __future__ import annotations

import json
import logging
import math
import os
import re
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from ...backtest.gate import min_backtest_years, walk_forward
from ...backtest.metrics import deflated_sharpe, sharpe_per_bar
from ...data.query import bulk_cutoff_ms, research_cutoff_ms
from ...fsutil import read_json
from . import old_years
from .mql import LintError, Module, load_module, load_pinned, pin_module
from .registry import GoldRegistry
from .settings import limits_hash, paths
from .summaries import DETAILS, written_details, written_summary
from .summaries import FILE as SUMMARIES
from .tester import (NO_SUMMARY, STARTED_FILE, RunResult, RunSpec, Tester, TesterBusy, TesterUnavailable, _dd,
                     daily_pnl, journal_cache, manual_package, read_daily, read_real_from, read_trades, run_real_from,
                     scan_journal, slippage, terminal_dir, tick_quality, trade_stats, write_real_from)

log = logging.getLogger(__name__)
RUN_ENV = "BOTTERTER_GOLD_RUN"          # set by the research wrapper for a gold run: the per-run budgets
LOCK_STALE_S = 6 * 3600
GATE_NO_SUMMARY_RETRIES = 3     # per job: tester runs that stopped without the framework's logs, run again
GATE_OLD_YEARS_TRIES = 6        # per job: runs on the old years without a result before the module fails
TEST_DEFAULT_DAYS = 180


class GoldRefused(RuntimeError):
    """A rule of the lane refuses the request (budget, one gate per version, taint, research session)."""


def research_session() -> bool:
    return research_cutoff_ms() is not None


def research_run_id() -> str | None:
    return os.environ.get(RUN_ENV) or None


def end_cap() -> date | None:
    """The last day a research session may test up to (exclusive end date), or None outside research sessions."""
    ms = bulk_cutoff_ms()
    if ms is None:
        return None
    return datetime.fromtimestamp(ms / 1000, tz=timezone.utc).date()


def today() -> date:
    return datetime.now(timezone.utc).date()


def _d(x) -> date:
    return x if isinstance(x, date) else date.fromisoformat(str(x))


def research_lock_held(root: Path | None = None) -> bool:
    p = paths(root).research_lock
    try:
        return time.time() - p.stat().st_mtime < LOCK_STALE_S
    except FileNotFoundError:
        return False


# ------------------------------------------------------------------ exploration test
def test_window(g: dict, from_d: date | None, to_d: date | None,
                root: Path | None = None) -> tuple[date, date, str | None, str]:
    """[from, to) of an exploration test, a note when the end was cut for the research session, and the symbol.

    With the Dukascopy history (gold.history.source dukascopy) a window before gold.history.xm_real_from runs on the
    custom symbol and one from it on on XM's GOLD#; research sessions end at xm_real_from (the XM period is the
    gate's holdout) and so always test on the custom symbol."""
    from .history import dukascopy_on, imported_range, xm_real_from

    if dukascopy_on(g):
        h, x = g["history"], xm_real_from(g)
        note = None
        research = end_cap() is not None
        end = _d(to_d) if to_d else (x if research else today())
        if research and end > x:
            note = (f"end date cut to {x} (research sessions see only the Dukascopy history {h['custom_symbol']}: "
                    f"XM's real ticks from {x} are the gate's holdout)")
            end = x
        start = _d(from_d) if from_d else end - timedelta(days=TEST_DEFAULT_DAYS)
        if not from_d and start < x < end:                 # a default window stays on one side
            start = x
        if end <= x:
            symbol, first = str(h["custom_symbol"]), _d(h["from"])
            rng = imported_range(root)
            if rng is None:
                raise GoldRefused(f"the Dukascopy history is not in the tester yet ({h['custom_symbol']}: "
                                  "`botterter fx gold history`)")
            first = max(first, rng[0])
            end = min(end, rng[1] + timedelta(days=1))
        elif start >= x:
            symbol, first = str(g["symbol"]), x
        else:
            raise GoldRefused(f"a test window must lie before {x} ({h['custom_symbol']}, Dukascopy) or from {x} on "
                              f"({g['symbol']}, XM): split it")
        start = max(start, first)
        if start >= end:
            raise GoldRefused(f"empty test window {start} .. {end}")
        return start, end, note, symbol
    from ...data.query import GOLD_CUTOFF_ENV

    cap = end_cap()
    hx = g["history"].get("xm_real_from")
    if cap is not None:
        # research sees everything before the holdout start the research wrapper set for Python too (a fixed day,
        # plan A, or since 2026-12-21 the newest holdout_days, rolling): 3 h before its UTC midnight
        gc = os.environ.get(GOLD_CUTOFF_ENV)
        if gc:
            cap = (datetime.fromtimestamp((int(gc) + 3 * 3_600_000) / 1000, tz=timezone.utc)).date()
        elif hx:
            cap = _d(hx)
    note = None
    end = _d(to_d) if to_d else (cap or today())
    if cap is not None and end > cap:
        note = (f"end date cut to {cap} (research sessions do not see the gate's holdout: "
                + (f"XM's real ticks from {hx})" if hx else f"the newest {g['holdout_days']} days)"))
        end = cap
    start = _d(from_d) if from_d else end - timedelta(days=TEST_DEFAULT_DAYS)
    first = _d(g["tester"]["history_from"])
    if start < first:
        start = first
    if start >= end:
        raise GoldRefused(f"empty test window {start} .. {end}")
    return start, end, note, str(g["symbol"])


def check_test_budget(reg: GoldRegistry, m: Module, g: dict) -> None:
    b = g["budget"]
    n_ver = reg.count_tests(version=m.version)
    if n_ver >= int(b["tests_per_version"]):
        raise GoldRefused(f"{m.name} v{m.version} has used its {b['tests_per_version']} tests (gold.budget."
                          "tests_per_version): change the idea, not the numbers, or send it to the gate")
    run = research_run_id()
    if run is not None and reg.count_tests(research_run=run) >= int(b["tests_per_run"]):
        raise GoldRefused(f"this research run has used its {b['tests_per_run']} tests (gold.budget.tests_per_run)")


def _not_short(m: Module) -> None:
    """(human decision 2026-12-29) Nothing leads from the short lane (short.py) to the real account."""
    if m.short:
        raise GoldRefused(f"{m.name} is of the short lane: its one test is `botterter fx gold short add`, and it never "
                          "goes to the gate")


def run_test(path: str | Path, params_spec: str | None, from_d, to_d, cfg: dict, g: dict,
             root: Path | None = None, tester: Tester | None = None) -> tuple[RunResult, str]:
    from .mql import parse_params

    m = load_module(path, root)
    _not_short(m)
    with GoldRegistry(root=root) as reg:
        why = reg.tainted(m.name, m.version)
        if why:
            raise GoldRefused(f"{m.name} v{m.version} is tainted: {why}")
        check_test_budget(reg, m, g)
        params = parse_params(params_spec, m)
        start, end, note, symbol = test_window(g, from_d, to_d, root)
        t = tester or Tester(cfg, g, root)
        spec = RunSpec("test", m, params, start, end, research_run=research_run_id(), symbol=symbol)
        try:
            res = t.run(spec, lock_wait_s=20 * 60)
        except TesterUnavailable as e:
            raise GoldRefused(f"the tester cannot run here: {e} (tests run on the operating PC)") from None
        except TesterBusy as e:
            raise GoldRefused(str(e)) from None
        if res.status != "compile_error":
            reg.record_run(res.record())
        text = test_text(res, g, note)
        preview = _preview_line(res, g, root)
        if preview:
            text += "\n" + preview + "\n"
        if written_summary(m.name, root) is None:
            text += (f"\n- NOTE: {m.name} has no line in strategies/gold/{SUMMARIES} yet: add one (Japanese, what it "
                     "trades on), the Discord posts show it under the name\n")
        if not written_details(m.name, root):
            text += (f"\n- NOTE: {m.name} has no entry in strategies/gold/{DETAILS} yet: add one (Japanese, the parts "
                     "are explained at the top of the file), the human's app shows it\n")
        if res.status == "done" and m.path.parent == paths(root).strategies.resolve():
            out = paths(root).reports / "tests" / f"{m.name}_{spec.run_id}.md"
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(text, encoding="utf-8")
        return res, text


def research_ideas(reg: GoldRegistry, root: Path | None = None) -> int:
    """How many ideas research has tried: a line `- gold:` each in wiki/hypotheses.md. (human decision 2026-12-25) They
    count in the DSR's N: a module is the best of all of them, not only of the gate calls. Never fewer than a gate run
    or a grading counted before: research writes the file, and a shorter one must not make the evidence look better."""
    text = (paths(root).root / "wiki" / "hypotheses.md").read_text(encoding="utf-8")
    return max(len(re.findall(r"^- gold:", text, re.M)), reg.ideas_counted())


def tier_preview(trades: pd.DataFrame, *, name: str = "", version: str = "", grid: int = 1, g: dict | None = None,
                 root: Path | None = None) -> dict:
    """What evidence tier (forward.evidence_tier) the gate's walk-forward would give these trades: the same windows and
    the same deflated Sharpe on the same days before the holdout. (human decision 2026-12-24) A strong pass enters the
    forward demo at once, so research sends the modules that look strong here to the gate first.

    trades: close_time (server clock), net (money at fixed lots, any unit) and r, from `fx gold test` or a Python
    simulation of the whole visible history (from gold.history.from). One parameter point: the gate picks a point of
    the grid before each window, so its own figures differ a little. grid: the combinations the module will have."""
    from .forward import evidence_tier
    from .history import plan
    from .settings import load_gold_settings

    g = g or load_gold_settings(root=root)
    pl, k = plan(g, today()), int(g["gate"]["wfo_folds"])
    from_d, h_start = pl["segments"][0][1], pl["holdout_start"]
    t = trades[(trades["close_time"] >= pd.Timestamp(from_d)) & (trades["close_time"] < pd.Timestamp(h_start))].copy()
    t["entry"] = t["close_time"].dt.normalize()
    pnl = daily_pnl(t, from_d, h_start, float(g["tester"]["deposit"]))
    oos, folds, oos_t = walk_forward([pnl], [t], [{}], pnl.index, k)
    with GoldRegistry(root=root) as reg:
        n = int(grid) + reg.lane_trials(name, version) + research_ideas(reg, root)
    out = {"oos_net": float(oos_t["net"].sum()), "oos_r": float(oos_t["r"].fillna(0.0).sum()),
           "positive_folds": sum(f["test_return"] > 0 for f in folds), "folds": len(folds), "n_trials": n,
           "dsr": deflated_sharpe(oos, n, 1.0 / max(len(oos) - 1, 1))["dsr"]}
    return {**out, "tier": evidence_tier(out, g["forward"])}


def _preview_line(res: RunResult, g: dict, root: Path | None) -> str | None:
    """tier_preview of a test that covers all the gate's days before the holdout, else None."""
    from .history import plan

    s, pl = res.spec, plan(g, today())
    if res.status != "done" or s.from_date > pl["segments"][0][1] or s.to_date < pl["holdout_start"]:
        return None
    p = tier_preview(res.trades, name=s.module.name, version=s.module.version, grid=len(s.module.grid()), g=g, root=root)
    return (f"- gate preview (the gate's {p['folds']} windows before the holdout, this one point): "
            f"{p['positive_folds']} of {p['folds']} windows positive, {p['oos_r']:+.1f} R, DSR {p['dsr']:.2f} "
            f"(N={p['n_trials']}): a pass would be {p['tier']}")


def _fmt_jpy(x) -> str:
    return "n/a" if x is None or (isinstance(x, float) and not math.isfinite(x)) else f"{x:+,.0f}"


def stats_lines(st: dict, deposit: float) -> list[str]:
    if not st or not st.get("trades"):
        return ["- trades: 0"]
    pf = "n/a" if st["pf"] is None else f"{st['pf']:.2f}"
    out = [f"- trades: {st['trades']}  win rate {st['win_rate']:.0%}  average hold {st['avg_hold_min']:.0f} min",
           f"- net: {_fmt_jpy(st['net'])} JPY ({st['net'] / deposit:+.2%} of {deposit:,.0f}), {st['net_r']:+.1f} R, "
           f"profit factor {pf}",
           f"- max drawdown: {_fmt_jpy(st['max_dd'])} JPY ({st['max_dd_pct']:+.2%}), {st['max_dd_r']:+.1f} R",
           "- exits: " + ", ".join(f"{k} {v}" for k, v in sorted(st["reasons"].items(), key=lambda kv: -kv[1]))]
    for title, key in (("by year", "by_year"), ("by side", "by_side"), ("by entry hour (server)", "by_hour")):
        out += ["", f"| {title} | trades | net JPY | R |", "|---|---:|---:|---:|"]
        out += [f"| {k} | {v['trades']} | {v['net']:+,.0f} | {v['r']:+.1f} |" for k, v in st[key].items()]
    if st.get("by_month"):
        out += ["", "| month | trades | net JPY | R |", "|---|---:|---:|---:|"]
        out += [f"| {k} | {v['trades']} | {v['net']:+,.0f} | {v['r']:+.1f} |" for k, v in st["by_month"].items()]
    return out


def test_text(res: RunResult, g: dict, note: str | None = None) -> str:
    s, deposit = res.spec, float(g["tester"]["deposit"])
    lines = [f"# fx gold test {s.module.name} v{s.module.version} ({s.run_id})", "",
             f"- window: {s.from_date} .. {s.to_date} (end exclusive), {s.module.timeframe}, real ticks, delay "
             f"{g['tester']['delay_ms']} ms, fixed {g['tester']['fixed_lots']} lots",
             f"- params: {json.dumps(s.params, sort_keys=True)}",
             f"- status: {res.status}" + (f" ({res.message})" if res.message else "")]
    if note:
        lines.append(f"- note: {note}")
    if res.status == "done":
        q = res.quality
        lines.append((f"- real-tick days: {q:.0%}" if q is not None else "- real-tick days: n/a")
                     + (f" (the broker's real ticks begin {res.real_from})" if res.real_from
                        else " (no real ticks reported in the tester journal)"))
        if res.mismatch:
            lines.append(f"- WARNING: the trade log does not match the tester: {res.mismatch}")
        skips = {k[5:]: v for k, v in res.summary.items() if k.startswith("skip_") and v not in ("0", "")}
        if skips:
            lines.append("- entries skipped by the framework: " + ", ".join(f"{k} {v}" for k, v in skips.items()))
        if res.summary.get("violations", "0") not in ("0", ""):
            lines.append(f"- WARNING: {res.summary['violations']} reads of an unclosed bar (shift < 1) were clamped "
                         "to shift 1: fix the module")
        lines += [""] + stats_lines(res.stats, deposit)
        days, gg = (s.to_date - s.from_date).days, g["gate"]
        per_holdout = len(res.trades) * int(g["holdout_days"]) / days if days else 0.0
        if 0 < per_holdout < int(gg["holdout_min_trades"]):
            lines += ["", f"- a slow module: about {per_holdout:.0f} trades in the gate's {g['holdout_days']} holdout "
                          f"days; below {gg['holdout_min_trades']} it needs {gg['slow_holdout_min_trades']} and "
                          "2021-2023 above 0"]
    return "\n".join(lines) + "\n"


# ------------------------------------------------------------------ gate request
def request_gate(path: str | Path, g: dict, root: Path | None = None) -> int:
    m = load_module(path, root)
    _not_short(m)
    grid = m.grid()
    if len(grid) > int(g["gate"]["max_grid"]):
        raise GoldRefused(f"grid of {len(grid)} points > gold.gate.max_grid {g['gate']['max_grid']}")
    with GoldRegistry(root=root) as reg:
        why = reg.tainted(m.name, m.version)
        if why:
            raise GoldRefused(f"{m.name} v{m.version} is tainted: {why}")
        back = reg.returned_job(m.name, m.version)          # the red team stopped it before the gate: once more
        if back is None and reg.gate_called(m.name, m.version):
            raise GoldRefused(f"{m.name} v{m.version} was already sent to the gate (one gate run per file version)")
        if back is not None and "resent" in json.loads(back["state_json"] or "{}"):
            raise GoldRefused(f"{m.name} v{m.version} was returned before the gate twice: that is final")
        if not any(r["status"] == "done" for r in reg.runs(version=m.version, kind="test")):
            raise GoldRefused(f"run `botterter fx gold test` on {m.name} v{m.version} once first (it must compile and "
                              "trade before it spends its one gate run)")
        run = research_run_id()
        if run is not None:
            n = sum(1 for r in reg.gate_calls_since(0) if r["research_run"] == run) + reg.resent_by(run)
            if n >= int(g["budget"]["gates_per_run"]):
                raise GoldRefused(f"this research run has sent {n} modules to the gate (gold.budget.gates_per_run)")
        if back is not None:
            return reg.resend(m.name, m.version, run)
        pin_module(m, root)
        return reg.request_gate(m.name, m.version, m.family, len(grid), run)


# ------------------------------------------------------------------ the evaluation
def _net_r(t: pd.DataFrame) -> tuple[float, float]:
    """(net R, net R with one more spread round trip per trade) of the trades whose risk is known."""
    if not len(t):
        return 0.0, 0.0
    t = t[t["risk_money"].fillna(0.0) > 0]
    r = float(t["r"].fillna(0.0).sum())
    return r, r - float((t["spread_cost"].fillna(0.0) / t["risk_money"]).sum())


def _old_years_ok(old: dict | None, gg: dict) -> tuple[bool, str]:
    """Did a slow module make money in 2021-2023? No figures (not run, no result) = no."""
    n = int(gg["slow_old_min_trades"])
    need = f"2021-2023 must be above 0 over at least {n} trades: "
    if not old or "hidden" not in old:
        return False, need + (old or {}).get("failed", "not run")
    h = old["hidden"]
    return h["avg_r"] > 0 and h["n"] >= n, need + f"{h['avg_r']:+.3f} R a trade, {h['n']} trades"


def evaluate(results: list[RunResult], grid: list[dict], g: dict, n_prior: int, from_d: date, to_d: date,
             h_start: date | None = None, old: dict | None = None, n_ideas: int = 0) -> tuple[bool, dict, dict]:
    """The pass rule on the trade lists of every grid point (same window, fixed lots). Returns (passed, checks,
    summary); checks map name -> (ok, message). n_prior, n_ideas: what the lane tried besides this grid, for the DSR
    (lane_trials of the registry, research_ideas). h_start: the holdout's first day (default: the newest
    gold.holdout_days; with the Dukascopy history, XM's first real-tick day). old: the chosen point on the old years
    (old_years.figures), needed by a slow module only."""
    gg, deposit = g["gate"], float(g["tester"]["deposit"])
    k = int(gg["wfo_folds"])
    h_start = h_start or to_d - timedelta(days=int(g["holdout_days"]))
    trades = [r.trades.copy() for r in results]
    for t in trades:
        # walk_forward picks a window's trades by "entry" against the daily index: the close day, as in daily_pnl
        t["entry"] = t["close_time"].dt.normalize() if len(t) else pd.Series(dtype="datetime64[ns]")
        t["ret"] = t["net"] / deposit if len(t) else pd.Series(dtype=float)
    pnls = [daily_pnl(t, from_d, to_d, deposit) for t in trades]
    stressed = []
    for t in trades:
        s = t.copy()
        if len(s):
            s["net"] = s["net"] - s["spread_cost"].fillna(0.0)
        stressed.append(daily_pnl(s, from_d, to_d, deposit))
    idx = pnls[0].index
    pre = idx < pd.Timestamp(h_start)
    idx_pre = idx[pre]
    pre_pnls = [p[pre] for p in pnls]
    pre_trades = [t[t["close_time"] < pd.Timestamp(h_start)] if len(t) else t for t in trades]
    checks: dict[str, tuple[bool, str]] = {}
    summary: dict = {"window": [from_d.isoformat(), to_d.isoformat()], "holdout_start": h_start.isoformat(),
                     "grid": grid, "deposit": deposit}

    quality = min((r.quality if r.quality is not None else 0.0) for r in results)
    checks["history"] = (quality >= float(gg["min_tick_quality"]),
                         f"real ticks on {quality:.1%} of trading days >= {float(gg['min_tick_quality']):.0%}")
    bad = [f"point {i}: {r.mismatch}" for i, r in enumerate(results) if r.mismatch]
    checks["log_matches_tester"] = (not bad, "; ".join(bad) or "the trade logs match the tester's own figures")
    if len(idx_pre) < 3 * (k + 2):
        checks["walk_forward"] = (False, f"only {len(idx_pre)} trading days before the holdout")
        return False, checks, summary

    oos_pnl, folds, oos_trades = walk_forward(pre_pnls, pre_trades, grid, idx_pre, k)
    s_parts = []
    for f in folds:
        a, b = pd.Timestamp(f["test_start"]), pd.Timestamp(f["test_end"])
        s = stressed[f["best"]]
        s_parts.append(s[(s.index >= a) & (s.index <= b)])
    s_oos = pd.concat(s_parts) if s_parts else pd.Series(dtype=float)
    oos_net = float(oos_pnl.sum() * deposit)
    s_net = float(s_oos.sum() * deposit)
    n_oos = int(len(oos_trades))
    pos = sum(1 for f in folds if f["test_return"] > 0)
    is_srs = [sharpe_per_bar(p) for p in pre_pnls]
    grid_var = float(np.var(is_srs, ddof=1)) if len(is_srs) > 1 else 0.0
    null_var = 1.0 / max(len(oos_pnl) - 1, 1)
    n_eff = len(grid) + int(n_prior) + int(n_ideas)
    dsr = deflated_sharpe(oos_pnl, n_eff, max(grid_var, null_var))

    best = int(np.argmax(is_srs))
    hold = trades[best]
    hold = hold[hold["close_time"] >= pd.Timestamp(h_start)] if len(hold) else hold
    h_net, h_n = float(hold["net"].sum()) if len(hold) else 0.0, int(len(hold))

    r_oos = oos_trades.sort_values("close_time")["r"].to_numpy(dtype=float) if n_oos else np.array([])
    sr_ann = sharpe_per_bar(oos_pnl) * math.sqrt(252)
    need = min_backtest_years(sr_ann, n_eff, 2.0)
    years = len(oos_pnl) / 252
    chosen = results[best]
    slip = slippage(chosen.trades[chosen.trades["close_time"] < pd.Timestamp(h_start)]) if len(chosen.trades) else \
        pd.Series(dtype=float)
    summary.update({
        "folds": folds, "oos_net": oos_net, "oos_net_stressed": s_net, "oos_trades": n_oos,
        "oos_r": float(np.nansum(r_oos)), "oos_max_dd_r": _dd(np.nan_to_num(r_oos)),
        "oos_max_dd_jpy": _dd(oos_trades.sort_values("close_time")["net"].to_numpy(dtype=float)) if n_oos else 0.0,
        "oos_sharpe": sr_ann, "dsr": dsr["dsr"], "n_eff": n_eff, "n_prior_lane": int(n_prior),
        "n_ideas": int(n_ideas),
        "positive_folds": pos, "holdout_net": h_net, "holdout_trades": h_n,
        "chosen": best, "params": grid[best], "tick_quality": quality, "evidence_years": years,
        "minbtl_years": None if math.isinf(need) else need,
        "avg_r_per_trade": float(np.nanmean(r_oos)) if n_oos else None,
        "sd_r_per_trade": float(np.nanstd(r_oos, ddof=1)) if n_oos > 1 else None,
        "tester_slippage": float(slip.mean()) if len(slip) else None,
        "tester_slippage_r": float((slip / chosen.trades.loc[slip.index, "sl_dist"]).mean()) if len(slip) else None,
        "trades_per_day": n_oos / max(len(oos_pnl), 1),
    })
    # (human decision 2026-12-23) the recent windows, their stressed costs and the holdout must be positive in JPY and
    # in R: at fixed lots JPY weighs the trades of volatile months more, while the live account risks the same % each
    h_r, _ = _net_r(hold)
    r_parts = []
    for f in folds:
        t = pre_trades[f["best"]]
        r_parts.append(_net_r(t[(t["entry"] >= pd.Timestamp(f["test_start"])) &
                                (t["entry"] <= pd.Timestamp(f["test_end"]))] if len(t) else t))
    summary["holdout_r"] = h_r
    checks["oos_net"] = (oos_net > 0, f"walk-forward out of sample {oos_net:+,.0f} JPY > 0 ({n_oos} trades)")
    checks["costs_stressed"] = (s_net > 0, f"one more spread round trip per trade: {s_net:+,.0f} JPY > 0")
    checks["window_consistency"] = (pos >= int(gg["min_positive_folds"]),
                                    f"{pos} of {len(folds)} windows positive >= {gg['min_positive_folds']}")
    checks["min_trades_oos"] = (n_oos >= int(gg["min_trades_oos"]), f"{n_oos} trades >= {gg['min_trades_oos']}")
    checks["deflated_sharpe"] = (dsr["dsr"] >= float(gg["min_dsr"]),
                                 f"DSR {dsr['dsr']:.3f} >= {gg['min_dsr']:g} (N={n_eff} = grid {len(grid)} + the "
                                 f"other gate trials of the GOLD lane {n_prior} + its research ideas {n_ideas})")
    need_n, slow_n = int(gg["holdout_min_trades"]), int(gg["slow_holdout_min_trades"])
    enough, count = h_n >= need_n, f"{h_n} trades >= {need_n}"
    summary["slow"] = slow_n <= h_n < need_n
    if summary["slow"]:
        enough, why = _old_years_ok(old, gg)
        count = f"{h_n} trades >= {slow_n}, fewer than {need_n}, so {why}"
        summary["old_years"] = old
    checks["holdout"] = (h_net > 0 and h_r > 0 and enough,
                         f"holdout from {h_start} at the params chosen before it: {h_net:+,.0f} JPY and {h_r:+.1f} R > 0, "
                         f"{count}")
    # (human decision 2026-12-21) the newest walk-forward windows weigh most: gold's regime changes, so a module only
    # has to work in the recent past (and the holdout); the older windows and the DSR are shown, not required
    n_rec = min(int(gg.get("recent_folds") or len(folds)), len(folds))
    rec = folds[-n_rec:] if n_rec else []
    rec_ret = float(sum(f["test_return"] for f in rec))
    rec_n = int(sum(int(f["test_trades"]) for f in rec))
    rec_s = float(sum(float(x.sum()) for x in s_parts[-n_rec:])) * deposit if n_rec else 0.0
    rec_r, rec_rs = (float(sum(x[i] for x in r_parts[-n_rec:])) if n_rec else 0.0 for i in (0, 1))
    rec_from = rec[0]["test_start"][:10] if rec else "?"
    summary.update({"recent_folds": n_rec, "recent_from": rec_from, "recent_net": rec_ret * deposit,
                    "recent_net_stressed": rec_s, "recent_trades": rec_n,
                    "recent_r": rec_r, "recent_r_stressed": rec_rs})
    checks["recent_windows"] = (rec_ret > 0 and rec_r > 0, f"the newest {n_rec} windows (from {rec_from}): {rec_ret * deposit:+,.0f} "
                                             f"JPY and {rec_r:+.1f} R > 0 ({rec_n} trades)")
    checks["recent_costs_stressed"] = (rec_s > 0 and rec_rs > 0, f"the newest {n_rec} windows with one more spread round trip per "
                                                  f"trade: {rec_s:+,.0f} JPY and {rec_rs:+.1f} R > 0")
    req = required_checks(g)
    passed = all(ok for k, (ok, _) in checks.items() if req is None or k in req)
    summary["required"] = sorted(checks) if req is None else [k for k in checks if k in req]
    return passed, checks, summary


ALWAYS_REQUIRED = ("history", "log_matches_tester", "walk_forward", "holdout")
CHECK_NAMES = ("history", "log_matches_tester", "walk_forward", "oos_net", "costs_stressed", "window_consistency",
               "min_trades_oos", "deflated_sharpe", "holdout", "recent_windows", "recent_costs_stressed")


def required_checks(g: dict) -> set[str] | None:
    """The checks a pass needs (gold.gate.required; None = every check). The data, log and holdout checks always."""
    req = g["gate"].get("required")
    return None if req is None else set(req) | set(ALWAYS_REQUIRED)


def report_text(m: Module, job_id: int, passed: bool, checks: dict, summary: dict, results: list[RunResult],
                g: dict, root: Path | None = None, research: bool = False) -> str:
    """The report for humans (state/fx/gold/gate_reports/, Discord), or with `research` the one research runs read
    (reports/fx_gold/gate/): no figure of the holdout, only whether it passed (2026-12-23: by-month figures of the holdout
    and whole-window nets were in it, so the next version could be tuned on them)."""
    deposit = float(summary.get("deposit") or g["tester"]["deposit"])
    h_from = pd.Timestamp(summary["holdout_start"]) if summary.get("holdout_start") else None

    def seen(t: pd.DataFrame) -> pd.DataFrame:
        return t[t["close_time"] < h_from] if research and h_from is not None and len(t) else t

    if research and "holdout" in checks:
        checks = {**checks, "holdout": (checks["holdout"][0], f"holdout from {summary.get('holdout_start')}: "
                                        "its figures are not shown to research runs")}
    lines = [f"# GOLD gate: {m.name} v{m.version} — {'PASS' if passed else 'FAIL'}", "",
             f"- job {job_id}, family {m.family}, {m.timeframe}, grid {len(summary.get('grid', []))} points",
             f"- window {summary.get('window', ['?', '?'])[0]} .. {summary.get('window', ['?', '?'])[1]}; holdout from "
             f"{summary.get('holdout_start')}; real ticks, delay {g['tester']['delay_ms']} ms, fixed "
             f"{g['tester']['fixed_lots']} lots, deposit {deposit:,.0f} {g['tester']['currency']}",
             f"- risk limits {limits_hash(root)}, framework {results[0].summary.get('build_hash', '?') if results else '?'}",
             *([f"- data: " + "; ".join(f"{sym} {f} .. {t}" for sym, f, t in summary["segments"])
                + (" (walk-forward on the Dukascopy custom symbol, holdout on XM's real ticks)"
                   if len(summary["segments"]) > 1 else " (XM's real ticks)")]
               if summary.get("segments") else []),
             *([f"- use of the hidden days: {summary['holdout_uses']} versions, this one included, have been judged so far "
                "on a holdout that overlaps this one by at least half (looks outside the gate: "
                "wiki/fx_gold/hidden_use.md)"] if summary.get("holdout_uses") else []),
             *(["- SEEN: yes (the idea came from looking at the demo's trades or the newest 90 days): the checks are the "
                "same, but for a live candidacy only its own trades on the demo count, not the holdout"] if m.seen else []),
             "", "| check | needed for a pass | ok | detail |", "|---|---|---|---|"]
    req = required_checks(g)
    lines += [f"| {k} | {'yes' if req is None or k in req else 'shown only'} | {'yes' if ok else 'NO'} | {msg} |"
              for k, (ok, msg) in checks.items()]
    if summary.get("folds"):
        lines += ["", "| window | params | trades | return (of deposit) |", "|---|---|---:|---:|"]
        lines += [f"| {f['test_start'][:10]} .. {f['test_end'][:10]} | {json.dumps(f['params'], sort_keys=True)} | "
                  f"{f['test_trades']} | {f['test_return']:+.2%} |" for f in summary["folds"]]
        lines += ["", f"- chosen params (before the holdout; the forward host trades these): "
                      f"{json.dumps(summary['params'], sort_keys=True)}",
                  f"- out of sample: {summary['oos_r']:+.1f} R, max drawdown {summary['oos_max_dd_r']:+.1f} R / "
                  f"{summary['oos_max_dd_jpy']:+,.0f} JPY, annualised Sharpe {summary['oos_sharpe']:.2f}, "
                  f"{summary['trades_per_day']:.2f} trades per day",
                  f"- entry vs the signal's mid in the tester: {summary['tester_slippage']} (price units)"]
        if "seen" in (summary.get("old_years") or {}):
            lines.append("- the chosen point on the old years (M1 bars, costs as today): "
                         + old_years.line(summary["old_years"], research))
        best = results[summary["chosen"]]
        lines += ["", "## Chosen point " + ("before the holdout" if research else "over the whole window")] + \
            stats_lines(trade_stats(seen(best.trades), deposit), deposit)
    if research and results:
        lines += ["", "Figures of the grid points below: before the holdout only."]
    lines += ["", "| point | params | trades | net JPY | real-tick days | MT5 report |", "|---:|---|---:|---:|---:|---|"]
    for i, r in enumerate(results):
        q = "n/a" if r.quality is None else f"{r.quality:.0%}"
        t = seen(r.trades)
        n, net = (len(t), float(t["net"].sum()) if len(t) else 0.0) if research else \
            (r.stats.get("trades", 0), r.stats.get("net", 0))
        lines.append(f"| {i} | {json.dumps(r.spec.params, sort_keys=True)} | {n} | {net:+,.0f} | {q} | "
                     f"{'(not shown)' if research else r.report_html or 'n/a'} |")
    return "\n".join(lines) + "\n"


# ------------------------------------------------------------------ the worker
def _segments(state: dict, g: dict) -> list[tuple[str, date, date]]:
    """The job's data segments [(symbol, from, to)]; jobs queued before plan 1 have one, on gold.symbol."""
    if "segments" in state:
        return [(s, date.fromisoformat(f), date.fromisoformat(t)) for s, f, t in state["segments"]]
    f, t = (date.fromisoformat(x) for x in state["window"])
    return [(str(g["symbol"]), f, t)]


def _job_specs(m: Module, job_id: int, state: dict, g: dict) -> list[RunSpec]:
    """One spec per grid point and data segment (segment-major: index = segment x points + point), with run ids
    fixed in the job state (a manual import needs them)."""
    grid, run_ids, out = m.grid(), state["run_ids"], []
    for k, (sym, f, t) in enumerate(_segments(state, g)):
        for i, p in enumerate(grid):
            out.append(RunSpec("gate", m, p, f, t, run_id=run_ids[k * len(grid) + i], job_id=job_id, symbol=sym))
    return out


def combine_points(results: list[RunResult], n_points: int) -> list[RunResult]:
    """Per grid point, its segments' runs as one: trades and days concatenated, the lowest tick quality, every
    mismatch. The first segment's run carries the spec and the build hash."""
    out = []
    for i in range(n_points):
        parts = results[i::n_points]
        if len(parts) == 1:
            out.append(parts[0])
            continue
        r = RunResult(parts[0].spec, "done", run_dir=parts[0].run_dir)
        tr = [p.trades for p in parts if len(p.trades)]
        r.trades = (pd.concat(tr, ignore_index=True).sort_values("close_time", kind="stable").reset_index(drop=True)
                    if tr else parts[0].trades)
        r.daily = pd.concat([p.daily for p in parts], ignore_index=True)
        r.summary = parts[0].summary
        r.quality = min((p.quality if p.quality is not None else 0.0) for p in parts)
        bad = [f"{p.spec.symbol or 'xm'}: {p.mismatch}" for p in parts if p.mismatch]
        r.mismatch = "; ".join(bad) or None
        r.report_html = parts[-1].report_html
        out.append(r)
    return out


def _load_result(t: Tester, spec: RunSpec) -> RunResult:
    """A finished point from its files in state/fx/gold/runs/<run>/ (recorded earlier)."""
    d = t.p.runs / spec.run_id
    res = RunResult(spec, "done", run_dir=d)
    from .tester import read_summary, reconcile

    res.summary = read_summary(d / f"{spec.run_id}_summary.csv")
    res.trades = read_trades(d / f"{spec.run_id}.csv")
    res.daily = read_daily(d / f"{spec.run_id}_daily.csv")
    res.stats = trade_stats(res.trades, float(t.g["tester"]["deposit"]))
    res.real_from = read_real_from(d)
    if res.real_from is None:                       # recorded before the journal was read: read it now
        res.real_from = run_real_from(t.g, spec, t.root)
        if res.real_from is not None:
            write_real_from(d, res.real_from)
    res.quality = tick_quality(res.daily, spec.from_date, spec.to_date, int(t.g["tester"]["min_ticks_per_day"]),
                               res.real_from)
    html = d / f"gold_{spec.run_id}.htm"
    from .tester import parse_html_report

    res.mismatch = reconcile(res.trades, res.summary, parse_html_report(html) if html.exists() else {"parsed": False})
    res.report_html = str(html) if html.exists() else None
    return res


def full_report_path(name: str, version: str, root: Path | None = None) -> Path:
    """The report with the holdout's figures: under state/, which research agents cannot read."""
    return paths(root).state / "gate_reports" / f"{name}_{version}.md"


def write_reports(m: Module, job_id: int, passed: bool, checks: dict, summary: dict, results: list[RunResult],
                  g: dict, root: Path | None) -> None:
    for out, research in ((paths(root).reports / "gate" / f"{m.name}_{m.version}.md", True),
                          (full_report_path(m.name, m.version, root), False)):
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(report_text(m, job_id, passed, checks, summary, results, g, root, research), encoding="utf-8")


def _finish(reg: GoldRegistry, job, m: Module, passed: bool, checks: dict, summary: dict, results: list[RunResult],
            g: dict, root: Path | None) -> str:
    write_reports(m, int(job["id"]), passed, checks, summary, results, g, root)
    out = paths(root).reports / "gate" / f"{m.name}_{m.version}.md"
    # the exact file that was gated, where the reviewer and later research runs can read it
    out.with_suffix(".mqh").write_bytes(m.text.encode("utf-8"))
    rel = out.relative_to(paths(root).root).as_posix()
    reg.record_gate_result(int(job["id"]), m.name, m.version, m.family, passed, checks, summary, rel)
    reg.update_job(int(job["id"]), "done", {"passed": bool(passed), "report": rel})
    return rel


def _fail_job(reg: GoldRegistry, job, m: Module | None, name: str, version: str, family: str, reason: str,
              detail: str, g: dict, root: Path | None) -> None:
    checks = {reason: (False, detail)}
    if m is not None:
        _finish(reg, job, m, False, checks, {}, [], g, root)
    else:
        reg.record_gate_result(int(job["id"]), name, version, family, False, checks, {}, "")
        reg.update_job(int(job["id"]), "done", {"passed": False, "reason": reason})


def process_job(reg: GoldRegistry, job, g: dict, root: Path | None, tester: Tester, budget_s: float) -> str:
    """Advance one gate job as far as `budget_s` allows. Returns its status."""
    if research_lock_held(root):           # its end removes every verdict written meanwhile (see fail below)
        return "running"
    jid, name, version = int(job["id"]), job["name"], job["version"]
    call = reg._one("select * from gate_calls where name = ? and version = ?", (name, version))
    family = call["family"] if call else "gold_other"
    try:
        m = load_pinned(name, version, root)
    except (LintError, FileNotFoundError, UnicodeDecodeError) as e:
        _fail_job(reg, job, None, name, version, family, "lint", f"the pinned file does not load: {e}", g, root)
        return "done"
    why = reg.tainted(name, version)
    if why:
        _fail_job(reg, job, m, name, version, family, "tainted", why, g, root)
        return "done"
    state = json.loads(job["state_json"] or "{}")
    if "window" not in state:
        from .history import plan, readiness
        from .tester import new_run_id

        why = readiness(g, root)
        if why:
            log.info("gold gate job %s waits: %s", jid, why)
            return "waiting"
        pl = plan(g, today())
        segs = pl["segments"]
        state = {"window": [segs[0][1].isoformat(), segs[-1][2].isoformat()],
                 "segments": [[s, f.isoformat(), t.isoformat()] for s, f, t in segs],
                 "holdout_start": pl["holdout_start"].isoformat(),
                 "run_ids": [new_run_id("gate") for _ in range(len(segs) * len(m.grid()))],
                 "done": [], "timeouts": 0}
        reg.update_job(jid, "running", state)
    if state.get("fail"):                  # a failure found while a research run was going on: recorded now
        _fail_job(reg, job, m, name, version, family, state["fail"][0], state["fail"][1], g, root)
        return "done"

    def fail(reason: str, detail: str) -> str:
        """(2026-12-24) No verdict is written while a research run is going on: its wrapper removes every gate_results
        row added meanwhile (research.GOLD_WORKER_TABLES). Job 22 passed 6 minutes into a run and lost its row."""
        if research_lock_held(root):
            reg.update_job(jid, "running", {"fail": [reason, detail]})
            return "running"
        _fail_job(reg, job, m, name, version, family, reason, detail, g, root)
        return "done"

    specs = _job_specs(m, jid, state, g)
    t0 = time.time()
    for i, spec in enumerate(specs):
        if i in state["done"]:
            continue
        if research_lock_held(root):
            return "running"
        if time.time() - t0 > budget_s:
            return "running"
        try:
            res = tester.run(spec, lock_wait_s=0)
        except TesterBusy as e:
            log.info("gold gate job %s waits: %s", jid, e)
            return "running"
        except TesterUnavailable as e:
            return _to_manual(reg, job, m, specs, str(e), tester)
        if res.status == "compile_error":
            return fail("compile", res.message[:500])
        if res.status == "not_run":     # the tester agent never started (memory): the next worker run tries again
            log.info("gold gate job %s point %s did not start: %s", jid, i, res.message)
            return "running"
        if res.status == "timeout":
            reg.record_run(res.record())          # recorded, or the journal scan would taint the version
            from .tester import new_run_id

            state["timeouts"] = int(state.get("timeouts", 0)) + 1
            state["run_ids"][i] = new_run_id("gate")          # a retry is a new run (run ids are unique records)
            reg.update_job(jid, "running", {"timeouts": state["timeouts"], "run_ids": state["run_ids"]})
            specs = _job_specs(m, jid, state, g)
            if state["timeouts"] >= 2:
                return _to_manual(reg, job, m, specs, f"two tester timeouts ({res.message})", tester)
            return "running"
        reg.record_run(res.record())
        if res.status == "failed" and NO_SUMMARY in (res.message or "") \
                and int(state.get("no_summary", 0)) < GATE_NO_SUMMARY_RETRIES:
            # (2026-12-22) the tester sometimes stops after ~10 s without the framework's logs (jobs 4 and 5 failed
            # so, never evaluated): a flake, not a verdict on the module. Retried as a new run by the next worker run
            from .tester import new_run_id

            state["no_summary"] = int(state.get("no_summary", 0)) + 1
            state["run_ids"][i] = new_run_id("gate")
            reg.update_job(jid, "running", {"no_summary": state["no_summary"], "run_ids": state["run_ids"]})
            log.info("gold gate job %s point %s: no summary, retry %s of %s next run", jid, i, state["no_summary"],
                     GATE_NO_SUMMARY_RETRIES)
            return "running"
        if res.status != "done":
            return fail("tester", f"point {i}: {res.message}")
        state["done"] = sorted(set(state["done"]) | {i})
        reg.update_job(jid, "running", {"done": state["done"]})
    if research_lock_held(root):           # a run started during the last point: evaluated after it (see fail above)
        return "running"
    return finish_job(reg, reg.job(jid), m, g, root, tester)


def job_results(job, m: Module, g: dict, tester: Tester) -> list[RunResult]:
    """A finished job's result per grid point, read from its recorded runs."""
    specs = _job_specs(m, int(job["id"]), json.loads(job["state_json"] or "{}"), g)
    return combine_points([_load_result(tester, s) for s in specs], len(m.grid()))


def _wants_old_years(checks: dict, summary: dict, g: dict) -> bool:
    """Only the small number of holdout trades keeps this module from a pass."""
    req = required_checks(g)
    return bool(summary.get("slow")) and summary["holdout_net"] > 0 and summary["holdout_r"] > 0 and \
        all(ok for k, (ok, _) in checks.items() if k != "holdout" and (req is None or k in req))


def _run_old_years(reg: GoldRegistry, job, m: Module, state: dict, summary: dict, trades: pd.DataFrame,
                   tester: Tester) -> dict | None:
    """The chosen point on the old years, kept in the job's state. None = no result yet: the next worker run tries
    again, GATE_OLD_YEARS_TRIES times at most (a version has one gate run, and the terminal can crash at start)."""
    jid = int(job["id"])
    try:
        old, why = old_years.run(tester, reg, m, summary["params"],
                                 trades[trades["close_time"] < pd.Timestamp(summary["holdout_start"])], jid)
    except TesterBusy as e:
        log.info("gold gate job %s waits: %s", jid, e)
        reg.update_job(jid, "running")
        return None
    except TesterUnavailable as e:
        old, why = None, str(e)
    if old is None:
        tries = int(state.get("old_years_tries", 0)) + 1
        log.info("gold gate job %s: no result on the old years (%s of %s): %s", jid, tries, GATE_OLD_YEARS_TRIES, why)
        if tries < GATE_OLD_YEARS_TRIES:
            reg.update_job(jid, "running", {"old_years_tries": tries})
            return None
        old = {"failed": f"no result in {tries} tester runs ({why})"}
    reg.update_job(jid, "running", {"old_years": old})
    return old


def finish_job(reg: GoldRegistry, job, m: Module, g: dict, root: Path | None, tester: Tester) -> str:
    state = json.loads(job["state_json"] or "{}")
    results = job_results(job, m, g, tester)
    from_d, to_d = (date.fromisoformat(x) for x in state["window"])
    hs = date.fromisoformat(state["holdout_start"]) if state.get("holdout_start") else None

    def judge(old: dict | None) -> tuple[bool, dict, dict]:
        return evaluate(results, m.grid(), g, reg.lane_trials(m.name, m.version), from_d, to_d, hs, old,
                        research_ideas(reg, root))

    passed, checks, summary = judge(state.get("old_years"))
    if "old_years" not in state and _wants_old_years(checks, summary, g):
        old = _run_old_years(reg, job, m, state, summary, results[summary["chosen"]].trades, tester)
        if old is None or research_lock_held(root):      # a run began meanwhile: the verdict waits for its end
            return "running"
        passed, checks, summary = judge(old)
    summary["segments"] = [list(s) for s in state.get("segments", [])]
    if "holdout_net" in summary:
        summary["holdout_uses"] = reg.holdout_uses(m.name, m.version, date.fromisoformat(summary["holdout_start"]), to_d)
    if m.seen:
        summary["seen"] = True               # for the texts; the grading reads the pinned file itself
    _finish(reg, job, m, passed, checks, summary, results, g, root)
    return "done"


def _to_manual(reg: GoldRegistry, job, m: Module, specs: list[RunSpec], reason: str, tester: Tester) -> str:
    d = manual_package(tester, m, specs, int(job["id"]), reason)
    reg.update_job(int(job["id"]), "manual", {"manual_reason": reason, "manual_dir": str(d),
                                              "manual_requested": time.time()})
    return "manual"


def import_manual(job_id: int, cfg: dict, g: dict, root: Path | None = None, tester: Tester | None = None) -> str:
    """Take in the logs a human's manual tester runs wrote (Common\\Files\\botterter_gold\\<run>*.csv)."""
    def no_research_run() -> None:
        if research_lock_held(root):
            raise GoldRefused("a gold research run is going on and its end would remove the verdict: import again "
                              "after it")

    no_research_run()
    t = tester or Tester(cfg, g, root)
    with GoldRegistry(root=root) as reg:
        job = reg.job(job_id)
        if job is None:
            raise GoldRefused(f"no gate job {job_id}")
        if job["status"] not in ("manual", "running", "queued"):
            raise GoldRefused(f"job {job_id} is {job['status']}")
        m = load_pinned(job["name"], job["version"], root)
        state = json.loads(job["state_json"] or "{}")
        specs = _job_specs(m, job_id, state, g)
        missing = []
        for i, spec in enumerate(specs):
            if i in state.get("done", []):
                continue
            res = t.collect(spec)
            if res.status != "done":
                missing.append(f"{spec.run_id}: {res.message}")
                continue
            rec = res.record()             # started by a human: when is not known
            rec["result_json"]["manual"] = True
            reg.record_run(rec)
            state["done"] = sorted(set(state.get("done", [])) | {i})
            reg.update_job(job_id, None, {"done": state["done"]})
        if missing:
            return "still missing:\n" + "\n".join(missing)
        no_research_run()                  # one may have started while the logs were read
        st = finish_job(reg, reg.job(job_id), m, g, root, t)
        if st != "done":
            return f"{m.name} v{m.version}: imported; the worker still has to run it on the old years"
        r = reg.gate_result(m.name, m.version)
        return f"{m.name} v{m.version}: {'PASS' if r['passed'] else 'FAIL'} ({r['report']})"


def run_gate_jobs(cfg: dict, g: dict, root: Path | None = None, tester: Tester | None = None,
                  budget_s: float = 40 * 60) -> list[str]:
    """The worker's gate step: queued / running jobs in order (manual ones wait for an import)."""
    out = []
    if research_lock_held(root):
        return ["a gold research run is going on: gate jobs wait"]
    t = tester or Tester(cfg, g, root)
    with GoldRegistry(root=root) as reg:
        for job in reg.jobs(("queued", "running")):
            st = process_job(reg, job, g, root, t, budget_s)
            if st == "waiting":
                from .history import readiness

                out.append(f"job {job['id']} {job['name']} v{job['version']}: waits ({readiness(g, root)})")
                break
            out.append(f"job {job['id']} {job['name']} v{job['version']}: {st}")
            if st == "running":
                break
    return out


def scan_taints(g: dict, root: Path | None = None) -> list[str]:
    """Runs of GoldTest_ experts in the tester's journals that botterter did not record -> taints.

    (2026-12-25) Not a run that botterter started itself: the PC was restarted, or the process stopped, while the tester
    ran. Its own note of the start (Tester._execute) is recorded instead, as aborted, and counts as a test. Before, a
    cut-off test or old-years check took its version away, also one on the forward demo."""
    term = terminal_dir(g)
    if not term.exists():
        return []
    out, started = [], None
    with GoldRegistry(root=root) as reg:
        known = reg.known_run_ids()
        for job in reg.jobs():           # manual jobs: a human runs these ids before the import
            known |= set(json.loads(job["state_json"] or "{}").get("run_ids", []))
        for r in scan_journal(term, known, journal_cache(root)):
            if r["run_id"] in known or reg.tainted(r["name"], r["version"]):
                continue
            # the inputs were not found in the journal: match the window instead
            if r["run_id"] is None and any(_same_window(x, r) for x in reg.runs(name=r["name"], version=r["version"])):
                continue
            if started is None:
                started = [read_json(p) for p in sorted(paths(root).runs.glob(f"*/{STARTED_FILE}"))]
            own = next((x for x in started if x and x["run_id"] not in known and r["run_id"] in (None, x["run_id"])
                        and (x["name"], x["version"]) == (r["name"], r["version"]) and _same_window(x, r)), None)
            if own:
                reg.record_run(own)
                known.add(own["run_id"])
                log.warning("tester run %s of %s v%s was cut off before it was recorded: counted, no taint",
                            own["run_id"], r["name"], r["version"])
                continue
            reason = (f"tester journal {r['file']}: a run of {r['expert']} {r['from']} .. {r['to']} "
                      f"(RunId {r['run_id'] or 'none'}) that botterter did not record")
            reg.taint(r["name"], r["version"], reason)
            out.append(f"{r['name']} v{r['version']}: {reason}")
    return out


def _same_window(rec, r: dict) -> bool:
    """A recorded run and a journal line of the same window (the ini's ToDate is a day earlier: tester.ini_to_date)."""
    fr, to = (date.fromisoformat(r[k].replace(".", "-")) for k in ("from", "to"))
    ends = (to.isoformat(), (to + timedelta(days=1)).isoformat())
    return rec["from_date"] == fr.isoformat() and rec["to_date"] in ends
