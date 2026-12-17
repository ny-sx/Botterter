"""Equity factor sweep: `botterter eq factors` (human request 2026-12-15: search every element and their combinations
at a scale a human cannot, then let the discipline sort luck from edge).

What it tests, on EXPLORE data only (older than research.confirm_days: the newest year stays hidden for
confirmations and the gate holdout):
1. single features (equity/features.py, ~75) x targets: forward returns at every execution point (close / open /
   pre / post) and horizon (1 / 5 / 21 days), plus next-day overnight (close -> open) and intraday (open -> close)
   returns. Stocks only (ETFs excluded), tradable names.
   Per test: daily cross-sectional rank IC (mean, t on non-overlapping dates, share of years with the same sign) and
   a top-minus-bottom quintile book (0.5 gross per leg) net of moomoo costs at that point (commission + spread tier x
   session multiplier, borrow on the short leg).
2. conditional pairs: the strongest single features again inside the top / bottom third of conditioning features
   (size, liquidity, volatility, earnings proximity, extended-session activity, market regime).
3. market timing: ETF returns (SPY, QQQ, IWM, TLT, GLD, SMH, sector ETFs) against market-wide features (breadth,
   dispersion, the stocks' mean pre-market / after-hours moves, volatility, credit, calendar).
Multiple testing: every p-value of the run goes through Benjamini-Hochberg; `q` is the false-discovery level at
which a row would still count. Thousands of tests WILL produce good-looking noise: only q-values, year stability
and a later confirmation on the hidden year count. A row here is a lead, not evidence.
Outputs: reports/eq_factors.md (ranked) and reports/eq_factors.json.
"""
from __future__ import annotations

import json
import logging
import math
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from ..config import PROJECT_ROOT
from . import features as FT
from . import sessions
from .costs import per_side_bps

log = logging.getLogger(__name__)
POINTS = ("close", "open", "pre", "post")
HORIZONS = (1, 5, 21)
MIN_NAMES = 30
CONDITIONERS = ("log_dv", "log_mcap", "vol_21", "beta_63", "days_since_earn", "dv_shock", "pre_vol_share",
                "ret_21", "dist_ma200")
TOP_K_CONDITIONAL = 25
TIMING_ETFS = ("US.SPY", "US.QQQ", "US.IWM", "US.TLT", "US.GLD", "US.SMH", "US.XLK", "US.XLF", "US.XLE", "US.XLV",
               "US.XLI", "US.XLP", "US.XLU", "US.XLY", "US.XBI", "US.KRE", "US.EEM", "US.HYG")


# ------------------------------------------------------------------------------------------------ statistics
def _row_rank(a: np.ndarray) -> np.ndarray:
    """Row-wise average ranks scaled to [-0.5, 0.5]; NaN kept."""
    return (pd.DataFrame(a).rank(axis=1, pct=True).to_numpy() - 0.5)


def rank_ic(x: np.ndarray, y: np.ndarray, min_names: int = MIN_NAMES) -> np.ndarray:
    """Per-row Spearman correlation of two T x N arrays over names present in both (NaN rows when too few)."""
    m = ~(np.isnan(x) | np.isnan(y))
    n = m.sum(axis=1)
    xr = _row_rank(np.where(m, x, np.nan))
    yr = _row_rank(np.where(m, y, np.nan))
    xr = np.where(m, xr, 0.0)
    yr = np.where(m, yr, 0.0)
    xm = xr.sum(axis=1) / np.maximum(n, 1)
    ym = yr.sum(axis=1) / np.maximum(n, 1)
    xc = np.where(m, xr - xm[:, None], 0.0)
    yc = np.where(m, yr - ym[:, None], 0.0)
    den = np.sqrt((xc ** 2).sum(axis=1) * (yc ** 2).sum(axis=1))
    with np.errstate(invalid="ignore", divide="ignore"):
        ic = (xc * yc).sum(axis=1) / den
    ic[(n < min_names) | ~np.isfinite(ic)] = np.nan
    return ic


def t_nonoverlap(s: pd.Series, h: int) -> tuple[float, float, int]:
    """(mean, t, n) of a series sampled every h rows (the offset with the most observations)."""
    best = None
    for off in range(h):
        x = s.iloc[off::h].dropna()
        if best is None or len(x) > len(best):
            best = x
    n = len(best)
    if n < 10:
        return float("nan"), float("nan"), n
    sd = float(best.std(ddof=1))
    mu = float(best.mean())
    return mu, (mu / (sd / math.sqrt(n)) if sd > 0 else float("nan")), n


