"""Cross-sectional screen mode (added 2026-12-09): rank all coins at each rebalance, long the top, short the bottom.

A cross hypothesis is a file in hypotheses/ with KIND = "cross" and `scores(panel)` instead of `events(bars)`
(template: hypotheses/_template_cross.py). Explore / confirm windows, logging and e-LOND are the same as for event
hypotheses (discovery/screen.py); only the measurement differs:

- panel: wide frames (index = bar open time, UTC; columns = coins) at BAR_MINUTES resolution, built from Binance 1m
  bulk history: open high low close volume quote_volume trades taker_buy_quote_volume oi_usd ls_accounts
  top_ls_accounts premium. oi_usd / ls_accounts (all accounts' long/short account ratio, i.e. the retail crowd) /
  top_ls_accounts (top traders') are the last 5m metric stamped >= 5 minutes before the bar's close; premium is the bar's last premium close.
  kimchi / kimchi_mkt (since 2026-12-12, data/upbit.py): the coin's Korean premium relative to BTC's and the
  market-wide Korean premium, the last hourly value known by the bar's close; NaN for coins not on Upbit KRW.
  up_value_usd / korea_share / korea_share_24h (since 2026-12-17): the coin's Upbit KRW traded value per hour
  (USD-equivalent) and its share of Upbit + Binance USD-M traded value, hourly and over 24 h, same timing.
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

import numpy as np
import pandas as pd

from ..data.query import duck
from . import estats

MIN = 60_000
DAY = 86_400_000
BAR_CHOICES = (15, 60, 240, 1440)
PANEL_FIELDS = ("open", "high", "low", "close", "volume", "quote_volume", "trades", "taker_buy_quote_volume",
                "oi_usd", "ls_accounts", "top_ls_accounts", "premium", "funding_h", "kimchi", "kimchi_mkt",
                "up_value_usd", "korea_share", "korea_share_24h")
UPBIT_FIELDS = ("kimchi", "kimchi_mkt", "up_value_usd", "korea_share", "korea_share_24h")   # = data.upbit.UPBIT_COLS
# 5m Binance metrics in the panel (since 2026-12-11 also the retail and top-trader long/short ACCOUNT ratios; the
# metrics archive starts 2024-12, NaN before)
METRIC_FIELDS = ("oi_usd", "ls_accounts", "top_ls_accounts")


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
def _coin_bars(con, files_k: list[str], files_m: list[str], files_p: list[str], bar: int, lo: int, hi: int,
               files_f: list[str] | None = None):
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
        m = con.execute(f"select ((ts + 300000) // {B}) * {B} as t, "
                        + ", ".join(f"arg_max({c}, ts) {c}" for c in METRIC_FIELDS)
                        + f" from read_parquet([{fm}]) where ts between {lo - DAY} and {hi} group by 1").df().set_index("t")
        k = k.join(m, how="left")
        for c in METRIC_FIELDS:
            k[c] = k[c].ffill(limit=max(1, 120 // bar))
    else:
        for c in METRIC_FIELDS:
            k[c] = np.nan
    if files_p:
        fp = ", ".join(f"'{f}'" for f in files_p)
        p = con.execute(f"select (ts // {B}) * {B} as t, arg_max(close, ts) premium from read_parquet([{fp}]) "
                        f"where ts between {lo} and {hi} group by 1").df().set_index("t")
        k = k.join(p, how="left")
    else:
        k["premium"] = np.nan
    if files_f:
        ff = ", ".join(f"'{f}'" for f in files_f)
        src = f"(select * from read_parquet([{ff}]) where ts between {lo - 2 * DAY} and {hi})"
        # funding_h (feature): a settlement at ts is known at the close of the bar containing it
        fh = con.execute(f"select (ts // {B}) * {B} as t, arg_max(rate / coalesce(nullif(interval_h, 0), 8), ts) "
                         f"funding_h from {src} group by 1").df().set_index("t")
        # funding_paid (engine): stamped one minute earlier, so a settlement exactly at a bar's open is paid by the
        # book held during the previous bar (positions change one minute after the open)
        fp = con.execute(f"select ((ts - 60000) // {B}) * {B} as t, sum(rate) funding_paid from {src} "
                         f"group by 1").df().set_index("t")
        k = k.join(fh, how="left").join(fp, how="left")
        k["funding_h"] = k["funding_h"].ffill(limit=max(1, 24 * 60 // bar))
        k["funding_paid"] = k["funding_paid"].fillna(0.0)
    else:
        k["funding_h"], k["funding_paid"] = np.nan, 0.0
    return k


def _add_kimchi(k: pd.DataFrame, kf: pd.DataFrame, bar: int) -> pd.DataFrame:
    """kimchi / kimchi_mkt per bar: the last hourly value known by the bar's close (ts_avail <= close), forward-
    filled for up to 3 hours."""
    B = bar * MIN
    cols = [c for c in UPBIT_FIELDS if kf is not None and c in kf]
    if kf is None or kf.empty or not cols:
        return k.assign(**{c: np.nan for c in UPBIT_FIELDS})
    kf = kf.assign(t=((kf["ts_avail"].astype(np.int64) - 1) // B) * B).sort_values("ts_avail")
    g = kf.groupby("t")[cols].last()
    k = k.join(g, how="left")
    lim = max(1, 180 // bar)
    for c in UPBIT_FIELDS:
        if c not in k:
            k[c] = np.nan
        k[c] = k[c].ffill(limit=lim)
    return k


def build_panel(data_dir, coins: list[str], bar: int, lo: int, hi: int, progress=None):
    """(panel dict of wide frames, first-minute close frame, minute-count frame, funding settled per bar)."""
    from ..data.upbit import kimchi_frame
    from .screen import _files

    con = duck()
    cols: dict[str, dict[str, pd.Series]] = {f: {} for f in (*PANEL_FIELDS, "first_close", "n", "funding_paid")}
    try:
        for i, c in enumerate(coins):
            k = _coin_bars(con, _files(data_dir, "bn_klines", c, lo, hi), _files(data_dir, "bn_metrics", c, lo - DAY, hi),
                           _files(data_dir, "bn_premium", c, lo, hi), bar, lo, hi,
                           _files(data_dir, "bn_funding", c, lo - 2 * DAY, hi))
            if k is not None:
                try:
                    kf = kimchi_frame(data_dir, c, lo, hi, con)
                except Exception:       # optional data: never block a screen
                    kf = None
                k = _add_kimchi(k, kf, bar)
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
    funding_paid = out.pop("funding_paid").fillna(0.0)                 # settled rates per bar, for the engine
    from ..data.listings import onboard_ms

    ob = onboard_ms(data_dir)
    t_ms = idx.as_unit("ms").asi8.astype(float) + B                    # bar close
    out["age_days"] = pd.DataFrame({c: (t_ms - ob[c]) / DAY if c in ob else np.nan for c in coins}, index=idx)
    return out, first, n, funding_paid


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
            cost: dict[str, float], funding_paid: pd.DataFrame | None = None,
            maker_fee_bps: float = 1.5) -> pd.DataFrame:
    """One row per (horizon, rebalance): gross (price + funding) / taker cost / maker cost / se (bps of capital),
    funding, turnover, long / short leg gross. Funding: longs pay settled rates, shorts receive them (Binance rates
    as a proxy for HL)."""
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
    fp = (funding_paid.reindex(index=close.index, columns=close.columns).fillna(0.0).to_numpy()
          if funding_paid is not None else np.zeros(close.shape))
    cum_f = np.vstack([np.zeros((1, fp.shape[1])), np.cumsum(fp, axis=0)])   # cum_f[k] = settlements in bars < k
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
            fund = cum_f[i + step + 1] - cum_f[i + 1]                  # settlements in bars i+1 .. i+step
            f_bps = -float((w * fund).sum()) * 1e4                     # long pays a positive rate
            g = float((w * r).sum()) * 1e4 + f_bps
            v_fill = np.where(np.isfinite(v), v, np.nanmedian(v) if np.isfinite(v).any() else np.nan)
            se = float(math.sqrt(np.nansum((w * v_fill) ** 2) * step)) * 1e4 if np.isfinite(v_fill).any() else float("nan")
            rows.append({"horizon": h, "ts": int(ts_ms[i]) + bar * MIN, "active": bool((w != 0).any()),
                         "gross": g, "cost": c_bps, "cost_maker": float(turn.sum()) * maker_fee_bps, "funding": f_bps,
                         "se": se, "turnover": float(turn.sum()),
                         "long": float((np.clip(w, 0, None) * r).sum()) * 1e4,
                         "short": float((np.clip(w, None, 0) * r).sum()) * 1e4,
                         "names": int((w != 0).sum())})
            prev = w
    return pd.DataFrame(rows)


def summarize(p: pd.DataFrame, tau: float = 0.5) -> pd.DataFrame:
    """One row per (horizon, side). Columns shared with event screens (events, mean_net, t_day, e, ...) keep
    `screen --status` working; events = periods with a position or a trade. A period in which the book goes flat
    (too few ranked coins, a zero timing signal) still pays the cost of closing it: before 2026-12-17 those rows were
    dropped with the inactive ones, so every exit to flat was free."""
    if p.empty:
        return pd.DataFrame()
    rows = []
    for h, g in p.groupby("horizon"):
        g = g[g["active"] | (g["turnover"] > 0)].sort_values("ts")
        if g.empty:
            continue
        ev = estats.batch_evidence(g["gross"].to_numpy(), g["cost"].to_numpy(), g["se"].to_numpy(), tau=tau)
        per_year = 365 * 1440 / h
        years = pd.to_datetime(g["ts"], unit="ms", utc=True).dt.year
        for side, sgn in (("follow", 1.0), ("fade", -1.0)):
            net = sgn * g["gross"] - g["cost"]
            net_mk = sgn * g["gross"] - g["cost_maker"] if "cost_maker" in g else net * np.nan
            day_mk = net_mk.groupby(g["ts"] // DAY).sum()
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
                         "net_sd": sd,                 # per-period SD (scale of the HL factor watch, 2026-12-17)
                         "max_dd_pct": float((eq - eq.cummax()).min() / 100),
                         "t_day": estats.naive_t(daily.to_numpy()),
                         "e": ev.e_follow if side == "follow" else ev.e_fade,
                         "years_pos": f"{int((by_year > 0).sum())}/{len(by_year)}",
                         "by_year": {str(int(y)): float(v) for y, v in by_year.items()},
                         "coins_pos": float("nan"),
                         "funding_bps": float(sgn * g["funding"].mean()) if "funding" in g else float("nan"),
                         "mean_net_maker": float(net_mk.mean()),
                         "t_day_maker": estats.naive_t(day_mk.to_numpy())})
    return pd.DataFrame(rows)


def report_lines(table: pd.DataFrame) -> list[str]:
    lines = ["Cross-sectional: long top / short bottom QUANTILE, gross 1 (0.5 per leg). Per period (bps of capital): "
             "net mean / median after taker costs, taker cost, turnover (sum |dw|), long / short leg price gross, "
             "funding received (+) or paid (-) at Binance rates (included in net). maker net = the same with maker "
             "fees only (optimistic: assumes every order fills at its posted price). ann. net and max DD are simple "
             "sums of period returns (no compounding).", "",
             "| horizon | side | periods | names | net bps mean / median | hit | cost | turnover | long / short bps | "
             "funding | ann. net | Sharpe | max DD | t_day | e | years + | maker net (t) |",
             "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in table.itertuples():
        lines.append(f"| {r.horizon}m | {r.side} | {r.events} | {r.coins} | {r.mean_net:+.1f} / {r.median_net:+.1f} | "
                     f"{r.hit:.0%} | {r.mean_cost:.1f} | {r.turnover:.2f} | {r.long_bps:+.1f} / {r.short_bps:+.1f} | "
                     f"{r.funding_bps:+.1f} | {r.ann_net_pct:+.0f}% | {r.sharpe:+.2f} | {r.max_dd_pct:+.0f}% | "
                     f"{r.t_day:+.2f} | {r.e:.3g} | {r.years_pos} | {r.mean_net_maker:+.1f} ({r.t_day_maker:+.2f}) |")
    return lines
