"""Validation gate: walk-forward parameter selection, out-of-sample stitching, deflated Sharpe,
causality (look-ahead) check. Deterministic — the agent proposes strategies, this decides."""
from __future__ import annotations

import dataclasses
import logging
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import yaml

from ..config import PROJECT_ROOT
from ..strategy import Strategy
from .data import MarketData
from .engine import BacktestResult, CostModel, run_backtest
from .metrics import deflated_sharpe, expected_max_t, sharpe_per_bar, summarize

log = logging.getLogger(__name__)


def load_gate_config(root: Path = PROJECT_ROOT) -> dict:
    return yaml.safe_load((root / "config" / "gate.yaml").read_text(encoding="utf-8"))


def load_max_gross(root: Path = PROJECT_ROOT) -> float:
    risk = yaml.safe_load((root / "config" / "risk_limits.yaml").read_text(encoding="utf-8"))
    return float(risk.get("max_leverage", 3))


# "ml" (2026-12-16, human decision): the combination family - composites of pre-registered hypotheses and ML
# combiners (discovery/combo.py, discovery/ml.py); its trials never mix with the single-signal families
FAMILIES = ("funding_oi", "wallet", "listing_event", "lead_lag", "other", "ml")


def rules_hash(root: Path = PROJECT_ROOT) -> str:
    """Version of the rules a result was judged under (gate thresholds + reviewer prompt + risk limits).
    Stored with every gate run and review, so a result judged under older rules is visible as such.
    gate.yaml is hashed as parsed values without the paper_* keys: paper promotion settings and comments do not
    change how a backtest was judged."""
    import hashlib
    import json

    import yaml

    h = hashlib.sha256()
    g = root / "config" / "gate.yaml"
    if g.exists():
        rules = {k: v for k, v in (yaml.safe_load(g.read_text(encoding="utf-8")) or {}).items()
                 if not str(k).startswith("paper_")}
        h.update(json.dumps(rules, sort_keys=True, default=str).encode("utf-8"))
    for rel in ("agents/prompts/reviewer.md", "config/risk_limits.yaml"):
        p = root / rel
        h.update(p.read_bytes() if p.exists() else b"")
    return h.hexdigest()[:12]


def estimate_slippage_bps(md: MarketData, floor_bps: float, min_samples: int = 100,
                          days: float = 30) -> dict[str, float]:
    """Median top-of-book half spread per symbol from sampled HL L2 over the last `days` of the window
    (symbols with enough samples). Bounded in time so the query does not grow with the whole L2 history."""
    hi = md.end_ms + md.tf_ms
    lo = hi - int(days * 86_400_000)
    try:
        df = md.con.execute(f"""
            with l as (select ts, symbol, side, px from l2 where level = 0 and ts between {lo} and {hi})
            select symbol, median((a.px - b.px) / ((a.px + b.px) / 2)) / 2 * 1e4 as half_spread_bps
            from (select ts, symbol, px from l where side = 'bid') b
            join (select ts, symbol, px from l where side = 'ask') a using (ts, symbol)
            group by symbol having count(*) >= {int(min_samples)}""").df()
    except Exception:
        return {}
    return {r.symbol: max(floor_bps, float(r.half_spread_bps)) for r in df.itertuples()}


def tiered_slippage_bps(md: MarketData, tiers: list[list[float]]) -> dict[str, float]:
    """Liquidity-tier slippage for every symbol from its median daily notional volume.
    tiers: [[min_daily_usd, bps], ...] sorted by min_daily_usd descending."""
    vol = md.daily_notional_usd()
    tiers = sorted(tiers, key=lambda t: -t[0])
    out = {}
    for sym, v in vol.items():
        v = 0.0 if pd.isna(v) else float(v)
        out[sym] = next((float(bps) for lo, bps in tiers if v >= lo), float(tiers[-1][1]))
    return out


def explore_screens_in_family(family: str, db: Path | None = None) -> str:
    """Hypothesis explorations of the same family before this gate run, reported next to the deflated Sharpe but
    NOT added to its N (review round 2, 2026-12-09): explorations use Binance history older than a year, the gate
    uses recent HL data, so selection there does not bias this OOS; adding them would penalise twice."""
    import sqlite3

    p = db or PROJECT_ROOT / "state" / "hypotheses.sqlite"
    try:
        con = sqlite3.connect(f"file:{p}?mode=ro", uri=True)
        try:
            n = con.execute("select count(*) from screens where mode = 'explore' and family = ?", (family,)).fetchone()[0]
        finally:
            con.close()
    except Exception:
        return "explore screens in family n/a"
    return f"{int(n)} explore screens in family '{family}' (Binance history > 1 year old, disjoint from this OOS)"