def p_two_sided(t: float) -> float:
    return math.erfc(abs(t) / math.sqrt(2)) if np.isfinite(t) else 1.0


def bh(p: list[float]) -> np.ndarray:
    """Benjamini-Hochberg q-values."""
    p = np.asarray(p, dtype=float)
    n = len(p)
    if n == 0:
        return p
    order = np.argsort(p)
    q = p[order] * n / np.arange(1, n + 1)
    q = np.minimum.accumulate(q[::-1])[::-1]
    out = np.empty(n)
    out[order] = np.minimum(q, 1.0)
    return out


def year_share(s: pd.Series, sign: float) -> float:
    g = s.dropna().groupby(s.dropna().index.year).mean()
    return float((np.sign(g) == sign).mean()) if len(g) else float("nan")


def _row_quantile(C: np.ndarray, q: float) -> np.ndarray:
    """Per-row nan-quantile (column vector); NaN for rows without any value (no All-NaN warning)."""
    out = np.full((C.shape[0], 1), np.nan)
    ok = ~np.isnan(C).all(axis=1)
    if ok.any():
        out[ok] = np.nanquantile(C[ok], q, axis=1, keepdims=True)
    return out


def quintile_book(f: np.ndarray, y: np.ndarray, cost_bps: np.ndarray, h: int, sign: float, idx: pd.DatetimeIndex,
                  borrow: float, q: float = 0.2, round_trip: bool = False) -> dict:
    """Top-minus-bottom quintile of sign x feature, rebalanced every h rows, 0.5 gross per leg: mean gross / net bps
    per rebalance, t of net, rebalances. round_trip: every position is opened and closed within the period (session
    targets: overnight-only / intraday-only holding pays both sides every day)."""
    nets, gross = [], []
    prev = None
    for i in range(0, len(f), h):
        a, b, c = f[i] * sign, y[i], cost_bps[i]
        ok = ~(np.isnan(a) | np.isnan(b))
        if ok.sum() < MIN_NAMES:
            continue
        k = max(1, int(ok.sum() * q))
        order = np.argsort(np.where(ok, a, np.nan))
        valid = order[: ok.sum()]
        lo, hi = valid[:k], valid[-k:]
        w = np.zeros(len(a))
        w[hi] += 0.5 / k
        w[lo] -= 0.5 / k
        g = float(np.nansum(w * np.where(ok, b, 0.0))) * 1e4
        dw = 2 * np.abs(w) if round_trip else np.abs(w - (prev if prev is not None else 0.0))
        tc = float(np.nansum(dw * np.where(np.isnan(c), 25.0, c)))
        days = (idx[min(i + h, len(idx) - 1)] - idx[i]).days or h
        brw = 0.5 * borrow * days / 360.0 * 1e4
        gross.append(g)
        nets.append(g - tc - brw)
        prev = w
    if len(nets) < 10:
        return {"gross_bps": float("nan"), "net_bps": float("nan"), "net_t": float("nan"), "net_sd_bps": float("nan"),
                "rebalances": len(nets)}
    n = np.asarray(nets)
    sd = n.std(ddof=1)
    return {"gross_bps": float(np.mean(gross)), "net_bps": float(n.mean()), "net_sd_bps": float(sd),
            "net_t": float(n.mean() / (sd / math.sqrt(len(n)))) if sd > 0 else float("nan"), "rebalances": len(n)}


