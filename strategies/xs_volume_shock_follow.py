"""Cross-sectional volume-shock follow (post-attention decay), weekly hold, on Hyperliquid perps.

hypothesis: xs_volume_shock_follow gate-direct (unconfirmed)
(human decision 2026-12-12, external review round 3: explore e 6.3 < the pilot bar 10, so no confirmation; one
strategy, gated. Pre-registered (horizon, side) = 7 days, follow. Explore: t_day 3.15, Sharpe 2.24, 3/3 years,
both legs positive (long +19 / short +95 bps per 7 d gross), reports/factors.md and hypotheses/xs_volume_shock_follow.py.)

Signal (exactly the hypothesis file's score): volume shock = last 24 h Binance USD-M quote volume / its trailing
30-day mean daily quote volume. Universe: Binance 7-day mean daily quote volume >= $20M and at least ~20 days of
Binance history (see below), and the coin must have a live HL price. Long the top 20 % (fresh attention: new
participants still arriving), short the bottom 20 % (faded attention: the burst's late buyers exit while no new flow
arrives), equal weight, dollar neutral, 0.5 gross per leg.

Who is on the other side: late buyers of a past attention burst who hold after the flow dries up (short leg, ~80 %
of the explored edge), and sellers into fresh news flow that the market absorbs over days (long leg).

Construction choices (made before any run, none chosen from results):
- Holding period 7 days as pre-registered. Instead of one weekly rebalance (the screen's UTC-aligned clock) the
  book is 7 overlapping tranches, one formed at each 00:00 UTC and held 7 days, each 1/7 of the gross. Same
  expected return and turnover, less dependence on which weekday the single rebalance falls on.
- Volume from Binance (REF_EXCHANGES), as in the hypothesis; HL volume is a fraction of it and noisier.
- Age filter: the hypothesis requires >= 30 days since the Binance listing. The runtime gives strategies only 30 days
  of history, so here the 30-day mean needs >= 20 days of Binance bars (min_periods), which doubles as the age
  proxy. Coins 20-30 days old can enter; they are rare among $20M-volume coins.
- PARAM_GRID is a single point: the hypothesis fixed every parameter.

Known weaknesses: post hoc (the best of ~114 factor-sweep cells), unconfirmed on the newest year; the short leg can be
squeezed by a sudden new attention burst; turnover ~1.3 per week; wide basket (live size needs ~20 names x $8+).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from botterter.backtest.data import MarketData
from botterter.strategy import Strategy


class XsVolumeShockFollow(Strategy):
    NAME = "xs_volume_shock_follow"
    FAMILY = "other"
    TIMEFRAME = "1h"
    REF_EXCHANGES = ["binanceusdm"]
    PARAM_GRID = {"hold_days": [7]}
    LOOKBACK_BARS = 24 * 30
    Q = 0.2
    MIN_NAMES = 20          # MIN_COINS of the hypothesis file
    MIN_DAY_USD = 20e6
    D = 24

    def weights(self, md: MarketData) -> pd.DataFrame:
        D = self.D
        hold = int(self.params["hold_days"])
        bn = md.bars("binanceusdm")
        cols = md.close.columns
        qv = (bn["volume"] * bn["close"]).reindex(columns=cols)
        qv_day = qv.rolling(7 * D, min_periods=3 * D).mean() * D
        mean30 = qv.rolling(30 * D, min_periods=20 * D).mean() * D
        shock = qv.rolling(D, min_periods=D).sum() / mean30
        ok = (qv_day >= self.MIN_DAY_USD) & md.close.notna()
        score = shock.where(ok).replace([np.inf, -np.inf], np.nan).to_numpy()

        epoch = pd.Timestamp("1970-01-01", tz="UTC")
        hours = np.asarray((md.index - epoch) // pd.Timedelta(hours=1), dtype=np.int64)
        # row t's weights use data to the close of bar t; a tranche is formed on the bar that closes at 00:00 UTC
        form = (hours % 24) == 23
        days = (hours + 1) // 24
        slot = days % hold

        n, m = score.shape
        tranches = np.zeros((hold, m))
        valid_px = md.close.notna().to_numpy()
        out = np.zeros((n, m))
        for t in range(n):
            if form[t]:
                row = score[t]
                valid = ~np.isnan(row)
                new = np.zeros(m)
                nv = int(valid.sum())
                if nv >= self.MIN_NAMES:
                    k = max(1, int(np.floor(nv * self.Q)))
                    idx = np.flatnonzero(valid)
                    order = idx[np.argsort(row[idx], kind="stable")]
                    new[order[-k:]] = 0.5 / k     # fresh volume shock: long
                    new[order[:k]] = -0.5 / k     # faded attention: short
                tranches[slot[t]] = new
            w = tranches.sum(axis=0) / hold
            out[t] = np.where(valid_px[t], w, 0.0)
        return pd.DataFrame(out, index=md.index, columns=cols)
