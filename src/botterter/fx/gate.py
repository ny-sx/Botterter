"""FX validation gate (stage 2, 2026-12-18): `botterter fx backtest strategies/fx/<name>.py [--dry-run]`.

The same principles as the HL and equity gates, on Dukascopy history with XM-like costs (fx/backtest.py):
- walk-forward over PARAM_GRID: each test window trades the params with the best Sharpe on everything before it
  (`wfo_folds` windows over ~12 years of H1 data; M5 .. M30 strategies have M1 data since 2024 only).
- deflated Sharpe with N = grid + earlier FX trials of the family + earlier versions of the file
  (state/fx_registry.sqlite: FX trials never mix with HL or equity trials).
- costs x2, the share of positive windows, a random-direction test, the holdout (the newest `holdout_days`: research
  sessions never see them), at least `min_history_years` of out-of-sample data.
- causality: weights recomputed on history cut at decision rows must equal the full run's; and LOOKBACK: the last
  row computed from only LOOKBACK bars (and each EXTRA_TIMEFRAMES lookback), as the engine passes them, must equal it.
- returns are UNLEVERED: the engine's Kelly leverage scales return and cost alike. A PASS records the out-of-sample
  Sharpe; the engine then sizes this exact file version at that Sharpe x sharpe_haircut instead of the probe Sharpe.
"""
from __future__ import annotations

import json
import logging
import math
import time
from pathlib import Path

import numpy as np
import pandas as pd

from ..backtest.gate import (GateReport, causality_cuts, min_backtest_years, sign_flip_pvalue, stitch,
                             walk_forward)
from ..backtest.metrics import deflated_sharpe, fmt_metrics, sharpe_per_bar, summarize
from ..config import PROJECT_ROOT
from ..strategy import file_hash
from .backtest import FxCostModel, bars_per_year, build_cost_model, gate_config, run
from .history import FxHistory
from .strategy import FX_FAMILIES, FxBars, FxStrategy, LoadedStrategy, StrategyError, load

log = logging.getLogger(__name__)
REGISTRY_FILE = "fx_registry.sqlite"
LIVE_STATUSES = ("paper", "live_small", "live")


def registry(root: Path | None = None):
    from ..pipeline.registry import Registry

    return Registry((root or PROJECT_ROOT) / "state" / REGISTRY_FILE)


def strategy_path(path: str | Path, root: Path | None = None) -> Path:
    base = ((root or PROJECT_ROOT) / "strategies" / "fx").resolve()
    p = Path(path)
    p = (p if p.is_absolute() else (root or PROJECT_ROOT) / p).resolve()
    if p.parent == base / "lab":
        raise ValueError(f"{path}: files of the demo lab are judged forward there, not by the gate (fx/lab.py). "
                         "After a lab alarm a human may move the file unchanged to strategies/fx/ and gate it there")
    if p.parent != base or p.suffix != ".py" or p.name.startswith("_"):
        raise ValueError(f"FX strategies must be files strategies/fx/<name>.py, got {path}")
    return p


def load_fx(path: str | Path, root: Path | None = None) -> tuple[LoadedStrategy, str]:
    p = strategy_path(path, root)
    h = file_hash(p.read_bytes())
    ls = load(p)
    if not ls.version or not h.startswith(ls.version):
        raise StrategyError(f"{p.name} changed while it was read")
    return ls, h


def validate(ls: LoadedStrategy, g: dict) -> None:
    cls = type(ls.strategy)
    if cls.FAMILY not in FX_FAMILIES:
        raise StrategyError(f"{ls.name}: FAMILY must be one of {FX_FAMILIES}, got {cls.FAMILY!r}")
    unknown = set(cls.PARAM_GRID) - set(cls.PARAMS)
    if unknown:
        raise StrategyError(f"{ls.name}: PARAM_GRID keys {sorted(unknown)} are not in PARAMS (the values the engine "
                            "trades before the gate chose)")
    n = len(cls.grid())
    if n > int(g["max_grid"]):
        raise StrategyError(f"{ls.name}: PARAM_GRID has {n} combinations > max_grid {g['max_grid']}")