# ------------------------------------------------------------------------------------------------ targets
def targets(md, points=POINTS, horizons=HORIZONS, session_pairs: bool = True
            ) -> dict[str, tuple[pd.DataFrame, int, str, str | None]]:
    """name -> (forward return frame at row t, horizon rows, execution point, exit point or None).

    <point>_<h>d   enter at the point's fill after row t, hold h rows (to the same point)
    rt_<a>_<b>     session holding: enter at point a, close at the next point b (rt_close_open = overnight only,
                   rt_open_close = intraday only, rt_post_pre = the night without the after-hours session, ...);
                   every row pays both sides. All fills are reachable from the information of row t (sessions.py)."""
    out = {}
    for p in points:
        m = md.for_execution(p)
        try:
            fp = m.fill_prices()
        except ValueError:
            continue
        F = md.close.shift(-1) if fp is None else fp.ffill(limit=2).where(md.close.notna())
        for h in horizons:
            out[f"{p}_{h}d"] = (F.shift(-h) / F - 1, h, p, None)
    if session_pairs:
        for a in points:
            for b in points:
                if a == b:
                    continue
                try:
                    e, x = md.round_trip(a, b)
                except ValueError:
                    continue
                out[f"rt_{a}_{b}"] = (x / e - 1, 1, a, b)
    return out


def target_cost(costs: dict, point: str, exit: str | None) -> np.ndarray:
    """Per-side cost of a target: the entry point's, or the mean of entry and exit for session holding."""
    return costs[point] if exit is None else (costs[point] + costs[exit]) / 2


# ------------------------------------------------------------------------------------------------ the sweep
def explore_end(mcfg: dict, now_ms: int | None = None) -> int:
    days = int((mcfg.get("research") or {}).get("confirm_days", 365))
    now = datetime.fromtimestamp((now_ms or time.time() * 1000) / 1000, tz=timezone.utc)
    return int((now - timedelta(days=days)).timestamp() * 1000)


