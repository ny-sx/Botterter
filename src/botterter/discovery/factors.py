"""Factor sweep (added 2026-12-09): the textbook cross-sectional crypto factors, screened mechanically without an LLM.

`botterter factors` builds one 1h panel of the explore window (Binance bulk, everything older than
bulk.confirm_days) and runs every factor below through the cross-sectional engine (discovery/cross.py): long the
top 20 %, short the bottom 20 % of liquid coins, taker costs on turnover, funding at Binance rates, horizons
1 / 3 / 7 days. Output: reports/factors.md (sorted by evidence) and state/discovery/factors.json.

This is exploration, not confirmation. A factor is only a CANDIDATE when it clears the bar in the report. A candidate
becomes evidence only through a hypothesis file with a stated mechanism and its one-shot confirmation on the hidden
newest year. Each run is logged in state/hypotheses.sqlite as explorations named `factor:<name>` (conditional and
timing cells: one entry per run, `factor:_conditional` / `factor:_timing`).

Since 2026-12-17 (cross-domain adoption #4, the equity sweep's style, equity/sweep.py):
- a broader library (~30 factors; RUNTIME_FACTORS are those the live runtime can compute, which the HL factor watch
  follows forward: discovery/factor_watch.py);
- conditional pairs: the TOP_K_CONDITIONAL strongest factors again inside the high / low half of size, calm,
  cheap funding and listing age (kind "conditional");
- market timing: BTC and ETH long / short by market-wide features (breadth, mean funding and premium, OI change,
  dispersion, alts vs BTC, BTC volatility regime, weekend) against their trailing 30-day median (kind "timing");
- multiple testing: one-sided p from each cell's t_day, Benjamini-Hochberg over EVERY cell of the run -> q. The
  candidate bar is q <= Q_MAX (it replaces the fixed t_day >= 3.5, which was calibrated for ~120 cells) plus Sharpe
  >= 1, positive in every year, both legs positive (cross cells), mean and median net > 0.
"""
from __future__ import annotations

import hashlib
import inspect
import json
import logging
import math
import time
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd

from ..config import PROJECT_ROOT, load_settings
from . import cross

log = logging.getLogger(__name__)

H = 1                       # bars per hour (1h panel)
D = 24 * H
HORIZONS = [1440, 4320, 10080]
MIN_DAY_QUOTE_USD = 20e6    # Binance perp: trailing 7-day mean daily quote volume >= $20M to be ranked
MIN_AGE_DAYS = 30
MIN_COINS = 20              # no book at a rebalance with fewer ranked coins


def _liquid(p) -> pd.DataFrame:
    qv_day = p["quote_volume"].rolling(7 * D, min_periods=3 * D).mean() * D
    age = p["age_days"]
    old = (age >= MIN_AGE_DAYS) | age.isna() & p["close"].notna().rolling(MIN_AGE_DAYS * D).sum().ge(MIN_AGE_DAYS * D)
    return (qv_day >= MIN_DAY_QUOTE_USD) & old


def _ret(p, n):
    return p["close"] / p["close"].shift(n) - 1


def _lr(p):
    return np.log(p["close"]).diff()