def _weights(strat: FxStrategy, bars: FxBars) -> pd.DataFrame:
    w = strat.weights(bars)
    if not isinstance(w, pd.DataFrame):
        raise StrategyError("weights() must return a DataFrame")
    extra = set(w.columns) - set(strat.SYMBOLS)
    if extra:
        raise StrategyError(f"weights for symbols not in SYMBOLS: {sorted(extra)}")
    w = w.reindex(index=bars.index, columns=list(bars.close.columns)).astype(float)
    return w.where(np.isfinite(w), 0.0).fillna(0.0)


def check_causality(cls: type[FxStrategy], params: dict, bars: FxBars, full_w: pd.DataFrame,
                    n_checks: int = 8) -> tuple[tuple[bool, str], tuple[bool, str]]:
    """(causality, lookback). Causality: weights on history cut after row c equal the full run's last rows.
    Lookback: the row computed from what the engine passes (LOOKBACK bars, each extra timeframe's lookback)."""
    n = len(bars.index)
    if n < 50:
        return (True, "skipped (too little data)"), (True, "skipped (too little data)")
    strat = cls(**params)
    cols = list(bars.close.columns)
    for c in causality_cuts(full_w, n, n_checks):
        ts = int(bars.index[c])
        a = full_w.iloc[max(0, c - 2): c + 1].fillna(0.0)
        b = strat.weights(bars.asof(ts)).reindex(index=a.index, columns=cols).astype(float).fillna(0.0)
        if not np.allclose(a.to_numpy(), b.to_numpy(), atol=1e-9):
            return (False, f"{params}: look-ahead at {pd.Timestamp(ts, unit='ms')} (weights change when later bars "
                           "are removed)"), (True, "not checked")
    for c in causality_cuts(full_w, n, n_checks):
        ts = int(bars.index[c])
        live = bars.asof(ts, cls.LOOKBACK, dict(cls.EXTRA_TIMEFRAMES))
        if len(live.index) < cls.LOOKBACK:
            continue
        b = strat.weights(live)
        b = b.reindex(columns=cols).astype(float).fillna(0.0).iloc[-1] if len(b) else pd.Series(0.0, index=cols)
        a = full_w.iloc[c].fillna(0.0)
        if not np.allclose(a.to_numpy(), b.to_numpy(), atol=1e-6):
            return (True, f"ok ({params})"), (
                False, f"{params}: at {pd.Timestamp(ts, unit='ms')} the engine's view (LOOKBACK {cls.LOOKBACK} bars"
                       f"{', extra ' + json.dumps(cls.EXTRA_TIMEFRAMES) if cls.EXTRA_TIMEFRAMES else ''}) gives other "
                       "weights than the full history: raise LOOKBACK or drop the dependence on the window start")
    return (True, f"ok ({params})"), (True, f"ok ({params}, LOOKBACK {cls.LOOKBACK})")


def prepare(ls: LoadedStrategy, hist: FxHistory, cfg: dict, limits: dict) -> tuple[FxBars, FxCostModel]:
    missing = hist.missing(ls.symbols, ls.tf)
    for tf in ls.extra_tfs:
        missing += [f"{s} ({tf})" for s in hist.missing(ls.symbols, tf)]
    if missing:
        raise StrategyError(f"{ls.name}: no history for {missing} (fx_duka, or XM bars in fx_xm_hist: "
                            "`botterter fx xm-history --symbols ...`; dukascopy.xm_map maps XM names)")
    bars = hist.bars(ls.tf, ls.symbols, ls.extra_tfs)
    cm = build_cost_model(hist, bars, cfg, limits)
    xm = sorted(f"{s} {tf} <- {v.split(':', 1)[1]}" for (s, tf), v in hist.sources.items() if v.startswith("xm:"))
    if xm:
        cm.info["notes"].append("XM bars stand in for Dukascopy (no delisted CFDs, H1 ~2021-12+): " + ", ".join(xm))
    return bars, cm


