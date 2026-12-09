"""Cross-sectional screen mode (added 2026-12-09): rank all coins at each rebalance, long the top, short the bottom.

A cross hypothesis is a file in hypotheses/ with KIND = "cross" and `scores(panel)` instead of `events(bars)`
(template: hypotheses/_template_cross.py). Explore / confirm windows, logging and e-LOND are the same as for event
hypotheses (discovery/screen.py); only the measurement differs:

- panel: wide frames (index = bar open time, UTC; columns = coins) at BAR_MINUTES resolution, built from Binance 1m
  bulk history: open high low close volume quote_volume trades taker_buy_quote_volume oi_usd premium.
  oi_usd is the last 5m metric stamped >= 5 minutes before the bar's close; premium is the bar's last premium close.
- decision at the close of bar t; entry = close of the FIRST MINUTE of bar t+1 (one-minute delay); positions held
  for h minutes, then rebalanced (non-overlapping periods, aligned to UTC multiples of h).
- weights: top QUANTILE of finite scores long, bottom QUANTILE short, 0.5 gross per leg (total gross 1, dollar
  neutral), equal weight or inverse volatility within each leg. No position when fewer than MIN_COINS have scores.
- cost: turnover x one-way Hyperliquid taker cost per coin (half the round trip of its liquidity tier).
  Funding is NOT included: multi-day books on crowded coins can pay or earn a lot of it.
- evidence: one batch per period (gross, cost, SE predicted from each coin's trailing volatility), same anytime-valid
  e-values as event screens; t_day = t of daily net sums (reading aid).
"""
from __future__ import annotations

import math

import duckdb
import numpy as np
import pandas as pd

from . import estats

MIN = 60_000
DAY = 86_400_000
BAR_CHOICES = (15, 60, 240, 1440)
PANEL_FIELDS = ("open", "high", "low", "close", "volume", "quote_volume", "trades", "taker_buy_quote_volume",
                "oi_usd", "premium")


def validate(mod) -> list[int]:
    """Check a cross hypothesis module's settings; returns its horizons (minutes)."""
    bar = int(getattr(mod, "BAR_MINUTES", 60))
    if bar not in BAR_CHOICES:
        raise ValueError(f"BAR_MINUTES must be one of {BAR_CHOICES}")
    hz = sorted({int(h) for h in mod.HORIZONS})
    if not hz or len(hz) > 6 or min(hz) < bar or max(hz) > 7 * 1440 or any(h % bar for h in hz):
        raise ValueError("HORIZONS: 1..6 multiples of BAR_MINUTES, at most 7 days (10080 minutes)")
    q = float(getattr(mod, "QUANTILE", 0.2))
    if not 0.05 <= q <= 0.5:
        raise ValueError("QUANTILE must be between 0.05 and 0.5")
    if getattr(mod, "WEIGHTING", "equal") not in ("equal", "inv_vol"):
        raise ValueError("WEIGHTING must be 'equal' or 'inv_vol'")
    if not callable(getattr(mod, "scores", None)):
        raise ValueError("cross hypotheses need scores(panel)")
    return hz


