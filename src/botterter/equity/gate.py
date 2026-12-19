"""Equity validation gate: `botterter eq backtest strategies/eq/<file>.py` (stage 2, added 2026-12-15).

Same principles as the HL gate (backtest/gate.py), on daily US stocks with moomoo costs:
- walk-forward: params picked on everything before each test window (wfo_folds windows over ~12 years).
- every check that measures skill is on ALPHA = strategy return - beta x SPY return (beta fitted on the stitched
  out-of-sample returns). A long-only book earns the market's drift without any edge; only alpha counts.
- deflated Sharpe with N = grid + earlier equity trials of the family + earlier versions of the file
  (state/eq_registry.sqlite: equity trials never mix with HL trials).
- causality re-run on truncated data, costs x2, share of positive windows, random-direction test, holdout (the
  newest `holdout_days`, hidden from research sessions), and "shorting": short weights fail while
  config/moomoo_risk_limits.yaml allow_short is false (true since 2026-12-15: margin account dedicated to the app).
Strategies live in strategies/eq/ (HL tools never look there) and subclass botterter.strategy.Strategy with
TIMEFRAME = "1d" and FAMILY in EQ_FAMILIES; weights(md) receives an EqMarketData.
"""
from __future__ import annotations

import inspect
import json
import logging
import math
import time
import types
from pathlib import Path

import numpy as np
import pandas as pd

from ..backtest.gate import (GateReport, check_causality_all, min_backtest_years, sign_flip_pvalue,
                             stitch)
from ..backtest.metrics import deflated_sharpe, fmt_metrics, sharpe_per_bar, summarize
from ..config import PROJECT_ROOT
from ..strategy import Strategy, file_hash
from . import sessions
from .costs import build_cost_model, commission_course, run_equity_backtest, stress

log = logging.getLogger(__name__)

EQ_FAMILIES = ("eq_cross_section", "eq_event", "eq_timing", "eq_pairs", "eq_ml", "eq_lead", "eq_other")
REGISTRY_FILE = "eq_registry.sqlite"


def registry(root: Path | None = None):
    from ..pipeline.registry import Registry

    return Registry((root or PROJECT_ROOT) / "state" / REGISTRY_FILE)


def strategy_path(path: str | Path, root: Path | None = None) -> Path:
    base = ((root or PROJECT_ROOT) / "strategies" / "eq").resolve()
    p = Path(path)
    p = (p if p.is_absolute() else (root or PROJECT_ROOT) / p).resolve()
    if p.parent != base or p.suffix != ".py" or p.name.startswith("_"):
        raise ValueError(f"equity strategies must be files strategies/eq/<name>.py, got {path}")
    return p


def load_eq_strategy(path: str | Path, root: Path | None = None) -> tuple[type[Strategy], str]:
    """Read the file once, hash and execute exactly those bytes (as backtest does for HL strategies)."""
    p = strategy_path(path, root)
    src = p.read_bytes()
    mod = types.ModuleType(f"strategies.eq.{p.stem}")
    mod.__file__ = str(p)
    exec(compile(src, str(p), "exec"), mod.__dict__)
    found = [o for o in mod.__dict__.values() if inspect.isclass(o) and issubclass(o, Strategy)
             and o is not Strategy and o.__module__ == mod.__name__]
    if len(found) != 1:
        raise ValueError(f"{p} must define exactly one Strategy subclass, found {len(found)}")
    found[0].SOURCE_FILE = str(p)
    return found[0], file_hash(src)


def _validate(cls: type[Strategy]) -> None:
    if cls.FAMILY not in EQ_FAMILIES:
        raise ValueError(f"{cls.NAME}: FAMILY must be one of {EQ_FAMILIES}, got {cls.FAMILY!r}")
    if cls.TIMEFRAME != "1d":
        raise ValueError(f"{cls.NAME}: equity strategies run on TIMEFRAME = '1d'")
    sessions.check_exit(sessions.check_point(getattr(cls, "EXECUTION", "close")), getattr(cls, "EXIT", None))


def for_strategy(strategy_cls: type[Strategy], md):
    """md at the strategy's EXECUTION point (and EXIT, session holding), starting at the first day with fill prices
    there."""
    md = md.for_execution(getattr(strategy_cls, "EXECUTION", "close"), getattr(strategy_cls, "EXIT", None))
    if md.execution in ("pre", "post") or md.exit in ("pre", "post"):
        start = md.fill_start()
        if start is None:
            raise ValueError(f"{strategy_cls.NAME}: no {md.execution}-market prices (eq_klines ktype=60m_ext)")
        md = md.window(start, None)
    return md