def dev_check(ls: LoadedStrategy, hist: FxHistory, cfg: dict, limits: dict) -> dict:
    """--dry-run: the first chunk only (training data of every window) plus the causality and LOOKBACK checks.
    Nothing out of sample is shown or logged."""
    g = gate_config(cfg)
    validate(ls, g)
    bars, cm = prepare(ls, hist, cfg, limits)
    k = int(g["wfo_folds"])
    end = int(bars.index[max(int(len(bars.index) / (k + 2)) - 1, 0)])
    dev = bars.asof(end)
    cmd = _cut_costs(cm, dev)
    cls = type(ls.strategy)
    out = {"dev_window": (str(pd.Timestamp(int(dev.index[0]), unit="ms").date()),
                          str(pd.Timestamp(end, unit="ms").date())), "runs": [], "notes": cm.info["notes"]}
    ws = []
    for params in cls.grid():
        w = _weights(cls(**params), dev)
        r = run(w, dev, cmd)
        out["runs"].append({"params": params, "metrics": summarize(r.pnl, r.trades, bars_per_year(dev),
                                                                   costs=r.costs)})
        ws.append((params, w))
    out["causality"], out["lookback"] = _all_causal(cls, dev, ws)
    return out


def _cut_costs(cm: FxCostModel, bars: FxBars) -> FxCostModel:
    import dataclasses

    idx = bars.index
    return dataclasses.replace(cm, **{f: getattr(cm, f).reindex(idx) for f in
                                      ("half", "swap_long", "swap_short", "roll", "event_ret", "event_runs")})


def _all_causal(cls, bars, runs) -> tuple[tuple[bool, str], tuple[bool, str]]:
    causal, look = (True, "ok"), (True, "ok")
    for params, w in runs:
        c, lb = check_causality(cls, params, bars, w)
        if not c[0]:
            return c, lb
        causal = c
        if not lb[0]:
            look = lb
        elif look[0]:
            look = lb
    return causal, look


