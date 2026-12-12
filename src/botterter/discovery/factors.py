"""Factor sweep (added 2026-12-09): the textbook cross-sectional crypto factors, screened mechanically without an LLM.

`botterter factors` builds one 1h panel of the explore window (Binance bulk, everything older than
bulk.confirm_days) and runs every factor below through the cross-sectional engine (discovery/cross.py): long the
top 20 %, short the bottom 20 % of liquid coins, taker costs on turnover, funding at Binance rates, horizons
1 / 3 / 7 days. Output: reports/factors.md (sorted by evidence) and state/discovery/factors.json.

This is exploration, not confirmation. ~20 factors x 3 horizons x 2 sides = ~120 cells: the best |t| among them
is ~3 under pure noise, so a factor is only a CANDIDATE when it clears the bar in the report (t_day >= 3.5, Sharpe
>= 1, positive in every year, both legs contributing). A candidate becomes evidence only through a hypothesis file
with a stated mechanism and its one-shot confirmation on the hidden newest year (e-LOND). Each run is logged in
state/hypotheses.sqlite as explorations named `factor:<name>`.
"""
from __future__ import annotations

import hashlib
import inspect
import json
import logging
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
    "taker_buy_share": ("other", "1-day taker-buy share of quote volume",
                        lambda p: p["taker_buy_quote_volume"].rolling(D).sum() / p["quote_volume"].rolling(D).sum()),
    "young_listing": ("listing_event", "minus days since the Binance listing", lambda p: -p["age_days"]),
    "near_30d_high": ("other", "close over its 30-day high", lambda p: p["close"] / p["high"].rolling(30 * D, min_periods=10 * D).max()),
}


def _version() -> str:
    return hashlib.sha256(inspect.getsource(inspect.getmodule(_version)).encode()).hexdigest()[:16]


def is_candidate(r: dict) -> bool:
    return bool(r["t_day"] >= 3.5 and r["sharpe"] >= 1.0 and r["years_pos"].split("/")[0] == r["years_pos"].split("/")[1]
                and r["long_bps"] > 0 and r["short_bps"] > 0 and r["mean_net"] > 0 and r["median_net"] > 0)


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
    rows = []
    for name, (family, desc, fn) in FACTORS.items():
        mod = SimpleNamespace(BAR_MINUTES=60, QUANTILE=0.2, MIN_COINS=MIN_COINS, WEIGHTING="equal",
                              scores=lambda p, fn=fn: fn(p).where(liquid))
        try:
            p = cross.periods(mod, panel, first, nmin, HORIZONS, lo, hi, cost, fpaid, maker_fee_bps(root))
            tab = cross.summarize(p)
        except Exception as e:      # one broken factor must not stop the sweep
            log.warning("factor %s failed: %s", name, e)
            continue
        for r in tab.to_dict("records"):
            r.update(factor=name, family=family, description=desc, candidate=is_candidate(r))
            rows.append(r)
        hyp = SimpleNamespace(name=f"factor:{name}", version=version, module=SimpleNamespace(FAMILY=family))
        led.log_screen(hyp, "explore", lo, hi, int(tab["events"].max()) if len(tab) else 0,
                       {"kind": "factor", "table": tab.to_dict("records")}, "reports/factors.md")
    out = {"updated": time.time(), "version": version, "window": [lo, hi], "coins": len(universe),
           "seconds": round(time.time() - t0, 1), "cells": len(rows), "rows": rows}
    write(out, root)
    return out


def write(out: dict, root: Path = PROJECT_ROOT) -> Path:
    from .screen import _day

    d = root / "state" / "discovery"
    d.mkdir(parents=True, exist_ok=True)
    (d / "factors.json").write_text(json.dumps(out, default=float, indent=1), encoding="utf-8")
    rows = sorted(out["rows"], key=lambda r: -(r["t_day"] if np.isfinite(r["t_day"]) else -99))
    cands = [r for r in rows if r["candidate"]]
    lines = ["# Factor sweep (cross-sectional, explore window)", "",
             f"- updated {time.strftime('%Y-%m-%d %H:%M', time.localtime(out['updated']))}, window "
             f"{_day(out['window'][0])} .. {_day(out['window'][1])}, {out['coins']} coins, {out['cells']} cells "
             f"(factor x horizon x side), {out['seconds']} s",
             f"- book: long top 20 % / short bottom 20 % of coins with >= ${MIN_DAY_QUOTE_USD / 1e6:.0f}M daily Binance "
             f"volume and >= {MIN_AGE_DAYS} days listed; gross 1; taker costs on turnover; funding at Binance rates",
             "- **multiple testing**: under pure noise the best |t| of this many cells is about 3. Candidate = t_day >= "
             "3.5, Sharpe >= 1, positive every year, both legs positive, mean and median net > 0. A candidate is "
             "evidence only after a hypothesis file with a mechanism passes its one-shot confirmation.", "",
             f"## Candidates: {len(cands)}", ""]
    lines += [f"- **{r['factor']}** {r['side']} @ {r['horizon'] // 1440}d: {r['description']}; net "
              f"{r['mean_net']:+.1f} bps/period, Sharpe {r['sharpe']:+.2f}, t {r['t_day']:+.2f}, years {r['years_pos']}"
              for r in cands] or ["(none)"]
    lines += ["", "## All cells (sorted by t_day)", "",
              "| factor | side | horizon | net bps mean / median | Sharpe | t_day | years + | long / short bps | funding | "
              "cost | turnover | maker net (t) | max DD |", "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        lines.append(f"| {r['factor']} | {r['side']} | {r['horizon'] // 1440}d | {r['mean_net']:+.1f} / "
                     f"{r['median_net']:+.1f} | {r['sharpe']:+.2f} | {r['t_day']:+.2f} | {r['years_pos']} | "
                     f"{r['long_bps']:+.1f} / {r['short_bps']:+.1f} | {r['funding_bps']:+.1f} | {r['mean_cost']:.1f} | "
                     f"{r['turnover']:.2f} | {r['mean_net_maker']:+.1f} ({r['t_day_maker']:+.2f}) | "
                     f"{r['max_dd_pct']:+.0f}% |")
    lines += ["", "Factor definitions: src/botterter/discovery/factors.py (FACTORS)."]
    p = root / "reports" / "factors.md"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return p