def market_returns(md, bench: str) -> pd.Series:
    """The benchmark's return over the same intervals as the strategy's P&L rows."""
    if getattr(md, "exit", None) is not None:
        e, x = md.round_trip()
        return (x[bench] / e[bench] - 1).fillna(0.0)
    fills = md.fill_prices()
    if fills is None:
        return md.market(bench).pct_change(fill_method=None)
    return fills[bench].ffill(limit=2).pct_change(fill_method=None)


def _weights(strat: Strategy | pd.DataFrame, md, tradable: pd.DataFrame) -> pd.DataFrame:
    w = strat if isinstance(strat, pd.DataFrame) else strat.weights(md)
    w = w.reindex(index=md.index, columns=md.symbols).astype(float).fillna(0.0)
    return w.where(tradable, 0.0)


def _masked(strategy_cls: type[Strategy], min_usd: float) -> type[Strategy]:
    """The strategy as the gate trades it: weights zeroed where the name is not tradable. The causality re-run must
    see the same mask (the mask itself is causal: a trailing median), otherwise a strategy holding a name on an
    untradable day showed a false look-ahead (found 2026-12-18 on 2015 bars without turnover)."""

    class Masked(strategy_cls):
        def weights(self, md):
            return _weights(strategy_cls.weights(self, md), md, md.tradable(min_usd))

    Masked.__name__, Masked.__qualname__, Masked.__module__ = (strategy_cls.__name__, strategy_cls.__qualname__,
                                                               strategy_cls.__module__)
    return Masked


def _alpha(pnl: pd.Series, mkt: pd.Series) -> tuple[pd.Series, float]:
    m = mkt.reindex(pnl.index).fillna(0.0)
    v = float(m.var(ddof=1)) if len(m) > 2 else 0.0
    beta = float(pnl.cov(m) / v) if v > 0 else 0.0
    return pnl - beta * m, beta


def walk_forward_alpha(pnls: list[pd.Series], trades: list[pd.DataFrame], grid: list[dict], mret: pd.Series,
                       index: pd.DatetimeIndex, k: int) -> tuple[pd.Series, list[dict], pd.DataFrame]:
    """As backtest.gate.walk_forward, but each window's params are those with the best ALPHA Sharpe on the training
    data before it (beta fitted on that training data only), so a param set is never chosen for riding the market."""
    bounds = np.linspace(0, len(index), k + 2).astype(int)
    parts, folds, oos_trades = [], [], []
    for i in range(1, k + 1):
        tr, te = slice(bounds[0], bounds[i]), slice(bounds[i], bounds[i + 1])
        scores = [sharpe_per_bar(_alpha(p.iloc[tr], mret)[0]) for p in pnls]
        best = int(np.nanargmax(scores)) if np.isfinite(scores).any() else 0
        part = pnls[best].iloc[te]
        parts.append(part)
        t0, t1 = index[te.start], index[te.stop - 1]
        t = trades[best]
        tt = t[(t["entry"] >= t0) & (t["entry"] <= t1)] if len(t) else t
        oos_trades.append(tt)
        folds.append({"test_start": str(t0), "test_end": str(t1), "params": grid[best], "best": best,
                      "train_alpha_sharpe_bar": scores[best], "test_return": float((1 + part).prod() - 1),
                      "test_trades": int(len(tt))})
    trades_oos = pd.concat(oos_trades) if oos_trades else pd.DataFrame(columns=["ret", "bars"])
    return pd.concat(parts), folds, trades_oos


def dev_check(strategy_cls: type[Strategy], md, mcfg: dict) -> dict:
    """--dry-run: the first chunk only (training data of every window) plus the causality check. Nothing out of
    sample is shown or logged."""
    _validate(strategy_cls)
    md = for_strategy(strategy_cls, md)
    gcfg, ccfg = mcfg.get("gate") or {}, mcfg.get("costs") or {}
    k = int(gcfg.get("wfo_folds", 6))
    end = md.index[int(len(md.index) / (k + 2)) - 1]
    dev = md.truncated(end)
    cost = build_cost_model(dev, ccfg, gcfg)
    trad = dev.tradable(float(gcfg.get("min_day_dollar_volume", 2e7)))
    out = {"dev_window": (str(dev.index[0].date()), str(end.date())), "execution": md.execution, "runs": []}
    ws = []
    for params in strategy_cls.grid():
        w = _weights(strategy_cls(**params), dev, trad)
        r = run_equity_backtest(w, dev, cost, float(ccfg.get("borrow_annual", 0.015)))
        a, beta = _alpha(r.pnl, market_returns(dev, gcfg.get("benchmark", "US.SPY")))
        out["runs"].append({"params": params, "raw": summarize(r.pnl, r.trades, dev.bars_per_year()),
                            "alpha": summarize(a, None, dev.bars_per_year()), "beta": beta,
                            "shorts": bool((w < 0).any().any())})
        ws.append((params, w))
    out["causality"] = check_causality_all(_masked(strategy_cls, float(gcfg.get("min_day_dollar_volume", 2e7))), dev, ws)
    return out