def evaluate_fx(ls: LoadedStrategy, hist: FxHistory, cfg: dict, limits: dict, reg=None,
                code_hash: str | None = None, mode: str = "direct") -> GateReport:
    g = gate_config(cfg)
    validate(ls, g)
    cls = type(ls.strategy)
    bars, cm = prepare(ls, hist, cfg, limits)
    bpy = bars_per_year(bars)
    k = int(g["wfo_folds"])
    grid = cls.grid()
    reg = reg if reg is not None else registry()
    variants = 0
    if code_hash is not None:
        variants = reg.variant_trials(ls.name, code_hash)
        reg.log_gate_call(ls.name, cls.FAMILY, code_hash, len(grid), mode)
    prior = reg.prior_family_trials(ls.name, cls.FAMILY)

    runs = []
    for params in grid:
        w = _weights(cls(**params), bars)
        runs.append((params, w, run(w, bars, cm)))
    index = runs[0][2].pnl.index
    # the out-of-sample stretch starts where every symbol has data (a symbol listed later would make the first
    # windows a different strategy)
    first = int(np.argmax(bars.close.notna().all(axis=1).to_numpy())) if len(index) else 0
    pnls = [r[2].pnl.iloc[first:] for r in runs]
    idx = index[first:]
    oos_pnl, folds, trades_oos = walk_forward(pnls, [r[2].trades for r in runs], grid, idx, k)
    oos = summarize(oos_pnl, trades_oos, bpy)
    is_srs = [sharpe_per_bar(p) for p in pnls]
    grid_var = float(np.var(is_srs, ddof=1)) if len(is_srs) > 1 else 0.0
    null_var = 1.0 / max(len(oos_pnl) - 1, 1)
    n_eff = len(grid) + int(prior) + int(variants)
    dsr = deflated_sharpe(oos_pnl, n_eff, max(grid_var, null_var))
    costs_oos = stitch([r[2].costs.iloc[first:] for r in runs], folds)
    p_flip, _ = sign_flip_pvalue(oos_pnl, costs_oos, int(g["sign_flip_n"]))

    traded = sorted({int(np.argmax(is_srs)), *(f["best"] for f in folds)})
    causal, look = _all_causal(cls, bars, [(runs[i][0], runs[i][1]) for i in traded])

    frac = sum(f["test_return"] > 0 for f in folds) / len(folds) if folds else 0.0
    hold_days = float(g["holdout_days"])
    h_start = idx[-1] - pd.Timedelta(days=hold_days)
    h_ret = float((1 + oos_pnl[oos_pnl.index > h_start]).prod() - 1)

    mult = float(g["cost_stress_mult"])
    stressed = cm.scaled(mult)
    s_pnl = stitch([run(r[1], bars, stressed).pnl.iloc[first:] for r in runs], folds)
    s_oos = summarize(s_pnl, None, bpy)

    years = len(oos_pnl) / bpy
    need = min_backtest_years(oos["sharpe"], n_eff, float(g["min_required_t"]))
    conf = 0.0 if math.isinf(need) else min(1.0, years / need) if need > 0 else 1.0
    best = int(np.argmax(is_srs))
    wb = runs[best][1]
    oos.update({"holdout_return": h_ret, "data_confidence": conf, "minbtl_years": None if math.isinf(need) else need,
                "evidence_years": years, "code_hash": code_hash, "domain": "mt5", "timeframe": ls.tf,
                "cost_total": float(costs_oos.sum()),
                "turnover_per_year": float((wb - wb.shift(1).fillna(0.0)).abs().sum(axis=1).mean() * bpy)})
    checks = {
        "causality": causal,
        "lookback": look,
        "history": (years >= float(g["min_history_years"]),
                    f"{years:.1f} years out of sample >= {g['min_history_years']:g}"),
        "min_trades_oos": (oos.get("trades", 0) >= int(g["min_trades_oos"]),
                           f"{oos.get('trades', 0)} >= {g['min_trades_oos']}"),
        "oos_return": (oos["total_return"] > 0 and oos["sharpe"] > float(g["min_oos_sharpe"]),
                       f"unlevered {oos['total_return']:+.2%}, SR {oos['sharpe']:.2f} > {g['min_oos_sharpe']:g}"),
        "deflated_sharpe": (dsr["dsr"] > float(g["min_dsr"]),
                            f"DSR {dsr['dsr']:.3f} > {g['min_dsr']:g} (N={n_eff} = grid {len(grid)} + earlier FX "
                            f"trials in family {prior} + earlier versions {variants})"),
        "costs_stressed": (s_oos["total_return"] > 0, f"costs x{mult:g}: {s_oos['total_return']:+.2%} > 0"),
        "sign_flip": (p_flip < float(g["sign_flip_max_p"]),
                      f"p={p_flip:.3f} < {g['sign_flip_max_p']:g} (random daily directions, costs kept)"),
        "window_consistency": (frac >= float(g["min_positive_fold_frac"]),
                               f"{frac:.0%} of {len(folds)} windows positive >= {float(g['min_positive_fold_frac']):.0%}"),
        "holdout": (h_ret > 0, f"last {hold_days:g} days (hidden from research): {h_ret:+.2%} > 0"),
    }
    bres = runs[best][2]
    return GateReport(
        strategy=ls.name, family=cls.FAMILY, timeframe=ls.tf,
        period=(str(idx[0].date()), str(idx[-1].date())), n_symbols=len(ls.symbols), n_trials=len(grid),
        passed=all(ok for ok, _ in checks.values()), checks=checks, oos=oos, dsr=dsr, folds=folds,
        best_full=summarize(bres.pnl, bres.trades, bpy, bres.positions, bres.costs),
        best_full_params=runs[best][0], final_params=runs[best][0],
        cost={"spread_mult": g["spread_mult"], "spread_floor_bps": g["spread_floor_bps"],
              "slippage_bps": g["slippage_bps"], "event_cost_mult": g["event_cost_mult"],
              "swap_credit": g["swap_credit"], "classes": cm.info["classes"], "notes": cm.info["notes"]},
        robustness={"stressed": {"mult": mult, "oos": s_oos}, "data_confidence": conf, "n_trials": n_eff},
        oos_pnl=oos_pnl,
    )