def tier_frame_bps(md: MarketData, tiers: list[list[float]]) -> pd.DataFrame:
    """Point-in-time liquidity tier per bar and symbol: per-side bps from the trailing 7-day average daily
    notional volume as of that bar (NaN where the coin has no data yet)."""
    b = md.bars(md.venue)
    per_day = max(1, 86_400_000 // md.tf_ms)
    usd = b["volume"] * b["close"]
    avg_day = usd.rolling(7 * per_day, min_periods=per_day).mean() * per_day
    tiers = sorted(tiers, key=lambda t: -t[0])
    v = avg_day.to_numpy()
    out = np.select([v >= lo for lo, _ in tiers], [float(bps) for _, bps in tiers], default=float(tiers[-1][1]))
    return pd.DataFrame(np.where(np.isnan(v), np.nan, out), index=avg_day.index, columns=avg_day.columns)


def build_cost_model(md: MarketData, cfg: dict) -> CostModel:
    # measured L2 half-spread where we have enough samples (our orders are tiny, so top of book is the
    # relevant cost); otherwise a conservative liquidity tier from daily notional volume
    tiers = cfg.get("slippage_tiers_bps")
    slip = tiered_slippage_bps(md, tiers) if tiers else {}
    slip.update(estimate_slippage_bps(md, float(cfg["min_slippage_bps"])))
    # point in time (since 2026-12-09): today's estimate says nothing about the thin book of a coin's first weeks
    # after listing. When a coin's trailing-volume tier at a bar was worse than its tier at the end of the window,
    # its cost then is today's estimate x (tier then / tier now). Never below today's estimate; NaN = no data.
    frame = None
    if tiers and cfg.get("point_in_time_slippage", True):
        pit = tier_frame_bps(md, tiers)
        static = pd.Series({c: slip.get(c, float(cfg["default_slippage_bps"])) for c in pit.columns}, dtype=float)
        now = pit.ffill().iloc[-1] if len(pit) else pd.Series(dtype=float)
        ratio = pit.div(now, axis=1).clip(lower=1.0)
        frame = ratio.mul(static, axis=1)
    return CostModel(
        fee_bps=float(cfg["fee_bps"]), slippage_bps=float(cfg["default_slippage_bps"]),
        slippage_by_symbol=slip, slippage_frame=frame,
        delay_bars=int(cfg["delay_bars"]), include_funding=bool(cfg["include_funding"]),
        max_gross=load_max_gross(),
    )


def causality_cuts(full_w: pd.DataFrame, n: int, n_checks: int = 8) -> list[int]:
    """Cut points for the look-ahead check. A k-bar look-ahead only changes rows within k bars of a cut, so a
    strategy that decides on a fixed clock (rebalance every `hold` hours) is caught only if a cut lands ON a
    decision row. Use rows where the weights change (decisions), spread over the sample, plus fixed points."""
    fixed = [int(n * f) for f in (0.5, 0.7, 0.9)]
    w = full_w.reindex(columns=full_w.columns).fillna(0.0).to_numpy()
    if len(w) == n and n > 1:
        changed = np.flatnonzero(np.abs(np.diff(w, axis=0)).sum(axis=1) > 0) + 1
        changed = changed[(changed >= n * 0.3) & (changed <= n * 0.97)]
    else:
        changed = np.array([], dtype=int)
    if len(changed):
        pick = changed[np.unique(np.linspace(0, len(changed) - 1, min(n_checks, len(changed))).astype(int))]
    else:
        pick = np.array([], dtype=int)
    return sorted(set(int(c) for c in [*fixed, *pick] if 0 < c < n))


def check_causality(strategy: Strategy, md: MarketData, full_w: pd.DataFrame, n_checks: int = 8,
                    tail_rows: int = 3) -> tuple[bool, str]:
    """Recompute weights on truncated data; rows up to the cut must be identical.
    A mismatch means the strategy peeked at the future."""
    n = len(md.index)
    if n < 50:
        return True, "skipped (too little data)"
    full_w = full_w.reindex(index=md.index, columns=md.close.columns)
    cuts = causality_cuts(full_w, n, n_checks)
    for c in cuts:
        cut_ts = md.index[c]
        w_cut = strategy.weights(md.truncated(cut_ts))
        a = full_w.reindex(index=md.index[: c + 1], columns=md.close.columns).iloc[-tail_rows:].fillna(0.0)
        b = w_cut.reindex(index=md.index[: c + 1], columns=md.close.columns).iloc[-tail_rows:].fillna(0.0)
        if not np.allclose(a.to_numpy(), b.to_numpy(), atol=1e-9):
            diff = (a - b).abs().stack()
            worst = diff.idxmax()
            return False, f"look-ahead detected at {cut_ts} (e.g. {worst}: full={a.loc[worst]:.6g} vs truncated={b.loc[worst]:.6g})"
    return True, f"ok ({len(cuts)} cut points, incl. decision rows)"


def check_causality_all(strategy_cls: type[Strategy], md: MarketData,
                        runs: list[tuple[dict, pd.DataFrame]]) -> tuple[bool, str]:
    """check_causality for several parameter sets (every set the walk-forward may trade, not only the best)."""
    msgs = []
    for params, w in runs:
        ok, msg = check_causality(strategy_cls(**params), md, w)
        if not ok:
            return False, f"{params}: {msg}"
        msgs.append(msg)
    return True, f"ok for {len(runs)} param set(s); {msgs[0] if msgs else ''}"


@dataclass
class GateReport:
    strategy: str
    family: str
    timeframe: str
    period: tuple[str, str]
    n_symbols: int
    n_trials: int
    passed: bool
    checks: dict[str, tuple[bool, str]]
    oos: dict[str, Any]
    dsr: dict[str, float]
    folds: list[dict]
    best_full: dict[str, Any]
    best_full_params: dict
    final_params: dict
    cost: dict = field(default_factory=dict)
    robustness: dict = field(default_factory=dict)
    oos_pnl: pd.Series | None = None

    def failed_checks(self) -> list[str]:
        return [k for k, (ok, _) in self.checks.items() if not ok]


def scaled_costs(cost: CostModel, mult: float) -> CostModel:
    return dataclasses.replace(cost, fee_bps=cost.fee_bps * mult, slippage_bps=cost.slippage_bps * mult,
                               slippage_by_symbol={k: v * mult for k, v in cost.slippage_by_symbol.items()},
                               slippage_frame=None if cost.slippage_frame is None else cost.slippage_frame * mult)


def walk_forward(pnls: list[pd.Series], trades: list[pd.DataFrame], grid: list[dict], index: pd.DatetimeIndex,
                 k: int) -> tuple[pd.Series, list[dict], pd.DataFrame]:
    """Pick the params with the best Sharpe on everything before each test window, apply them to the window.
    Returns the stitched OOS pnl, per-window records and OOS trades."""
    bounds = np.linspace(0, len(index), k + 2).astype(int)
    parts, folds, oos_trades = [], [], []
    for i in range(1, k + 1):
        tr = slice(bounds[0], bounds[i])
        te = slice(bounds[i], bounds[i + 1])
        scores = [sharpe_per_bar(p.iloc[tr]) for p in pnls]
        best = int(np.argmax(scores))
        part = pnls[best].iloc[te]
        parts.append(part)
        t0, t1 = index[te.start], index[te.stop - 1]
        t = trades[best]
        tt = t[(t["entry"] >= t0) & (t["entry"] <= t1)] if len(t) else t
        oos_trades.append(tt)
        folds.append({"test_start": str(t0), "test_end": str(t1), "params": grid[best], "best": best,
                      "train_sharpe_bar": scores[best], "test_return": float((1 + part).prod() - 1),
                      "test_trades": int(len(tt))})
    oos_pnl = pd.concat(parts)
    trades_oos = pd.concat(oos_trades) if oos_trades else pd.DataFrame(columns=["ret", "bars"])
    return oos_pnl, folds, trades_oos


def positive_fold_frac(folds: list[dict]) -> float:
    return sum(f["test_return"] > 0 for f in folds) / len(folds) if folds else 0.0


def min_backtest_years(sharpe_ann: float, n_trials: int, min_t: float) -> float:
    """MinBTL (Bailey, Borwein, Lopez de Prado & Zhu 2014): years of data needed before the best of
    n_trials skill-less strategies is unlikely to show this annualised Sharpe by luck."""
    if sharpe_ann <= 0:
        return math.inf
    return (max(expected_max_t(n_trials), min_t) / sharpe_ann) ** 2


def long_history_check(strategy_cls: type[Strategy], grid: list[dict], md: MarketData, cost: CostModel,
                       cfg: dict) -> dict:
    """Re-run the walk-forward on years of reference-venue (Binance) history, charged HL costs.
    Not applicable when the strategy is inactive before HL history starts (it needs HL-only data such as
    HL funding, OI or trades). Delisted coins are missing (survivorship bias): treat as optimistic."""
    lc = cfg.get("long_history") or {}
    if not lc.get("enabled"):
        return {"status": "disabled"}
    trained = getattr(strategy_cls, "TRAINED_UNTIL_MS", None)
    if trained is not None:
        # a frozen model fitted on Binance history up to this time (discovery/ml.py): re-running the walk-forward
        # over those years would count the training data as out of sample
        return {"status": "n/a", "reason": "frozen model trained on Binance history until "
                f"{pd.Timestamp(int(trained), unit='ms', tz='UTC'):%Y-%m-%d} (long history would be in-sample)"}
    end = md.end_ms
    mdl = MarketData(md.timeframe, end - int(float(lc["days"]) * 86_400_000), end, md._symbols, md.con,
                     venue=str(lc["venue"]), min_day_usd=md.min_day_usd, respect_cutoff=md._respect_cutoff)
    if mdl.close.dropna(how="all").empty:
        return {"status": "n/a", "reason": f"no {lc['venue']} {md.timeframe} history"}
    pre = mdl.index < md.index[0]
    funding = mdl.funding_paid() if cost.include_funding else None
    pnls, trades, active, first_active = [], [], 0.0, None
    for params in grid:
        w = strategy_cls(**params).weights(mdl).reindex(index=mdl.index)
        nz = (w.abs().sum(axis=1) > 0).to_numpy()
        active = max(active, float(nz[pre].mean()) if pre.any() else 0.0)
        if nz.any():                                     # the first bar any parameter set holds a position
            t0 = mdl.index[int(np.argmax(nz))]
            first_active = t0 if first_active is None else min(first_active, t0)
        res = run_backtest(w, mdl.close, cost, funding)
        pnls.append(res.pnl)
        trades.append(res.trades)
        del w, res
    if active < float(lc.get("min_active_frac", 0.05)):
        return {"status": "n/a", "reason": f"strategy inactive before HL history ({active:.0%} of bars)"}
    first = mdl.close.notna().any(axis=1)
    start_i = int(np.argmax(first.to_numpy()))
    idx = mdl.index[start_i:]
    pnls = [p.iloc[start_i:] for p in pnls]
    oos_pnl, folds, tr = walk_forward(pnls, trades, grid, idx, int(lc["folds"]))
    bpy = mdl.bars_per_year()
    oos = summarize(oos_pnl, tr, bpy)
    frac = positive_fold_frac(folds)
    ok = oos["total_return"] > 0 and oos["sharpe"] > 0 and frac >= float(lc["min_positive_fold_frac"])
    # Evidence (data confidence, live size) counts only the out-of-sample bars from the strategy's first position
    # (2026-12-20, human decision after the design re-review): a strategy whose input starts late in the long history
    # (builder fills from 2025-12) passed the min_active_frac test yet was credited with every OOS year (2.5 instead
    # of ~1). Pass / fail of this reference check is unchanged.
    act = oos_pnl[oos_pnl.index >= first_active]
    act_tr = tr[tr["entry"] >= first_active] if len(tr) and "entry" in tr.columns else tr
    return {"status": "ok", "passed": bool(ok), "venue": lc["venue"], "start": str(idx[0]),
            "years": len(oos_pnl) / bpy, "oos": oos, "folds": folds,
            "positive_fold_frac": frac, "active_frac": active, "active_start": str(first_active),
            "evidence_years": len(act) / bpy,
            "evidence_sharpe": summarize(act, act_tr, bpy)["sharpe"] if len(act) > 1 else 0.0}


def stitch(series: list[pd.Series], folds: list[dict]) -> pd.Series:
    """Stitch per-param series (e.g. costs) along the walk-forward choices in `folds`."""
    return pd.concat([series[f["best"]].loc[pd.Timestamp(f["test_start"]):pd.Timestamp(f["test_end"])]
                      for f in folds])


def sign_flip_pvalue(pnl: pd.Series, costs: pd.Series, n: int = 1000, seed: int = 0) -> tuple[float, float]:
    """Random-direction test. The direction-dependent part of each day's PnL (price moves and funding) gets
    a random sign; costs are always paid. p = share of random-direction runs at least as good as the real
    one. Returns (p, observed mean daily PnL)."""
    direction = (pnl + costs).groupby(pnl.index.floor("1D")).sum().to_numpy()
    cost_d = costs.groupby(pnl.index.floor("1D")).sum().to_numpy()
    obs = float((direction - cost_d).mean()) if len(direction) else 0.0
    if len(direction) < 5:
        return 1.0, obs
    rng = np.random.default_rng(seed)
    signs = rng.choice([-1.0, 1.0], size=(n, len(direction)))
    perm = (signs * direction - cost_d).mean(axis=1)
    return float((1 + (perm >= obs).sum()) / (1 + n)), obs


def market_returns(md: MarketData, benchmark: str = "BTC") -> tuple[pd.Series, str]:
    """Per-bar benchmark return aligned with the engine's pnl (close[u] / close[u-1] - 1, 0 where unknown).
    The benchmark coin is loaded on its own when the strategy's universe leaves it out; without it (or with
    benchmark "market") the equal-weight mean of the universe's coins."""
    close = md.close
    col = None
    if benchmark != "market":
        if benchmark in close.columns and close[benchmark].notna().any():
            col = close[benchmark]
        elif md._con is not None:
            try:
                b = MarketData(md.timeframe, md.start_ms, md.end_ms, [benchmark], md._con, venue=md.venue,
                               min_day_usd=0, respect_cutoff=md._respect_cutoff).close
                if benchmark in b.columns and b[benchmark].notna().any():
                    col = b[benchmark].reindex(md.index)
            except Exception:  # noqa: BLE001 - fall back to the universe's own market
                col = None
    if col is not None:
        return col.pct_change(fill_method=None).fillna(0.0), benchmark
    return close.pct_change(fill_method=None).mean(axis=1).fillna(0.0), "equal-weight market"


def market_alpha(pnl: pd.Series, mret: pd.Series) -> tuple[pd.Series, float]:
    """alpha = pnl - beta x benchmark, beta fitted on these returns (as the equity gate's _alpha)."""
    m = mret.reindex(pnl.index).fillna(0.0)
    v = float(m.var(ddof=1)) if len(m) > 2 else 0.0
    beta = float(pnl.cov(m) / v) if v > 0 else 0.0
    return pnl - beta * m, beta


def strategy_code_hash(strategy_cls: type[Strategy]) -> str | None:
    """sha256 of the strategy's source file (None for classes not defined in a file, e.g. in tests)."""
    import hashlib
    import inspect

    try:
        src = strategy_cls.__dict__.get("SOURCE_FILE") or inspect.getfile(strategy_cls)
        return hashlib.sha256(Path(src).read_bytes()).hexdigest()[:16]
    except (TypeError, OSError):
        return None


def dev_check(strategy_cls: type[Strategy], md: MarketData, cfg: dict | None = None) -> dict:
    """What `backtest --dry-run` shows the agent: only the DEVELOPMENT window (the first walk-forward
    chunk, which is training data for every fold and never a test window), plus the causality check.
    No out-of-sample result is computed, so debugging cannot become fitting to the OOS."""
    cfg = cfg or load_gate_config()
    cost = build_cost_model(md, cfg)
    k = int(cfg["wfo_folds"])
    end = int(np.linspace(0, len(md.index), k + 2).astype(int)[1])
    dev = md.truncated(md.index[end - 1])
    funding = dev.funding_paid() if cost.include_funding else None
    out = {"window": (str(dev.index[0]), str(dev.index[-1])), "params": []}
    dev_runs = []
    for params in strategy_cls.grid():
        strat = strategy_cls(**params)
        w = strat.weights(dev)
        dev_runs.append((params, w))
        res = run_backtest(w, dev.close, cost, funding)
        s = summarize(res.pnl, res.trades, dev.bars_per_year())
        gross = w.abs().sum(axis=1)
        out["params"].append({"params": params, "trades": s.get("trades", 0), "total_return": s["total_return"],
                              "sharpe": s["sharpe"], "avg_trade_bps": s.get("avg_trade_bps"),
                              "avg_gross": float(gross.mean()), "active": float((gross > 0).mean())})
    out["causality"] = check_causality_all(strategy_cls, dev, dev_runs)
    return out

def evaluate(strategy_cls: type[Strategy], md: MarketData, cfg: dict | None = None,
             prior_trials: int = 0, mode: str = "direct", registry=None) -> GateReport:
    """prior_trials: parameter combinations already tried in the same family before this strategy
    (Registry.prior_family_trials). They raise the deflated-Sharpe bar, so testing many ideas does not
    turn luck into passes."""
    cfg = cfg or load_gate_config()
    if strategy_cls.FAMILY not in FAMILIES:
        # a free-text family would start its own trial count from zero and escape the deflated-Sharpe bar
        raise ValueError(f"{strategy_cls.NAME}: FAMILY must be one of {FAMILIES}, got {strategy_cls.FAMILY!r}")
    cost = build_cost_model(md, cfg)
    grid = strategy_cls.grid()
    funding = md.funding_paid() if cost.include_funding else None
    bpy = md.bars_per_year()
    k = int(cfg["wfo_folds"])

    # every full evaluation is logged; earlier versions of this strategy that saw OOS results are trials too
    code_hash = strategy_code_hash(strategy_cls)
    variants = 0
    if code_hash is not None:
        if registry is None:
            from ..pipeline.registry import Registry
            registry = Registry()
        variants = registry.variant_trials(strategy_cls.NAME, code_hash)
        registry.log_gate_call(strategy_cls.NAME, strategy_cls.FAMILY, code_hash, len(grid), mode)

    runs: list[tuple[dict, Strategy, pd.DataFrame, BacktestResult]] = []
    for params in grid:
        strat = strategy_cls(**params)
        w = strat.weights(md)
        runs.append((params, strat, w, run_backtest(w, md.close, cost, funding)))
        log.info("%r: full-period sharpe/bar=%.4f", strat, sharpe_per_bar(runs[-1][3].pnl))

    # --- walk-forward: pick params on the past, apply to the next chunk ---
    oos_pnl, folds, trades_oos = walk_forward([r[3].pnl for r in runs], [r[3].trades for r in runs], grid,
                                              md.index, k)
    oos = summarize(oos_pnl, trades_oos, bpy)

    # --- deflated Sharpe: benchmark = expected max SR of N noise trials ---
    is_srs = [sharpe_per_bar(r[3].pnl) for r in runs]
    # Variance of the trials' SR estimates. The spread across a small grid of near-identical variants is tiny
    # (and 0 for a 1-point grid, which would switch the deflation off however many earlier trials N counts).
    # Floor it at the sampling variance of an SR estimate under the null, 1/(T-1): what N independent
    # skill-less trials on this much data would show.
    grid_var = float(np.var(is_srs, ddof=1)) if len(is_srs) > 1 else 0.0
    null_var = 1.0 / max(len(oos_pnl) - 1, 1)
    sr_var = max(grid_var, null_var)
    n_eff = len(grid) + int(prior_trials) + variants
    dsr = deflated_sharpe(oos_pnl, n_eff, sr_var)
    p_flip, _ = sign_flip_pvalue(oos_pnl, stitch([r[3].costs for r in runs], folds),
                                 int(cfg.get("sign_flip_n", 1000)))
    max_p = float(cfg.get("sign_flip_max_p", 0.05))

    best_full_i = int(np.argmax(is_srs))
    bp, bstrat, bw, bres = runs[best_full_i]
    best_full = summarize(bres.pnl, bres.trades, bpy, bres.positions, bres.costs, bres.funding)
    traded = sorted({best_full_i, *(f["best"] for f in folds)})        # every param set that is ever traded
    causal_ok, causal_msg = check_causality_all(strategy_cls, md, [(runs[i][0], runs[i][2]) for i in traded])

    # --- holdout: the most recent days. The research agent works on data that ends before them
    # (BOTTERTER_RESEARCH_CUTOFF), so this is the one stretch nobody looked at while forming the idea ---
    hold_days = float(cfg.get("holdout_days", 0) or 0)
    if hold_days > 0:
        h_start = md.index[-1] - pd.Timedelta(days=hold_days)
        h_pnl = oos_pnl[oos_pnl.index > h_start]
        h_ret = float((1 + h_pnl).prod() - 1) if len(h_pnl) else 0.0
        holdout_check = (len(h_pnl) > 0 and h_ret > 0,
                         f"last {hold_days:g} days (not visible to the research agent): return {h_ret:+.4f} > 0")
    else:
        h_ret, holdout_check = None, (True, "disabled")

    # --- market alpha (since 2026-12-17, cross-domain adoption from the equity gate): a book that is net long in a
    # rising market earns the market's drift without any edge. alpha = OOS pnl - beta x benchmark (BTC), beta
    # fitted on the stitched OOS; it must be positive with a Sharpe above min_oos_sharpe. Market-neutral books
    # (beta ~ 0) are unaffected. Parameter selection in the walk-forward stays on the raw Sharpe. ---
    acfg = cfg.get("alpha_check") or {}
    alpha_info: dict[str, Any] = {}
    if acfg.get("enabled", True):
        mret, bench = market_returns(md, str(acfg.get("benchmark", "BTC")))
        alpha, beta = market_alpha(oos_pnl, mret)
        a_oos = summarize(alpha, None, bpy)
        h_alpha = float(alpha[alpha.index > h_start].sum()) if hold_days > 0 else None
        a_ok = bool(alpha.sum() > 0 and a_oos["sharpe"] > float(cfg.get("min_oos_sharpe", 0.0)))
        a_required = bool(acfg.get("required", True))
        alpha_check = (a_ok or not a_required,
                       ("" if a_required else f"reference only ({'pass' if a_ok else 'FAIL'}): ")
                       + f"alpha vs {bench} {alpha.sum():+.4f} (sum per bar) > 0, SR {a_oos['sharpe']:.2f} > "
                       f"{float(cfg.get('min_oos_sharpe', 0.0)):g}, beta {beta:+.2f}"
                       + (f"; holdout alpha {h_alpha:+.4f}" if h_alpha is not None else ""))
        alpha_info = {"alpha_benchmark": bench, "beta": beta, "alpha_total": float(alpha.sum()),
                      "alpha_sharpe": a_oos["sharpe"], "holdout_alpha": h_alpha}
    else:
        alpha_check = (True, "disabled")

    # --- robustness: stressed costs, consistency across windows, long history ---
    mult = float(cfg.get("cost_stress_mult", 2.0))
    stressed = scaled_costs(cost, mult)
    s_runs = [run_backtest(r[2], md.close, stressed, funding) for r in runs]
    # same per-window parameter choices as the real walk-forward, only the costs change. Re-selecting under
    # the stressed costs (before 2026-12-07) could pick luckier params and look BETTER than the base case.
    s_pnl = stitch([r.pnl for r in s_runs], folds)
    s_tr = pd.concat([s_runs[f["best"]].trades[(s_runs[f["best"]].trades["entry"] >= pd.Timestamp(f["test_start"]))
                                                & (s_runs[f["best"]].trades["entry"] <= pd.Timestamp(f["test_end"]))]
                      if len(s_runs[f["best"]].trades) else s_runs[f["best"]].trades for f in folds])
    s_folds = [{**f, "test_return": float((1 + s_pnl.loc[pd.Timestamp(f["test_start"]):pd.Timestamp(f["test_end"])]).prod() - 1)}
               for f in folds]
    s_oos = summarize(s_pnl, s_tr, bpy)
    del s_runs
    frac = positive_fold_frac(folds)
    min_frac = float(cfg.get("min_positive_fold_frac", 0.0))
    long = long_history_check(strategy_cls, grid, md, cost, cfg)

    # --- how much data backs this result (MinBTL) -> data confidence used for live sizing ---
    if long.get("status") == "ok":
        # only the OOS years since the strategy's first position count (long_history_check, 2026-12-20)
        ev_sharpe = long.get("evidence_sharpe", long["oos"]["sharpe"])
        ev_years = long.get("evidence_years", long["years"])
        ev_src = f"long ({long['venue']}, OOS since the first position {str(long.get('active_start', ''))[:10]})"
    else:
        ev_sharpe, ev_years, ev_src = oos["sharpe"], len(oos_pnl) / bpy, "main (HL)"
    need = min_backtest_years(ev_sharpe, n_eff, float(cfg.get("min_required_t", 1.645)))
    conf = 0.0 if math.isinf(need) else min(1.0, ev_years / need) if need > 0 else 1.0
    oos.update({"data_confidence": conf, "minbtl_years": None if math.isinf(need) else need,
                "evidence_years": ev_years, "evidence_source": ev_src})

    long_required = bool((cfg.get("long_history") or {}).get("required", True))
    if long.get("status") == "ok":
        lo = long["oos"]
        long_check = (long["passed"] or not long_required,
                      ("" if long_required else f"reference only ({'pass' if long['passed'] else 'FAIL'}): ")
                      + f"{long['venue']} {long['start'][:10]}~, {long['years']:.2f}y OOS: "
                                      f"return {lo['total_return']:+.2%}, SR {lo['sharpe']:.2f}, "
                                      f"{long['positive_fold_frac']:.0%} of {len(long['folds'])} windows positive "
                                      f"(need {cfg['long_history']['min_positive_fold_frac']:.0%})")
    else:
        long_check = (True, f"{long.get('status')}: {long.get('reason', '')}".strip(": "))

    checks = {
        "causality": (causal_ok, causal_msg),
        "min_trades_oos": (oos.get("trades", 0) >= cfg["min_trades_oos"],
                           f"{oos.get('trades', 0)} >= {cfg['min_trades_oos']}"),
        "oos_return": (oos["total_return"] > cfg["min_oos_total_return"],
                       f"{oos['total_return']:.4f} > {cfg['min_oos_total_return']}"),
        "oos_sharpe": (oos["sharpe"] > cfg["min_oos_sharpe"], f"{oos['sharpe']:.3f} > {cfg['min_oos_sharpe']}"),
        "deflated_sharpe": (dsr["dsr"] > cfg["min_dsr"], f"DSR {dsr['dsr']:.3f} > {cfg['min_dsr']} "
                            f"(SR/bar {dsr['sr_per_bar']:.4f} vs SR0 {dsr['sr0_per_bar']:.4f}, "
                            f"trial SR var max(grid {grid_var:.2e}, null {null_var:.2e}), "
                            f"N={n_eff} = grid {len(grid)} + earlier in family {int(prior_trials)} "
                            f"+ earlier versions of this file {variants}; not in N: "
                            f"{explore_screens_in_family(strategy_cls.FAMILY)})"),
        "oos_drawdown": (abs(oos["max_drawdown"]) <= cfg["max_oos_drawdown"],
                         f"|{oos['max_drawdown']:.4f}| <= {cfg['max_oos_drawdown']}"),
        "costs_stressed": (s_oos["total_return"] > 0,
                           f"OOS return with fees+slippage x{mult:g}: {s_oos['total_return']:+.4f} > 0 "
                           f"(SR {s_oos['sharpe']:.2f})"),
        "sign_flip": (p_flip < max_p, f"p={p_flip:.3f} < {max_p} (share of random-direction runs at least as good, "
                                      f"{int(cfg.get('sign_flip_n', 1000))} runs, daily blocks)"),
        "window_consistency": (frac >= min_frac, f"{frac:.0%} of {len(folds)} test windows positive >= {min_frac:.0%}"),
        "holdout": holdout_check,
        "market_alpha": alpha_check,
        "long_history": long_check,
    }
    oos["holdout_return"] = h_ret
    oos.update(alpha_info)
    oos["rules"] = rules_hash()
    oos["code_hash"] = code_hash
    # params for deployment = best on all available data (the OOS stats above estimate how well
    # this selection procedure generalises; they are not the stats of these exact params)
    final_params = bp
    return GateReport(
        strategy=strategy_cls.NAME, family=strategy_cls.FAMILY, timeframe=md.timeframe,
        period=(str(md.index[0]), str(md.index[-1])), n_symbols=len(md.symbols), n_trials=len(grid),
        passed=all(ok for ok, _ in checks.values()), checks=checks, oos=oos, dsr=dsr, folds=folds,
        best_full=best_full, best_full_params=bp, final_params=final_params,
        cost={"fee_bps": cost.fee_bps, "default_slippage_bps": cost.slippage_bps,
              "per_symbol_slippage": len(cost.slippage_by_symbol),
              "median_slippage_bps": float(np.median(list(cost.slippage_by_symbol.values()))) if cost.slippage_by_symbol else None,
              "point_in_time_p90_bps": (float(np.nanpercentile(cost.slippage_frame.to_numpy(), 90))
                                        if cost.slippage_frame is not None
                                        and np.isfinite(cost.slippage_frame.to_numpy()).any() else None),
              "delay_bars": cost.delay_bars,
              "funding": cost.include_funding, "max_gross": cost.max_gross},
        robustness={"stressed": {"mult": mult, "oos": s_oos, "folds": s_folds}, "long": long,
                    "data_confidence": conf, "minbtl_years": None if math.isinf(need) else need,
                    "evidence_years": ev_years, "evidence_source": ev_src, "n_trials": n_eff},
        oos_pnl=oos_pnl,
    )