def evaluate_equity(strategy_cls: type[Strategy], md, mcfg: dict, limits, reg=None, code_hash: str | None = None,
                    mode: str = "direct") -> GateReport:
    _validate(strategy_cls)
    md = for_strategy(strategy_cls, md)
    gcfg, ccfg = mcfg.get("gate") or {}, mcfg.get("costs") or {}
    k = int(gcfg.get("wfo_folds", 6))
    borrow = float(ccfg.get("borrow_annual", 0.015))
    bench = gcfg.get("benchmark", "US.SPY")
    bpy = md.bars_per_year()
    cost = build_cost_model(md, ccfg, gcfg)
    trad = md.tradable(float(gcfg.get("min_day_dollar_volume", 2e7)))
    grid = strategy_cls.grid()
    reg = reg if reg is not None else registry()
    variants = prior = 0
    if code_hash is not None:
        variants = reg.variant_trials(strategy_cls.NAME, code_hash)
        reg.log_gate_call(strategy_cls.NAME, strategy_cls.FAMILY, code_hash, len(grid), mode)
    prior = reg.prior_family_trials(strategy_cls.NAME, strategy_cls.FAMILY)

    runs = []
    for params in grid:
        w = _weights(strategy_cls(**params), md, trad)
        runs.append((params, w, run_equity_backtest(w, md, cost, borrow)))
    mret = market_returns(md, bench)
    oos_pnl, folds, trades_oos = walk_forward_alpha([r[2].pnl for r in runs], [r[2].trades for r in runs], grid,
                                                    mret, md.index, k)
    alpha, beta = _alpha(oos_pnl, mret)
    oos = summarize(oos_pnl, trades_oos, bpy)
    a_oos = summarize(alpha, None, bpy)

    is_srs = [sharpe_per_bar(_alpha(r[2].pnl, mret)[0]) for r in runs]
    grid_var = float(np.var(is_srs, ddof=1)) if len(is_srs) > 1 else 0.0
    null_var = 1.0 / max(len(alpha) - 1, 1)
    n_eff = len(grid) + int(prior) + int(variants)
    dsr = deflated_sharpe(alpha, n_eff, max(grid_var, null_var))
    costs_oos = stitch([r[2].costs + r[2].funding for r in runs], folds)
    p_flip, _ = sign_flip_pvalue(alpha, costs_oos, int(gcfg.get("sign_flip_n", 1000)))

    traded = sorted({int(np.argmax(is_srs)), *(f["best"] for f in folds)})
    causal = check_causality_all(_masked(strategy_cls, float(gcfg.get("min_day_dollar_volume", 2e7))), md,
                                 [(runs[i][0], runs[i][1]) for i in traded])
    shorts = any(bool((runs[i][1] < 0).any().any()) for i in traded)

    a_folds = [{**f, "test_alpha": float(alpha.loc[pd.Timestamp(f["test_start"]):pd.Timestamp(f["test_end"])].sum())}
               for f in folds]
    frac = sum(f["test_alpha"] > 0 for f in a_folds) / len(a_folds) if a_folds else 0.0
    hold_days = float(gcfg.get("holdout_days", 365))
    h_start = md.index[-1] - pd.Timedelta(days=hold_days)
    h_alpha = float(alpha[alpha.index > h_start].sum())
    h_ret = float((1 + oos_pnl[oos_pnl.index > h_start]).prod() - 1)

    mult = float(gcfg.get("cost_stress_mult", 2.0))
    stressed = stress(cost, mult)
    s_pnl = stitch([run_equity_backtest(r[1], md, stressed, borrow * mult).pnl for r in runs], folds)
    s_alpha, _ = _alpha(s_pnl, mret)
    s_oos = summarize(s_pnl, None, bpy)

    years = len(alpha) / bpy
    need = min_backtest_years(a_oos["sharpe"], n_eff, float(gcfg.get("min_required_t", 1.645)))
    conf = 0.0 if math.isinf(need) else min(1.0, years / need) if need > 0 else 1.0
    oos.update({"beta": beta, "alpha_total": float(alpha.sum()), "alpha_sharpe": a_oos["sharpe"],
                "alpha_max_drawdown": a_oos["max_drawdown"], "holdout_alpha": h_alpha, "holdout_return": h_ret,
                "data_confidence": conf, "minbtl_years": None if math.isinf(need) else need,
                "evidence_years": years, "code_hash": code_hash, "domain": "moomoo", "execution": md.execution})
    # survey #10 (2026-12-16, reference only): one-side monthly turnover of the in-sample best params; anomalies
    # above ~50 %/month rarely survive costs (Novy-Marx & Velikov 2016)
    wb = runs[int(np.argmax(is_srs))][1]
    oos["monthly_turnover_one_side"] = float(wb.fillna(0.0).diff().abs().sum(axis=1).mean() / 2 * 21) if len(wb) > 1 else 0.0

    min_frac = float(gcfg.get("min_positive_fold_frac", 0.67))
    checks = {
        "causality": causal,
        "shorting": (not shorts or limits.allow_short,
                     "long only" if not shorts else
                     f"uses short weights; allow_short={limits.allow_short} (config/moomoo_risk_limits.yaml)"),
        "min_trades_oos": (oos.get("trades", 0) >= gcfg.get("min_trades_oos", 30),
                           f"{oos.get('trades', 0)} >= {gcfg.get('min_trades_oos', 30)}"),
        "oos_alpha": (alpha.sum() > 0 and a_oos["sharpe"] > float(gcfg.get("min_oos_sharpe", 0.0)),
                      f"alpha {alpha.sum():+.4f} (sum of daily), SR {a_oos['sharpe']:.2f}, beta {beta:.2f}; "
                      f"raw return {oos['total_return']:+.2%}"),
        "deflated_sharpe": (dsr["dsr"] > float(gcfg.get("min_dsr", 0.5)),
                            f"DSR(alpha) {dsr['dsr']:.3f} > {gcfg.get('min_dsr', 0.5)} (N={n_eff} = grid {len(grid)} "
                            f"+ earlier equity trials in family {prior} + earlier versions {variants})"),
        "oos_drawdown": (abs(oos["max_drawdown"]) <= float(gcfg.get("max_oos_drawdown", 0.25)),
                         f"|{oos['max_drawdown']:.4f}| <= {gcfg.get('max_oos_drawdown', 0.25)}"),
        "costs_stressed": (s_alpha.sum() > 0, f"alpha with costs and borrow x{mult:g}: {s_alpha.sum():+.4f} > 0 "
                                              f"(raw {s_oos['total_return']:+.2%})"),
        "sign_flip": (p_flip < float(gcfg.get("sign_flip_max_p", 0.05)),
                      f"p={p_flip:.3f} < {gcfg.get('sign_flip_max_p', 0.05)} (alpha, random daily directions)"),
        "window_consistency": (frac >= min_frac, f"{frac:.0%} of {len(a_folds)} windows with positive alpha "
                                                 f">= {min_frac:.0%}"),
        "holdout": (h_alpha > 0, f"last {hold_days:g} days (hidden from research): alpha {h_alpha:+.4f} > 0, "
                                 f"raw {h_ret:+.2%}"),
    }
    best = int(np.argmax(is_srs))
    bres = runs[best][2]
    return GateReport(
        strategy=strategy_cls.NAME, family=strategy_cls.FAMILY, timeframe="1d",
        period=(str(md.index[0].date()), str(md.index[-1].date())), n_symbols=len(md.symbols), n_trials=len(grid),
        passed=all(ok for ok, _ in checks.values()), checks=checks, oos=oos, dsr=dsr, folds=a_folds,
        best_full=summarize(bres.pnl, bres.trades, bpy, bres.positions, bres.costs, bres.funding),
        best_full_params=runs[best][0], final_params=runs[best][0],
        cost={"commission_course": commission_course(ccfg),
              "commission_bps": ccfg.get("commission_bps") if commission_course(ccfg) == "basic" else None,
              "advanced_course": cost.advanced, "fx_bps": ccfg.get("fx_bps"),
              "spread_tiers_bps": ccfg.get("spread_tiers_bps"), "borrow_annual": borrow,
              "delay_bars": cost.delay_bars, "max_gross": cost.max_gross},
        robustness={"stressed": {"mult": mult, "alpha": float(s_alpha.sum()), "oos": s_oos},
                    "data_confidence": conf, "n_trials": n_eff},
        oos_pnl=oos_pnl,
    )