def write_report(rep: GateReport, path: str, out_dir: Path | None = None) -> Path:
    out_dir = out_dir or PROJECT_ROOT / "reports" / "fx_backtests"
    out_dir.mkdir(parents=True, exist_ok=True)
    p = out_dir / f"{rep.strategy}_{time.strftime('%Y%m%d-%H%M%S')}.md"
    lines = [f"# {rep.strategy} (MT5 / XM, {rep.timeframe}) — {'PASS' if rep.passed else 'FAIL'}", "",
             f"- file: `{path}`  code hash {rep.oos.get('code_hash')}",
             f"- family {rep.family}, period {rep.period[0]} .. {rep.period[1]} (out of sample), {rep.n_symbols} "
             f"symbols, grid {rep.n_trials}, final params {json.dumps(rep.final_params)}",
             "- returns are UNLEVERED (the engine's Kelly leverage multiplies return and cost alike); history = "
             "Dukascopy bid candles, costs = XM-like estimates (below)"]
    lines += [f"- cost note: {n}" for n in rep.cost.get("notes", [])]
    lines += [f"- costs: {json.dumps({k: v for k, v in rep.cost.items() if k != 'notes'})}",
              f"- turnover {rep.oos.get('turnover_per_year', float('nan')):.0f} x a year (one side, unlevered)", "",
              "## Checks", "", "| check | ok | detail |", "|---|---|---|"]
    lines += [f"| {k} | {'✅' if ok else '❌'} | {msg} |" for k, (ok, msg) in rep.checks.items()]
    lines += ["", "## Out of sample (stitched)", "",
              fmt_metrics({k: v for k, v in rep.oos.items() if isinstance(v, (int, float)) and not isinstance(v, bool)}),
              "", "## Windows", "", "| test window | params | return | trades |", "|---|---|---|---|"]
    lines += [f"| {f['test_start'][:10]} .. {f['test_end'][:10]} | {json.dumps(f['params'])} | "
              f"{f['test_return']:+.2%} | {f['test_trades']} |" for f in rep.folds]
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return p


def gate_verdicts(root: Path | None = None) -> dict[str, dict]:
    """Each gated strategy's latest recorded run: name -> {code_hash, validated, sharpe, params, status}.
    validated = that run passed and the strategy is paper / live: the engine sizes exactly that file version at this
    Sharpe x sharpe_haircut (fx/engine.py `_sharpe`). Not validated = the gate failed it or its reviewer rejected
    it: that version trades in the demo lab (fx/lab.py lane_of); without a lab it is not traded
    (engine.trade_rejected)."""
    p = (root or PROJECT_ROOT) / "state" / REGISTRY_FILE
    if not p.exists():
        return {}
    reg = registry(root)
    out = {}
    try:
        for row in reg.list():
            r = reg.db.execute("select passed, oos_json, params_json from runs where name = ? order by ts desc "
                               "limit 1", (row["name"],)).fetchone()
            if r is None:
                continue
            oos = json.loads(r["oos_json"] or "{}")
            if not oos.get("code_hash"):
                continue
            ok = bool(r["passed"]) and row["status"] in LIVE_STATUSES and oos.get("sharpe") is not None
            out[row["name"]] = {"code_hash": oos["code_hash"], "validated": ok,
                                "sharpe": float(oos["sharpe"]) if ok else None,
                                "params": json.loads(r["params_json"] or "{}"), "status": row["status"]}
    finally:
        reg.db.close()
    return out


def validated_sharpes(root: Path | None = None) -> dict[str, dict]:
    """The validated subset of gate_verdicts: name -> {code_hash, sharpe, params}."""
    return {n: {k: v[k] for k in ("code_hash", "sharpe", "params")}
            for n, v in gate_verdicts(root).items() if v["validated"]}


def run_backtest_cli(path: str, dry_run: bool, cfg: dict, limits: dict, data_dir: Path | None = None) -> str:
    ls, h = load_fx(path)
    if dry_run:
        d = dev_check(ls, FxHistory.load(cfg, data_dir), cfg, limits)           # research cut applies
        lines = [f"{ls.name}: development window {d['dev_window'][0]} .. {d['dev_window'][1]} (training data only; "
                 "no out-of-sample result is shown)"]
        lines += [f"  cost note: {n}" for n in d["notes"]]
        for r in d["runs"]:
            lines.append(f"  {r['params']}: {fmt_metrics(r['metrics'])}")
        lines.append(f"  causality: {d['causality'][1]}")
        lines.append(f"  lookback: {d['lookback'][1]}")
        return "\n".join(lines)
    reg = registry()
    rep = evaluate_fx(ls, FxHistory.load(cfg, data_dir, respect_cutoff=False), cfg, limits, reg, code_hash=h,
                      mode="recorded")
    rp = write_report(rep, str(path))
    status = reg.record_gate(rep, str(strategy_path(path)), str(rp))
    failed = ", ".join(rep.failed_checks()) or "none"
    return (f"{ls.name}: {'PASS' if rep.passed else 'FAIL'} -> {status} (failed: {failed})\n"
            f"  unlevered {rep.oos['total_return']:+.2%}, SR {rep.oos['sharpe']:.2f}, DSR {rep.dsr['dsr']:.3f}, "
            f"holdout {rep.oos['holdout_return']:+.2%}\n  report: {rp}")