def _btc_beta(p, n):
    r = _lr(p)
    b = r["BTC"] if "BTC" in r else r.mean(axis=1)
    cov = r.rolling(n, min_periods=n // 2).cov(b)
    return cov.div(b.rolling(n, min_periods=n // 2).var(), axis=0)


# name -> (family, description, scores(panel)); higher score = long under "follow"
FACTORS = {
    "mom_1d": ("other", "1-day return", lambda p: _ret(p, D)),
    "mom_3d": ("other", "3-day return", lambda p: _ret(p, 3 * D)),
    "mom_7d": ("other", "7-day return", lambda p: _ret(p, 7 * D)),
    "mom_28d": ("other", "28-day return", lambda p: _ret(p, 28 * D)),
    "mom_28d_skip7": ("other", "return from 28 to 7 days ago", lambda p: p["close"].shift(7 * D) / p["close"].shift(28 * D) - 1),
    "resid_mom_7d": ("other", "7-day return minus beta x BTC's",
                     lambda p: _ret(p, 7 * D).sub(_btc_beta(p, 30 * D).mul(_ret(p, 7 * D)["BTC"], axis=0))
                     if "BTC" in p["close"] else _ret(p, 7 * D)),
    "low_vol": ("other", "minus 7-day volatility of hourly returns", lambda p: -_lr(p).rolling(7 * D, min_periods=3 * D).std()),
    "low_max_ret": ("other", "minus the largest hourly return in 7 days (lottery demand)",
                    lambda p: -_lr(p).rolling(7 * D, min_periods=3 * D).max()),
    "low_beta": ("other", "minus 30-day beta to BTC (betting against beta)", lambda p: -_btc_beta(p, 30 * D)),
    "size_liquidity": ("other", "log 7-day mean quote volume", lambda p: np.log(p["quote_volume"].rolling(7 * D, min_periods=3 * D).mean())),
    "volume_shock": ("other", "1-day volume over its 30-day mean",
                     lambda p: p["quote_volume"].rolling(D).sum() / (p["quote_volume"].rolling(30 * D, min_periods=10 * D).mean() * D)),
    "oi_change_3d": ("funding_oi", "3-day change of open interest (USD)", lambda p: p["oi_usd"] / p["oi_usd"].shift(3 * D) - 1),
    "oi_to_volume": ("funding_oi", "open interest over 7-day mean daily volume (crowding)",
                     lambda p: p["oi_usd"] / (p["quote_volume"].rolling(7 * D, min_periods=3 * D).mean() * D)),
    "funding_carry": ("funding_oi", "minus 3-day mean funding (long the cheapest to hold)",
                      lambda p: -p["funding_h"].rolling(3 * D, min_periods=D).mean()),
    "funding_change": ("funding_oi", "minus (1-day minus 7-day mean funding)",
                       lambda p: -(p["funding_h"].rolling(D, min_periods=8).mean() - p["funding_h"].rolling(7 * D, min_periods=3 * D).mean())),
    "premium_level": ("funding_oi", "minus 1-day mean premium index", lambda p: -p["premium"].rolling(D, min_periods=8).mean()),
    # since 2026-12-11 (Binance 5m metrics start 2024-12, so these cover about one explore year)
    "retail_contrarian": ("funding_oi", "minus the all-accounts long/short account ratio (against the retail crowd)",
                          lambda p: -p["ls_accounts"]),
    "retail_ls_change_3d": ("funding_oi", "minus the 3-day change of the all-accounts long/short ratio",
                            lambda p: -(p["ls_accounts"] / p["ls_accounts"].shift(3 * D) - 1)),
    "top_vs_retail": ("funding_oi", "log(top traders' / all accounts' long/short account ratio): with the top traders",
                      lambda p: np.log((p["top_ls_accounts"] / p["ls_accounts"]).where(
                          (p["top_ls_accounts"] > 0) & (p["ls_accounts"] > 0)))),
    # since 2026-12-12 (Upbit KRW history from 2023-12; coins not on Upbit KRW have no score)
    "kimchi_contrarian": ("other", "minus the 1-day mean Korean premium relative to BTC (against Korean retail)",
                          lambda p: -p["kimchi"].rolling(D, min_periods=8).mean()),
    "kimchi_change_3d": ("other", "minus the 3-day change of the Korean premium relative to BTC",
                         lambda p: -(p["kimchi"].rolling(8, min_periods=3).mean()
                                     - p["kimchi"].shift(3 * D).rolling(8, min_periods=3).mean())),
    # since 2026-12-17 (human decision "a": Upbit KRW traded value; coins not on Upbit KRW have no score)
    "korea_share_1d": ("other", "Upbit KRW share of the coin's traded value over 24 h (Korean retail crowding)",
                       lambda p: p["korea_share_24h"]),
    "korea_share_change_3d": ("other", "change of the 24 h Upbit KRW traded-value share over 3 days",
                              lambda p: p["korea_share_24h"] - p["korea_share_24h"].shift(3 * D)),
    "taker_buy_share": ("other", "1-day taker-buy share of quote volume",
                        lambda p: p["taker_buy_quote_volume"].rolling(D).sum() / p["quote_volume"].rolling(D).sum()),
    "young_listing": ("listing_event", "minus days since the Binance listing", lambda p: -p["age_days"]),
    "near_30d_high": ("other", "close over its 30-day high", lambda p: p["close"] / p["high"].rolling(30 * D, min_periods=10 * D).max()),
    # since 2026-12-17 (cross-domain adoption #4: a broader library, all from fields the live runtime has)
    "rev_12h": ("other", "minus the 12-hour return (short-term reversal)", lambda p: -_ret(p, 12 * H)),
    "mom_vol_adj_7d": ("other", "7-day return over the 30-day volatility of hourly returns",
                       lambda p: _ret(p, 7 * D) / _lr(p).rolling(30 * D, min_periods=10 * D).std()),
    "low_skew_7d": ("other", "minus the 7-day skewness of hourly returns (lottery demand)",
                    lambda p: -_lr(p).rolling(7 * D, min_periods=3 * D).skew()),
    "illiquidity": ("other", "7-day mean |hourly return| per dollar of quote volume (Amihud)",
                    lambda p: (_lr(p).abs() / p["quote_volume"].where(p["quote_volume"] > 0)).rolling(
                        7 * D, min_periods=3 * D).mean()),
    "oi_change_1d": ("funding_oi", "1-day change of open interest (USD)", lambda p: p["oi_usd"] / p["oi_usd"].shift(D) - 1),
    "funding_level_1d": ("funding_oi", "minus the 1-day mean funding",
                         lambda p: -p["funding_h"].rolling(D, min_periods=8).mean()),
    "dist_ma_7d": ("other", "close over its 7-day mean",
                   lambda p: p["close"] / p["close"].rolling(7 * D, min_periods=3 * D).mean() - 1),
    "volume_trend_7d": ("other", "7-day over 30-day mean quote volume",
                        lambda p: p["quote_volume"].rolling(7 * D, min_periods=3 * D).mean()
                        / p["quote_volume"].rolling(30 * D, min_periods=10 * D).mean()),
    "low_btc_corr_30d": ("other", "minus the 30-day correlation of hourly returns with BTC's",
                         lambda p: -_lr(p).rolling(30 * D, min_periods=15 * D).corr(_lr(p)["BTC"])
                         if "BTC" in p["close"] else p["close"] * np.nan),
    "premium_change_1d": ("funding_oi", "minus the 1-day change of the premium index",
                          lambda p: -(p["premium"].rolling(8, min_periods=3).mean()
                                      - p["premium"].shift(D).rolling(8, min_periods=3).mean())),
    "low_range_7d": ("other", "minus the 7-day mean hourly high-low range",
                     lambda p: -((p["high"] - p["low"]) / p["close"]).rolling(7 * D, min_periods=3 * D).mean()),
}
# factors the live runtime can compute (only fields of ml.RUNTIME_FIELDS): the HL factor watch follows these.
# ml.DEFAULT_FEATURES is a separate, frozen list: ML hypothesis files depend on it.
RUNTIME_FACTORS = ("mom_1d", "mom_3d", "mom_7d", "mom_28d", "mom_28d_skip7", "resid_mom_7d", "low_vol", "low_max_ret",
                   "low_beta", "size_liquidity", "volume_shock", "oi_change_3d", "oi_to_volume", "funding_carry",
                   "funding_change", "premium_level", "young_listing", "near_30d_high", "rev_12h", "mom_vol_adj_7d",
                   "low_skew_7d", "illiquidity", "oi_change_1d", "funding_level_1d", "dist_ma_7d", "volume_trend_7d",
                   "low_btc_corr_30d", "premium_change_1d", "low_range_7d")
# conditional pairs: the strongest factors again inside the top / bottom half (cross-sectional median at each bar) of
# these conditioners; name -> factor whose score splits the coins (higher = "high half")
CONDITIONERS = {"size": "size_liquidity", "calm": "low_vol", "cheap_funding": "funding_carry", "young": "young_listing"}
TOP_K_CONDITIONAL = 8
TIMING_ASSETS = ("BTC", "ETH")
Q_MAX = 0.10                 # candidate: BH q at most this (with the stability rules)


def _version() -> str:
    return hashlib.sha256(inspect.getsource(inspect.getmodule(_version)).encode()).hexdigest()[:16]


def p_one_sided(t: float) -> float:
    """P(T >= t) under no edge (each row is one side, so its t is already signed)."""
    return 0.5 * math.erfc(t / math.sqrt(2)) if t is not None and np.isfinite(t) else 1.0


from .estats import bh  # noqa: E402,F401  (re-export: fx/sweep and older callers)


def is_candidate(r: dict) -> bool:
    """Since 2026-12-17 the multiple-testing bar is the BH q over every cell of the run (q <= Q_MAX) instead of a fixed
    t_day >= 3.5 (calibrated for ~120 cells); the stability rules stay. Timing rows have no legs."""
    yp = str(r.get("years_pos", "0/1")).split("/")
    bar = (r["q"] <= Q_MAX) if r.get("q") is not None and np.isfinite(r["q"]) else (r["t_day"] >= 3.5)
    legs = r.get("kind") == "timing" or (r["long_bps"] > 0 and r["short_bps"] > 0)
    return bool(bar and r["sharpe"] >= 1.0 and yp[0] == yp[1] and legs and r["mean_net"] > 0 and r["median_net"] > 0)


def market_features(p: dict, liquid: pd.DataFrame) -> dict[str, pd.Series]:
    """Market-wide features at each bar close (causal), from the liquid coins of the panel."""
    close = p["close"].where(liquid)
    r1 = _ret(p, D).where(liquid)
    ma = close.rolling(7 * D, min_periods=3 * D).mean()
    out = {"breadth_7d": (close > ma).astype(float).where(close.notna() & ma.notna()).mean(axis=1),
           "mean_funding_1d": p["funding_h"].where(liquid).rolling(D, min_periods=8).mean().mean(axis=1),
           "dispersion_1d": r1.std(axis=1),
           "mean_premium_1d": p["premium"].where(liquid).rolling(D, min_periods=8).mean().mean(axis=1)}
    oi = p["oi_usd"].where(liquid)
    both = oi.notna() & oi.shift(3 * D).notna()
    out["oi_change_3d_mkt"] = oi.where(both).sum(axis=1) / oi.shift(3 * D).where(both).sum(axis=1).replace(0, np.nan) - 1
    if "BTC" in p["close"]:
        btc = _lr(p)["BTC"]
        out["alt_vs_btc_7d"] = _ret(p, 7 * D).where(liquid).drop(columns=["BTC"]).mean(axis=1) - _ret(p, 7 * D)["BTC"]
        out["btc_vol_ratio"] = btc.rolling(D, min_periods=12).std() / btc.rolling(30 * D, min_periods=10 * D).std()
    close_dt = p["close"].index + pd.Timedelta(hours=1)
    out["weekend_hold"] = pd.Series((close_dt.day_of_week >= 4).astype(float), index=p["close"].index)  # Fri-Sun
    return out


def timing_periods(sig: pd.Series, asset: str, first: pd.DataFrame, close: pd.DataFrame, horizons: list[int],
                   lo: int, hi: int, cost: dict[str, float], funding_paid: pd.DataFrame,
                   maker_fee_bps: float = 1.5) -> pd.DataFrame:
    """Periods of a time-series book on one asset: position = sig at the decision close (+1 / -1 / 0), entered at
    the first minute of the next bar, held h minutes; taker cost on turnover, funding paid by the position. Same
    columns as cross.periods, so cross.summarize applies (follow = trade the signal, fade = the opposite)."""
    entry = first[asset].shift(-1).to_numpy(dtype=float)
    s_all = sig.reindex(close.index).to_numpy(dtype=float)
    lr = np.log(close[asset]).diff()
    vol = lr.rolling(30 * D, min_periods=7 * D).std().to_numpy(dtype=float)
    fp = funding_paid[asset].reindex(close.index).fillna(0.0).to_numpy(dtype=float) \
        if asset in funding_paid else np.zeros(len(close))
    cum_f = np.concatenate([[0.0], np.cumsum(fp)])
    one_way = float(cost.get(asset, np.nan)) / 2.0
    ts_ms = close.index.as_unit("ms").asi8.astype(np.int64)
    rows = []
    for h in horizons:
        step = h // 60
        dec = np.where((((ts_ms + 60 * 60_000) % (h * 60_000)) == 0) & (ts_ms >= lo))[0]
        dec = dec[dec + step < len(ts_ms)]
        dec = dec[ts_ms[dec + step] + 61 * 60_000 <= hi + 1]
        prev = 0.0
        for i in dec:
            s = s_all[i] if np.isfinite(s_all[i]) else 0.0
            e0, e1 = entry[i], entry[i + step]
            r = math.log(e1 / e0) if np.isfinite(e0) and np.isfinite(e1) and e0 > 0 else 0.0
            fund = cum_f[i + step + 1] - cum_f[i + 1]
            f_bps = -s * fund * 1e4
            turn = abs(s - prev)
            rows.append({"horizon": h, "ts": int(ts_ms[i]) + 60 * 60_000, "active": s != 0,
                         "gross": s * r * 1e4 + f_bps, "cost": turn * (one_way if np.isfinite(one_way) else 0.0),
                         "cost_maker": turn * maker_fee_bps, "funding": f_bps,
                         "se": abs(s) * (vol[i] if np.isfinite(vol[i]) else np.nan) * math.sqrt(step) * 1e4,
                         "turnover": turn, "long": max(s, 0.0) * r * 1e4, "short": min(s, 0.0) * r * 1e4,
                         "names": 1})
            prev = s
    return pd.DataFrame(rows)


BINARY_FEATURES = ("weekend_hold",)     # market features that are 0 / 1 by construction


def _signal(f: pd.Series, binary: bool = False) -> pd.Series:
    """+1 / -1: a binary feature as is (1 -> +1, 0 -> -1), else above / below its trailing 30-day median. Binary is
    declared (BINARY_FEATURES), not guessed from the number of distinct values, which a short or sparse sample of a
    continuous feature can also have."""
    if binary:
        return (2 * f - 1).where(f.notna())
    return np.sign(f - f.rolling(30 * D, min_periods=10 * D).median())


def run(data_dir: Path | None = None, root: Path = PROJECT_ROOT, now_ms: int | None = None, coins=None,
        ledger=None, progress=None) -> dict:
    from .screen import HypothesisLedger, bulk_coins, bulk_first_ms, hl_costs, maker_fee_bps, windows

    s = load_settings(root)
    data_dir = data_dir or s.data_dir
    (e0, e1), _ = windows(float(s.get("bulk.confirm_days", 365)), now_ms)
    lo, hi = max(e0, bulk_first_ms(data_dir)), e1
    universe = [c for c in (coins or bulk_coins(data_dir)) if c in bulk_coins(data_dir)]
    t0 = time.time()
    panel, first, nmin, fpaid = cross.build_panel(data_dir, universe, 60, max(0, lo - 35 * 86_400_000), hi, progress)
    cost = hl_costs(data_dir, universe, root)
    liquid = _liquid(panel)
    version = _version()
    led = ledger or HypothesisLedger()
    maker = maker_fee_bps(root)
    rows = []
    scores: dict[str, pd.DataFrame] = {}
    for name, (family, desc, fn) in FACTORS.items():
        try:
            scores[name] = fn(panel).where(liquid)
            mod = SimpleNamespace(BAR_MINUTES=60, QUANTILE=0.2, MIN_COINS=MIN_COINS, WEIGHTING="equal",
                                  scores=lambda p, s=scores[name]: s)
            p = cross.periods(mod, panel, first, nmin, HORIZONS, lo, hi, cost, fpaid, maker)
            tab = cross.summarize(p)
        except Exception as e:      # one broken factor must not stop the sweep
            log.warning("factor %s failed: %s", name, e)
            continue
        for r in tab.to_dict("records"):
            r.update(kind="single", factor=name, family=family, description=desc)
            rows.append(r)
        hyp = SimpleNamespace(name=f"factor:{name}", version=version, module=SimpleNamespace(FAMILY=family))
        led.log_screen(hyp, "explore", lo, hi, int(tab["events"].max()) if len(tab) else 0,
                       {"kind": "factor", "table": tab.to_dict("records")}, "reports/factors.md")
    extra = conditional_rows(rows, scores, panel, first, nmin, lo, hi, cost, fpaid, maker)
    extra += timing_rows(panel, liquid, first, lo, hi, cost, fpaid, maker)
    for kind in ("conditional", "timing"):          # one ledger entry per run and kind (not per cell)
        part = [r for r in extra if r["kind"] == kind]
        if part:
            hyp = SimpleNamespace(name=f"factor:_{kind}", version=version, module=SimpleNamespace(FAMILY="other"))
            led.log_screen(hyp, "explore", lo, hi, int(max(r["events"] for r in part)),
                           {"kind": f"factor_{kind}", "cells": len(part)}, "reports/factors.md")
    rows += extra
    for r, q in zip(rows, bh([p_one_sided(r.get("t_day")) for r in rows])):
        r["q"] = float(q)
        r["candidate"] = is_candidate(r)
    # auto-fix 2026-12-23: count only coins with a price inside the window. The coin list also holds coins whose bulk
    # history starts later (106 listed, 67 priced on 2026-12-22); the panel's 35-day lead-in does not count either.
    px = panel["close"]
    n_coins = int(px[px.index >= pd.Timestamp(lo, unit="ms", tz="UTC")].notna().any().sum())
    out = {"updated": time.time(), "version": version, "window": [lo, hi], "coins": n_coins,
           "seconds": round(time.time() - t0, 1), "cells": len(rows), "rows": rows}
    write(out, root)
    return out


def conditional_rows(rows: list[dict], scores: dict, panel, first, nmin, lo, hi, cost, fpaid, maker) -> list[dict]:
    """The TOP_K_CONDITIONAL strongest single factors (best |t_day| over their cells) inside the high / low half of
    each conditioner (cross-sectional median at each bar, liquid coins)."""
    best: dict[str, float] = {}
    for r in rows:
        if np.isfinite(r["t_day"]):
            best[r["factor"]] = max(best.get(r["factor"], 0.0), abs(r["t_day"]))
    top = sorted(best, key=lambda f: -best[f])[:TOP_K_CONDITIONAL]
    out = []
    for cname, cfac in CONDITIONERS.items():
        C = scores.get(cfac)
        if C is None:
            continue
        med = C.median(axis=1)
        halves = {"high": C.ge(med, axis=0), "low": C.lt(med, axis=0)}
        for f in top:
            if f == cfac:
                continue
            for half, sel in halves.items():
                mod = SimpleNamespace(BAR_MINUTES=60, QUANTILE=0.2, MIN_COINS=max(5, MIN_COINS // 2), WEIGHTING="equal",
                                      scores=lambda p, s=scores[f].where(sel): s)
                try:
                    tab = cross.summarize(cross.periods(mod, panel, first, nmin, HORIZONS, lo, hi, cost, fpaid, maker))
                except Exception as e:  # noqa: BLE001
                    log.warning("conditional %s | %s %s failed: %s", f, cname, half, e)
                    continue
                for r in tab.to_dict("records"):
                    r.update(kind="conditional", factor=f, family=FACTORS[f][0], condition=f"{cname} {half} half",
                             description=f"{FACTORS[f][1]}, among the {half} half by {cname}")
                    out.append(r)
    return out


def timing_rows(panel, liquid, first, lo, hi, cost, fpaid, maker) -> list[dict]:
    """BTC / ETH timed by market-wide features (above / below their trailing 30-day median)."""
    out = []
    close = panel["close"]
    feats = market_features(panel, liquid)
    for asset in TIMING_ASSETS:
        if asset not in close:
            continue
        for fname, f in feats.items():
            try:
                p = timing_periods(_signal(f, fname in BINARY_FEATURES), asset, first, close, HORIZONS, lo, hi, cost,
                                   fpaid, maker)
                tab = cross.summarize(p)
            except Exception as e:  # noqa: BLE001
                log.warning("timing %s %s failed: %s", asset, fname, e)
                continue
            for r in tab.to_dict("records"):
                r.update(kind="timing", factor=fname, family="other", asset=asset,
                         description=f"{asset} long when {fname} is above its 30-day median (binary: when 1)")
                out.append(r)
    return out


def write(out: dict, root: Path = PROJECT_ROOT) -> Path:
    from .screen import _day

    d = root / "state" / "discovery"
    d.mkdir(parents=True, exist_ok=True)
    (d / "factors.json").write_text(json.dumps(out, default=float, indent=1), encoding="utf-8")
    rows = sorted(out["rows"], key=lambda r: -(r["t_day"] if np.isfinite(r["t_day"]) else -99))
    cands = [r for r in rows if r["candidate"]]
    n_kind = {k: sum(r.get("kind", "single") == k for r in rows) for k in ("single", "conditional", "timing")}

    def where(r):
        return r.get("condition") or r.get("asset") or ""

    lines = ["# Factor sweep (explore window)", "",
             f"- updated {time.strftime('%Y-%m-%d %H:%M', time.localtime(out['updated']))}, window "
             f"{_day(out['window'][0])} .. {_day(out['window'][1])}, {out['coins']} coins, {out['cells']} cells "
             f"({n_kind['single']} single, {n_kind['conditional']} conditional, {n_kind['timing']} timing; "
             f"factor x horizon x side), {out['seconds']} s",
             f"- cross book: long top 20 % / short bottom 20 % of coins with >= ${MIN_DAY_QUOTE_USD / 1e6:.0f}M daily "
             f"Binance volume and >= {MIN_AGE_DAYS} days listed; gross 1; taker costs on turnover; funding at Binance "
             f"rates. Conditional: the same inside one half of a conditioner. Timing: BTC / ETH long or short by a "
             f"market-wide feature vs its 30-day median.",
             f"- **multiple testing**: q = Benjamini-Hochberg over all {out['cells']} cells (one-sided p of t_day). "
             f"Candidate = q <= {Q_MAX:g}, Sharpe >= 1, positive every year, both legs positive (cross), mean and "
             f"median net > 0. A candidate is evidence only after a hypothesis file with a mechanism passes its "
             f"one-shot confirmation. Single cells of runtime factors are also watched forward on HL data "
             f"(reports/factor_leads.md).", "",
             f"## Candidates: {len(cands)}", ""]
    lines += [f"- **{r['factor']}** {where(r)} {r['side']} @ {r['horizon'] // 1440}d ({r.get('kind', 'single')}): "
              f"{r['description']}; net {r['mean_net']:+.1f} bps/period, Sharpe {r['sharpe']:+.2f}, "
              f"t {r['t_day']:+.2f}, q {r.get('q', float('nan')):.3f}, years {r['years_pos']}"
              for r in cands] or ["(none)"]
    head = ["| factor | condition / asset | side | horizon | net bps mean / median | Sharpe | t_day | q | years + | "
            "long / short bps | funding | cost | turnover | maker net (t) | max DD |",
            "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for kind, title, limit in (("single", "Single factors (all cells, sorted by t_day)", None),
                               ("conditional", "Conditional pairs (top 40 by t_day)", 40),
                               ("timing", "BTC / ETH timing (top 40 by t_day)", 40)):
        part = [r for r in rows if r.get("kind", "single") == kind][:limit]
        if not part:
            continue
        lines += ["", f"## {title}", "", *head]
        for r in part:
            lines.append(f"| {r['factor']} | {where(r)} | {r['side']} | {r['horizon'] // 1440}d | {r['mean_net']:+.1f} / "
                         f"{r['median_net']:+.1f} | {r['sharpe']:+.2f} | {r['t_day']:+.2f} | {r.get('q', float('nan')):.3f} | "
                         f"{r['years_pos']} | {r['long_bps']:+.1f} / {r['short_bps']:+.1f} | {r['funding_bps']:+.1f} | "
                         f"{r['mean_cost']:.1f} | {r['turnover']:.2f} | {r['mean_net_maker']:+.1f} "
                         f"({r['t_day_maker']:+.2f}) | {r['max_dd_pct']:+.0f}% |")
    lines += ["", "Factor definitions: src/botterter/discovery/factors.py (FACTORS, CONDITIONERS, market_features)."]
    p = root / "reports" / "factors.md"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return p