def write_report(rep: GateReport, path: str, out_dir: Path | None = None) -> Path:
    out_dir = out_dir or PROJECT_ROOT / "reports" / "eq_backtests"
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    p = out_dir / f"{rep.strategy}_{stamp}.md"
    lines = [f"# {rep.strategy} (moomoo / US equities) — {'PASS' if rep.passed else 'FAIL'}", "",
             f"- file: `{path}`  code hash {rep.oos.get('code_hash')}",
             f"- execution {rep.oos.get('execution', 'close')}, family {rep.family}, period {rep.period[0]} .. {rep.period[1]}, {rep.n_symbols} symbols, "
             f"grid {rep.n_trials}, final params {json.dumps(rep.final_params)}",
             f"- costs: {json.dumps(rep.cost)}",
             "- survivorship: the universe is today's most traded names; results on the past are optimistic.",
             f"- one-side turnover {rep.oos.get('monthly_turnover_one_side', float('nan')):.0%} per month (reference: "
             "anomalies above ~50 %/month rarely survive costs, Novy-Marx & Velikov 2016)", "",
             "## Checks", "", "| check | ok | detail |", "|---|---|---|"]
    lines += [f"| {k} | {'✅' if ok else '❌'} | {msg} |" for k, (ok, msg) in rep.checks.items()]
    lines += ["", "## Out of sample (stitched)", "", fmt_metrics({k: v for k, v in rep.oos.items()
                                                                 if isinstance(v, (int, float))}), "",
              "## Windows", "", "| test window | params | return | alpha |", "|---|---|---|---|"]
    lines += [f"| {f['test_start'][:10]} .. {f['test_end'][:10]} | {json.dumps(f['params'])} | "
              f"{f['test_return']:+.2%} | {f['test_alpha']:+.4f} |" for f in rep.folds]
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return p