def run(mcfg: dict, md=None, now_ms: int | None = None, which: list[str] | None = None,
        conditional: bool = True, timing: bool = True) -> dict:
    from .data import EqMarketData

    t0 = time.time()
    end_ms = explore_end(mcfg, now_ms)
    if md is None:
        md = EqMarketData.load(end_ms=end_ms)
    ccfg, gcfg = mcfg.get("costs") or {}, mcfg.get("gate") or {}
    borrow = float(ccfg.get("borrow_annual", 0.015))
    trad = md.tradable(float(gcfg.get("min_day_dollar_volume", 2e7)))
    stocks = [s for s in md.symbols if s not in FT.ETFS]
    mask = trad[stocks].to_numpy()
    idx = md.index
    errors: dict = {}
    ctx = FT.Ctx(md)
    feats = FT.build(md, which, ctx, errors)
    mf = _market_features(md, ctx, feats) if timing else {}
    # memory (2026-12-15: the full sweep ran out of memory on a busy 16 GB machine): keep only float32 arrays of
    # the tradable stocks, free the frames and the feature cache
    nfeat = len(feats)
    Xs = {}
    for fname in list(feats):
        Xs[fname] = np.where(mask, feats.pop(fname)[stocks].to_numpy(dtype=np.float32), np.nan).astype(np.float32)
    del feats
    ctx._c.clear()
    costs = {p: per_side_bps(md.for_execution(p), ccfg)[stocks].to_numpy(dtype=np.float32) for p in POINTS}
    Y = {}
    for k, v in targets(md).items():
        Y[k] = (np.where(mask, v[0][stocks].to_numpy(dtype=np.float32), np.nan).astype(np.float32), v[1], v[2], v[3])
    rows = []
    for fname, X in Xs.items():
        if np.isnan(X).all():
            errors[fname] = "no values on tradable stocks"
            continue
        for tname, (y, h, point, rt) in Y.items():
            if not FT.valid_at(fname, point):
                continue
            ic = pd.Series(rank_ic(X, y), index=idx)
            mu, t, n = t_nonoverlap(ic, h)
            if not np.isfinite(t):
                continue
            sign = 1.0 if mu > 0 else -1.0
            book = quintile_book(X, y, target_cost(costs, point, rt), h, sign, idx, borrow, round_trip=rt is not None)
            rows.append({"kind": "single", "feature": fname, "category": FT.FEATURES[fname][0], "target": tname,
                         "point": point, "exit": rt, "h": h, "ic": mu, "t": t, "n": n, "p": p_two_sided(t),
                         "direction": "high" if sign > 0 else "low", "years_same_sign": year_share(ic, sign),
                         "first": str(ic.dropna().index[0].date()) if ic.notna().any() else None, **book})
    log.info("eq factors: %d single tests in %.0f s", len(rows), time.time() - t0)

    if conditional and rows:
        best = {}
        for r in rows:
            if r["feature"] not in best or abs(r["t"]) > abs(best[r["feature"]]["t"]):
                best[r["feature"]] = r
        top = sorted(best.values(), key=lambda r: -abs(r["t"]))[:TOP_K_CONDITIONAL]
        for c in CONDITIONERS:
            if c not in Xs:
                continue
            C = Xs[c]
            if np.isnan(C).all():
                continue
            lo_q, hi_q = _row_quantile(C, 1 / 3), _row_quantile(C, 2 / 3)
            for r in top:
                if r["feature"] == c:
                    continue
                X = Xs[r["feature"]]
                y, h, point, rt = Y[r["target"]]
                for side, sel in (("low", C <= lo_q), ("high", C >= hi_q)):
                    ic = pd.Series(rank_ic(np.where(sel, X, np.nan), y, MIN_NAMES // 3), index=idx)
                    mu, t, n = t_nonoverlap(ic, h)
                    if not np.isfinite(t):
                        continue
                    sign = 1.0 if mu > 0 else -1.0
                    book = quintile_book(np.where(sel, X, np.nan), y, target_cost(costs, point, rt), h, sign, idx,
                                         borrow, q=0.3, round_trip=rt is not None)
                    rows.append({"kind": "conditional", "feature": r["feature"], "category": r["category"],
                                 "target": r["target"], "point": point, "h": h, "condition": f"{c} {side} third",
                                 "ic": mu, "t": t, "n": n, "p": p_two_sided(t),
                                 "direction": "high" if sign > 0 else "low", "years_same_sign": year_share(ic, sign),
                                 "base_ic": r["ic"], **book})
        log.info("eq factors: + conditional, %d tests", len(rows))

    if timing:
        rows += timing_tests(md, mf, ccfg)
    q = bh([r["p"] for r in rows])
    for r, qq in zip(rows, q):
        r["q"] = float(qq)
    return {"explore_end": datetime.fromtimestamp(end_ms / 1000, tz=timezone.utc).date().isoformat(),
            "window": [str(idx[0].date()), str(idx[-1].date())], "tests": len(rows), "stocks": len(stocks),
            "features": nfeat, "errors": errors, "seconds": round(time.time() - t0, 1), "rows": rows,
            "version": version()}


def _market_features(md, ctx, feats) -> dict[str, pd.Series]:
    stocks = [s for s in md.symbols if s not in FT.ETFS]
    out = {}
    r1 = ctx.ret(1)[stocks]
    out["breadth_ma50"] = (feats["dist_ma50"][stocks] > 0).astype(float).where(feats["dist_ma50"][stocks].notna()).mean(axis=1) \
        if "dist_ma50" in feats else None
    out["dispersion_1d"] = r1.std(axis=1)
    out["mean_ret_1"] = r1.mean(axis=1)
    out["mean_ret_5"] = ctx.ret(5)[stocks].mean(axis=1)
    for k in ("pre_ret", "post_ret", "overnight_ret", "pre_vol_share"):
        if k in feats:
            out[f"mean_{k}"] = feats[k][stocks].mean(axis=1)
    if FT.BENCH in md.symbols:
        spy = ctx.lr()[FT.BENCH]
        out["spy_vol_21"] = spy.rolling(21, min_periods=15).std()
        out["spy_vol_change"] = spy.rolling(5).std() / spy.rolling(63, min_periods=40).std()
        out["spy_dist_ma200"] = md.close[FT.BENCH] / md.close[FT.BENCH].rolling(200, min_periods=150).mean() - 1
    if {"US.HYG", "US.LQD"} <= set(md.symbols):
        out["credit_5d"] = ctx.ret(5)["US.HYG"] - ctx.ret(5)["US.LQD"]
    if {"US.IWM", FT.BENCH} <= set(md.symbols):
        out["small_vs_large_5d"] = ctx.ret(5)["US.IWM"] - ctx.ret(5)[FT.BENCH]
    if {"US.TQQQ", "US.SQQQ"} <= set(md.symbols):
        lev = md.dollar_volume["US.TQQQ"] + md.dollar_volume["US.SQQQ"]
        out["levered_etf_flow"] = lev / lev.rolling(63, min_periods=40).median()
    fx = md.fx()
    if fx.notna().any():
        out["usdjpy_5d"] = fx / fx.shift(5) - 1
    idx = md.index
    month = pd.Series([d.year * 12 + d.month for d in idx], index=idx)
    k_from_start = month.groupby(month).cumcount()
    k_to_end = month.groupby(month).cumcount(ascending=False)      # the last trading day of a month is known ahead
    out["turn_of_month"] = ((k_to_end <= 0) | (k_from_start <= 2)).astype(float)
    out["month_end_last2"] = (k_to_end <= 1).astype(float)
    out["monday"] = pd.Series([float(d.day_of_week == 0) for d in idx], index=idx)
    out["friday"] = pd.Series([float(d.day_of_week == 4) for d in idx], index=idx)
    return {k: v for k, v in out.items() if v is not None}


def timing_tests(md, mf: dict, ccfg) -> list[dict]:
    """ETF next returns vs market-wide features (time series): correlation t on non-overlapping dates and a
    sign-of-feature timing book net of costs (feature above / below its trailing 252-day median)."""
    etfs = [e for e in TIMING_ETFS if e in md.symbols]
    tg = {k: (v[0][etfs], v[1], v[2], v[3]) for k, v in targets(md).items()}
    tcost = {k: per_side_bps(md.for_execution(v[2], v[3]), ccfg)[etfs] for k, v in tg.items()}
    rows = []
    for fname, f in mf.items():
        if f.notna().sum() < 250:
            continue
        own = f.nunique() <= 2
        sig = f if own else np.sign(f - f.rolling(252, min_periods=126).median())
        for tname, (Y, h, point, rt) in tg.items():
            cost = tcost[tname]
            for e in etfs:
                y = Y[e]
                d = pd.concat([f, y, sig, cost[e]], axis=1).dropna()
                if len(d) < 250:
                    continue
                x, yy = d.iloc[:, 0], d.iloc[:, 1]
                prod = ((x - x.mean()) / x.std()) * ((yy - yy.mean()) / yy.std())     # mean = the correlation
                mu, t, n = t_nonoverlap(prod, h)
                if not np.isfinite(t):
                    continue
                sign = 1.0 if mu > 0 else -1.0
                s = (d.iloc[:, 2] * sign).iloc[::h]
                r = d.iloc[:, 1].iloc[::h]
                turn = 2 * s.abs() if rt is not None else s.diff().abs().fillna(s.abs())
                tc = (turn * d.iloc[:, 3].iloc[::h]) / 1e4
                net = s * r - tc
                nmu = float(net.mean()) * 1e4
                nsd = float(net.std(ddof=1))
                rows.append({"kind": "timing", "feature": fname, "category": "market", "target": tname,
                             "point": point, "h": h, "etf": e, "ic": mu, "t": t, "n": n, "p": p_two_sided(t),
                             "direction": "high" if sign > 0 else "low",
                             "years_same_sign": year_share(prod, sign), "gross_bps": float((s * r).mean()) * 1e4,
                             "net_bps": nmu, "net_t": nmu / 1e4 / (nsd / math.sqrt(len(net))) if nsd > 0 else float("nan"),
                             "rebalances": len(net)})
    return rows


def version() -> str:
    import hashlib

    src = Path(__file__).read_bytes() + Path(FT.__file__).read_bytes() + Path(sessions.__file__).read_bytes()
    return hashlib.sha256(src).hexdigest()[:12]


# ------------------------------------------------------------------------------------------------ report
def is_candidate(r: dict, q_max: float = 0.05) -> bool:
    return (r["q"] <= q_max and np.isfinite(r.get("net_bps", float("nan"))) and r["net_bps"] > 0
            and (r.get("net_t") or 0) >= 2 and (r.get("years_same_sign") or 0) >= 0.7)


def _fmt(r: dict) -> str:
    cond = r.get("condition") or r.get("etf") or ""
    return (f"| {r['kind']} | {r['feature']} ({r['direction']}) | {cond} | {r['target']} | {r['ic']:+.3f} | "
            f"{r['t']:+.1f} | {r['q']:.3f} | {r['years_same_sign']:.0%} | {r['gross_bps']:+.1f} | "
            f"{r['net_bps']:+.1f} | {r.get('net_t', float('nan')):+.1f} | {r['n']} |")


def _key(r: dict) -> str:
    return "|".join(str(r.get(k) or "") for k in ("kind", "feature", "direction", "condition", "etf", "target"))


def previous_candidates(root: Path = PROJECT_ROOT) -> set[str]:
    try:
        d = json.loads((root / "reports" / "eq_factors.json").read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return set()
    return {_key(r) for r in d.get("rows", []) if is_candidate(r)}


def summary_text(res: dict, prev: set[str]) -> str:
    cands = sorted((r for r in res["rows"] if is_candidate(r)), key=lambda r: -r["net_t"])
    new = [r for r in cands if _key(r) not in prev]
    lines = [f"🔬 株の総当たり探索 {res['window'][1]} まで: {res['tests']:,} 件の検定、候補 {len(cands)} 件"
             f"（新規 {len(new)} 件）。詳細 reports/eq_factors.md"]
    for r in (new or cands)[:5]:
        cond = r.get("condition") or r.get("etf") or ""
        lines.append(f"・{r['feature']}（{'高' if r['direction'] == 'high' else '低'}）{cond} → {r['target']}: "
                     f"net {r['net_bps']:+.1f} bps（t {r['net_t']:.1f}、q {r['q']:.3f}）")
    return "\n".join(lines)


def write(res: dict, root: Path = PROJECT_ROOT) -> Path:
    out = root / "reports"
    out.mkdir(parents=True, exist_ok=True)
    rows = res["rows"]
    cands = sorted((r for r in rows if is_candidate(r)), key=lambda r: -r["net_t"])
    strong = sorted((r for r in rows if r["q"] <= 0.05), key=lambda r: r["q"])
    head = ["| kind | feature (better side) | condition / ETF | target | IC / corr | t | q | years | gross bps | "
            "net bps | net t | n |", "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    lines = [f"# Equity factor sweep ({datetime.now(timezone.utc).date()})", "",
             f"Explore window {res['window'][0]} .. {res['window'][1]} (newest {res['explore_end']} and later hidden). "
             f"{res['tests']} tests, {res['features']} features, {res['stocks']} stocks, {res['seconds']} s, "
             f"version {res['version']}.", "",
             "Read: `IC` = mean daily rank correlation of the feature with the target return (timing rows: the "
             "correlation with the ETF's return); `t` on non-overlapping dates; `q` = Benjamini-Hochberg over every "
             "test of this run; `years` = share of calendar years with the same sign; gross / net = a top-minus-"
             "bottom quintile book per rebalance (timing: in or out of the ETF by the feature's side of its "
             "1-year median), net of moomoo costs at the target's execution point. Targets `<point>_<h>d` trade "
             "at that point (equity/sessions.py); `rt_<a>_<b>` = session holding (enter at a, close at the next b: "
             "rt_close_open = overnight only, rt_open_close = intraday only), both sides charged every row; a "
             "strategy trades it with EXECUTION = a, EXIT = b.",
             "", "**This is a list of leads.** With this many tests some rows are noise even at small q. A lead "
             "becomes evidence only through a pre-registered hypothesis confirmed once on the hidden year, or an ML "
             "strategy judged once by the gate.", "",
             f"## Candidates (q <= 0.05, net > 0 with t >= 2, same sign in >= 70 % of years): {len(cands)}", ""]
    lines += head + [_fmt(r) for r in cands[:80]]
    lines += ["", f"## Strongest by q (any net): {len(strong)} with q <= 0.05, top 60", ""]
    lines += head + [_fmt(r) for r in strong[:60]]
    by_cat: dict = {}
    for r in rows:
        if r["kind"] == "single":
            k = r["category"]
            by_cat.setdefault(k, [0, 0])
            by_cat[k][0] += 1
            by_cat[k][1] += int(r["q"] <= 0.05)
    lines += ["", "## Tests by category (single)", "", "| category | tests | q <= 0.05 |", "|---|---|---|"]
    lines += [f"| {k} | {v[0]} | {v[1]} |" for k, v in sorted(by_cat.items())]
    if res["errors"]:
        lines += ["", "## Features not computed", ""] + [f"- {k}: {v}" for k, v in sorted(res["errors"].items())]
    p = out / "eq_factors.md"
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    slim = {**res, "rows": [r for r in rows if r["q"] <= 0.2]}
    (out / "eq_factors.json").write_text(json.dumps(slim, default=float, indent=0), encoding="utf-8")
    return p