# ---------------------------------------------------------------------------------------------------- data
def _coin_bars(con, files_k: list[str], files_m: list[str], files_p: list[str], bar: int, lo: int, hi: int):
    B = bar * MIN
    if not files_k:
        return None
    fl = ", ".join(f"'{f}'" for f in files_k)
    k = con.execute(
        f"select (ts // {B}) * {B} as t, arg_min(open, ts) open, max(high) high, min(low) low, arg_max(close, ts) close, "
        f"sum(volume) volume, sum(quote_volume) quote_volume, sum(trades) trades, "
        f"sum(taker_buy_quote_volume) taker_buy_quote_volume, arg_min(close, ts) first_close, count(*) n "
        f"from read_parquet([{fl}]) where ts between {lo} and {hi} group by 1 order by 1").df()
    if k.empty:
        return None
    k = k.set_index("t")
    if files_m:
        fm = ", ".join(f"'{f}'" for f in files_m)
        m = con.execute(f"select ((ts + 300000) // {B}) * {B} as t, arg_max(oi_usd, ts) oi_usd from "
                        f"read_parquet([{fm}]) where ts between {lo - DAY} and {hi} group by 1").df().set_index("t")
        k = k.join(m, how="left")
        k["oi_usd"] = k["oi_usd"].ffill(limit=max(1, 120 // bar))
    else:
        k["oi_usd"] = np.nan
    if files_p:
        fp = ", ".join(f"'{f}'" for f in files_p)
        p = con.execute(f"select (ts // {B}) * {B} as t, arg_max(close, ts) premium from read_parquet([{fp}]) "
                        f"where ts between {lo} and {hi} group by 1").df().set_index("t")
        k = k.join(p, how="left")
    else:
        k["premium"] = np.nan
    return k


def build_panel(data_dir, coins: list[str], bar: int, lo: int, hi: int, progress=None):
    """(panel dict of wide frames, first-minute close frame, minute-count frame)."""
    from .screen import _files

    con = duckdb.connect()
    cols: dict[str, dict[str, pd.Series]] = {f: {} for f in (*PANEL_FIELDS, "first_close", "n")}
    try:
        for i, c in enumerate(coins):
            k = _coin_bars(con, _files(data_dir, "bn_klines", c, lo, hi), _files(data_dir, "bn_metrics", c, lo - DAY, hi),
                           _files(data_dir, "bn_premium", c, lo, hi), bar, lo, hi)
            if k is not None:
                for f in cols:
                    cols[f][c] = k[f]
            if progress:
                progress(i + 1, len(coins))
    finally:
        con.close()
    B = bar * MIN
    idx = pd.to_datetime(np.arange((lo // B) * B, hi + 1, B, dtype=np.int64), unit="ms", utc=True)
    out = {}
    for f, d in cols.items():
        df = pd.DataFrame(d)
        df.index = pd.to_datetime(df.index.astype(np.int64), unit="ms", utc=True)
        out[f] = df.reindex(idx).reindex(columns=coins)
    first, n = out.pop("first_close"), out.pop("n")
    return out, first, n


# ---------------------------------------------------------------------------------------------------- engine
def _scores(mod, panel: dict[str, pd.DataFrame]) -> pd.DataFrame:
    s = mod.scores({k: v.copy() for k, v in panel.items()})
    if not isinstance(s, pd.DataFrame):
        raise ValueError("scores() must return a DataFrame (bar open time x coin)")
    ref = panel["close"]
    return s.reindex(index=ref.index, columns=ref.columns).astype(float)


def causality_violations(mod, panel: dict[str, pd.DataFrame], n_cuts: int = 4, seed: int = 0) -> list[str]:
    """scores() on the panel truncated at a cut must equal the full scores up to the cut."""
    idx = panel["close"].index
    if len(idx) < 200:
        return []
    full = _scores(mod, panel)
    rng = np.random.default_rng(seed)
    cuts = sorted(set(rng.integers(len(idx) // 3, len(idx) - 1, n_cuts).tolist()))
    for k in cuts:
        part = _scores(mod, {f: v.iloc[: k + 1] for f, v in panel.items()})
        a, b = full.iloc[: k + 1].to_numpy(), part.to_numpy()
        same = (np.isclose(a, b, rtol=1e-9, atol=1e-12) | (np.isnan(a) & np.isnan(b))).all()
        if not same:
            return [f"scores up to {idx[k]} change when later data is removed (look-ahead)"]
    return []


def leg_weights(s: np.ndarray, vol: np.ndarray, q: float, min_coins: int, weighting: str) -> np.ndarray:
    """Long top q, short bottom q of finite scores; 0.5 gross per leg."""
    w = np.zeros(len(s))
    ok = np.isfinite(s)
    n = int(ok.sum())
    if n < min_coins:
        return w
    k = max(1, int(math.floor(q * n)))
    order = np.argsort(np.where(ok, s, np.nan))[:n]           # ascending, NaN last
    lo_i, hi_i = order[:k], order[n - k:]
    for ids, sign in ((hi_i, 1.0), (lo_i, -1.0)):
        if weighting == "inv_vol":
            iv = 1.0 / np.where(np.isfinite(vol[ids]) & (vol[ids] > 0), vol[ids], np.nan)
            iv = np.where(np.isfinite(iv), iv, np.nanmean(iv) if np.isfinite(iv).any() else 1.0)
            w[ids] = sign * 0.5 * iv / iv.sum()
        else:
            w[ids] = sign * 0.5 / k
    return w


def periods(mod, panel, first: pd.DataFrame, nmin: pd.DataFrame, horizons: list[int], lo: int, hi: int,
            cost: dict[str, float]) -> pd.DataFrame:
    """One row per (horizon, rebalance): gross / cost / se (bps of capital), turnover, long / short leg gross."""
    bar = int(getattr(mod, "BAR_MINUTES", 60))
    q = float(getattr(mod, "QUANTILE", 0.2))
    min_coins = int(getattr(mod, "MIN_COINS", 10))
    weighting = getattr(mod, "WEIGHTING", "equal")
    sc = _scores(mod, panel)
    close = panel["close"]
    have = nmin >= 0.5 * bar                                      # the bar really traded
    sc = sc.where(have)
    lr = np.log(close).diff()
    vol = lr.rolling(int(30 * 1440 / bar), min_periods=int(7 * 1440 / bar)).std()   # per-bar, known at t
    entry = first.shift(-1)                                       # first-minute close of bar t+1
    one_way = np.array([cost.get(c, np.nan) for c in close.columns]) / 2.0
    ts_ms = close.index.as_unit("ms").asi8.astype(np.int64)
    sc, entry, vol = sc.to_numpy(), entry.to_numpy(dtype=float), vol.to_numpy(dtype=float)
    rows = []
    for h in horizons:
        step = h // bar
        dec = np.where((((ts_ms + bar * MIN) % (h * MIN)) == 0) & (ts_ms >= lo))[0]   # bar closes on a multiple of h
        dec = dec[dec + step < len(ts_ms)]
        dec = dec[ts_ms[dec + step] + (bar + 1) * MIN <= hi + 1]                       # exit inside the window
        prev = np.zeros(close.shape[1])
        for i in dec:
            e0, e1 = entry[i], entry[i + step]
            s = np.where(np.isfinite(e0), sc[i], np.nan)
            v = vol[i]
            w = leg_weights(s, v, q, min_coins, weighting)
            r = np.where(np.isfinite(e0) & np.isfinite(e1) & (e0 > 0), np.log(e1 / e0), 0.0)
            turn = np.abs(w - prev)
            c_bps = float(np.nansum(turn * np.where(np.isfinite(one_way), one_way, np.nanmax(one_way))))
            g = float((w * r).sum()) * 1e4
            v_fill = np.where(np.isfinite(v), v, np.nanmedian(v) if np.isfinite(v).any() else np.nan)
            se = float(math.sqrt(np.nansum((w * v_fill) ** 2) * step)) * 1e4 if np.isfinite(v_fill).any() else float("nan")
            rows.append({"horizon": h, "ts": int(ts_ms[i]) + bar * MIN, "active": bool((w != 0).any()),
                         "gross": g, "cost": c_bps, "se": se, "turnover": float(turn.sum()),
                         "long": float((np.clip(w, 0, None) * r).sum()) * 1e4,
                         "short": float((np.clip(w, None, 0) * r).sum()) * 1e4,
                         "names": int((w != 0).sum())})
            prev = w
    return pd.DataFrame(rows)


def summarize(p: pd.DataFrame, tau: float = 0.5) -> pd.DataFrame:
    """One row per (horizon, side). Columns shared with event screens (events, mean_net, t_day, e, ...) keep
    `screen --status` working; events = active periods."""
    if p.empty:
        return pd.DataFrame()
    rows = []
    for h, g in p.groupby("horizon"):
        g = g[g["active"]].sort_values("ts")
        if g.empty:
            continue
        ev = estats.batch_evidence(g["gross"].to_numpy(), g["cost"].to_numpy(), g["se"].to_numpy(), tau=tau)
        per_year = 365 * 1440 / h
        years = pd.to_datetime(g["ts"], unit="ms", utc=True).dt.year
        for side, sgn in (("follow", 1.0), ("fade", -1.0)):
            net = sgn * g["gross"] - g["cost"]
            daily = net.groupby(g["ts"] // DAY).sum()
            eq = net.cumsum()
            by_year = net.groupby(years).sum()
            sd = float(net.std(ddof=1)) if len(net) > 1 else float("nan")
            rows.append({"horizon": h, "side": side, "events": len(g), "days": int(daily.size),
                         "coins": int(g["names"].mean()), "mean_net": float(net.mean()),
                         "median_net": float(net.median()), "hit": float((net > 0).mean()),
                         "mean_cost": float(g["cost"].mean()), "turnover": float(g["turnover"].mean()),
                         "long_bps": float(sgn * g["long"].mean()), "short_bps": float(sgn * g["short"].mean()),
                         "ann_net_pct": float(net.mean() * per_year / 100),
                         "sharpe": float(net.mean() / sd * math.sqrt(per_year)) if sd and sd > 0 else float("nan"),
                         "max_dd_pct": float((eq - eq.cummax()).min() / 100),
                         "t_day": estats.naive_t(daily.to_numpy()),
                         "e": ev.e_follow if side == "follow" else ev.e_fade,
                         "years_pos": f"{int((by_year > 0).sum())}/{len(by_year)}",
                         "coins_pos": float("nan")})
    return pd.DataFrame(rows)


def report_lines(table: pd.DataFrame) -> list[str]:
    lines = ["Cross-sectional: long top / short bottom QUANTILE, gross 1 (0.5 per leg). Per period (bps of capital): "
             "net mean / median, cost, turnover (sum |dw|), long / short leg gross. Funding not included. ann. net and max DD are simple sums of period returns "
             "(no compounding).", "",
             "| horizon | side | periods | names | net bps mean / median | hit | cost | turnover | long / short bps | "
             "ann. net | Sharpe | max DD | t_day | e | years + |",
             "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in table.itertuples():
        lines.append(f"| {r.horizon}m | {r.side} | {r.events} | {r.coins} | {r.mean_net:+.1f} / {r.median_net:+.1f} | "
                     f"{r.hit:.0%} | {r.mean_cost:.1f} | {r.turnover:.2f} | {r.long_bps:+.1f} / {r.short_bps:+.1f} | "
                     f"{r.ann_net_pct:+.0f}% | {r.sharpe:+.2f} | {r.max_dd_pct:+.0f}% | {r.t_day:+.2f} | {r.e:.3g} | "
                     f"{r.years_pos} |")
    return lines