def revalidate(path: str, data_dir: Path | None = None, reg=None, mcfg: dict | None = None, limits=None) -> dict:
    """Re-run the gate on the newest data outside the research agent's control (2026-12-17): after an agent run
    promotes a strategy to paper (agent/research.py) and weekly for live strategies (signal worker,
    equity/signals.revalidate_due). Logged as gate call mode 'revalidate' under the same code hash, so it adds no
    trial; nothing is recorded in `runs` and the status does not change here."""
    from .data import EqMarketData
    from .settings import load_moomoo_limits, load_moomoo_settings

    cls, h = load_eq_strategy(path)
    md = EqMarketData.load(data_dir, respect_cutoff=False)
    rep = evaluate_equity(cls, md, mcfg if mcfg is not None else load_moomoo_settings(),
                          limits if limits is not None else load_moomoo_limits(),
                          reg if reg is not None else registry(), code_hash=h, mode="revalidate")
    return {"name": cls.NAME, "passed": bool(rep.passed), "failed_checks": rep.failed_checks(), "code_hash": h,
            "alpha_total": rep.oos.get("alpha_total"), "alpha_sharpe": rep.oos.get("alpha_sharpe"),
            "dsr": rep.dsr.get("dsr"), "holdout_alpha": rep.oos.get("holdout_alpha")}


def run_backtest_cli(path: str, dry_run: bool, mcfg: dict, limits, data_dir: Path | None = None) -> str:
    from .data import EqMarketData

    cls, h = load_eq_strategy(path)
    if dry_run:
        md = EqMarketData.load(data_dir)                 # research cutoff applies
        d = dev_check(cls, md, mcfg)
        lines = [f"{cls.NAME}: development window {d['dev_window'][0]} .. {d['dev_window'][1]} (training data only; "
                 f"no out-of-sample result is shown)"]
        for r in d["runs"]:
            lines.append(f"  {r['params']}: alpha SR {r['alpha']['sharpe']:.2f}, raw {fmt_metrics(r['raw'])}, "
                         f"beta {r['beta']:.2f}{', SHORTS' if r['shorts'] else ''}")
        lines.append(f"  causality: {d['causality'][1]}")
        return "\n".join(lines)
    md = EqMarketData.load(data_dir, respect_cutoff=False)
    reg = registry()
    rep = evaluate_equity(cls, md, mcfg, limits, reg, code_hash=h, mode="recorded")
    rp = write_report(rep, str(path))
    status = reg.record_gate(rep, str(strategy_path(path)), str(rp))
    failed = ", ".join(rep.failed_checks()) or "none"
    return (f"{cls.NAME}: {'PASS' if rep.passed else 'FAIL'} -> {status} (failed: {failed})\n"
            f"  alpha {rep.oos['alpha_total']:+.4f}, alpha SR {rep.oos['alpha_sharpe']:.2f}, beta {rep.oos['beta']:.2f}, "
            f"raw {rep.oos['total_return']:+.2%}, DSR {rep.dsr['dsr']:.3f}\n  report: {rp}")

