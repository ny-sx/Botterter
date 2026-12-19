"""App-user attention herding fade (HL builder-code fills), 5-day hold, market-neutral cross book.

hypothesis: bf_attention_herding_fade gate-direct (unconfirmed)
(human decision 2026-12-19, option (a) for builder-flow ideas: no exploration on the HL period; one strategy written
from the mechanism alone, every parameter fixed below before any run, gated once as the first test. Evidence = the
gate holdout, the independent review, paper. Nothing about this signal was computed on returns before this file.)

Mechanism (Barber, Huang, Odean & Schwarz 2022, "Attention-induced trading and returns: evidence from Robinhood
users"): app users of a retail front end trade what grabs their attention. When an unusually large share of the app's
users piles into one coin on one day ("herding episode"), the flow is attention-driven, uninformed and price
pressure: Robinhood herding stocks lost ~4.7 % over the next 20 days, most of it in the first days. HL builder-code
fills are exactly this population: 99.4 % of builder fills cross the spread, the users pay ~2x the base taker fee
to the app, and the files tag every fill with its user address (wiki/markets/hl_builder_fills.md).

Who is on the other side (who loses): app users who arrive in a coin because it is on everybody's screen that day;
they overpay and the price gives back as their flow stops. The long leg holds the coins whose app attention fell
most (no attention premium left in them); it hedges the market and the alt beta of the short leg.

Signal (fixed before any run):
- data: `builder_fills`, all configured builders pooled, perps only (no HIP-3 `dex:COIN`, no spot `@n`).
- users(d, c) = distinct app users with a fill in coin c on UTC day d; share(d, c) = users(d, c) / sum over coins.
  Shares, not counts: the number of app users grows and new builders start at different dates (b557 tiny before
  2026-04, b2a2b from 2026-06, b9598 from 2026-09), which moves all counts together; the share isolates which coins
  get the app population's attention.
- base(d, c) = mean share over days d-30 .. d-1 (>= 20 of those days with fills); herding score = mean of
  ln(share(d) / base) and ln(mean share over d-2..d / base) (a 1-day and a 3-day spike, averaged instead of picking
  one: wiki/methods/backtesting.md "Parameter ensembles").
- universe: coins with a live HL price and >= 20 distinct app users per day on average over the base window (a share
  measured on fewer users is noise); at least 20 such coins, else no new tranche.
- book: short the top 20 % by herding score, long the bottom 20 %, equal weight, 0.5 gross per leg.
- hold 5 days: 5 overlapping daily tranches, each 1/5 of the gross (between the 3-day test of the builder survey and
  Barber's 20 days; most of the Robinhood reversal came in the first week).
- **latency**: the files of day d are fetched by the daily bulk update (03:00 UTC on d+1 at the earliest, d+2 if HL
  publishes late), so the tranche built from days <= d is formed on the bar closing at 06:00 UTC on day d+2 (a 30 h
  lag after the day closes; the wiki requires >= 1 day). Live caveat: if the daily update fails, the signal keeps
  the last tranches and goes stale; the formation just skips the day (no new tranche when day d is missing).
- PARAM_GRID: one point (nothing to choose).

FAMILY = wallet: the signal is built from the fills of identified user addresses (app users tagged by builder code),
the same kind of input as wallet_follow; it is not price / volume / funding.

Known weaknesses: the gate window (~2026-05 .. now) is ~6 months; builder history is short; app retail is contrarian
at the day scale (it buys dips: corr -0.22 of its 3-day net imbalance with the prior 3-day return, a descriptive note
in the wiki), so some herding days are dip-buying days and a short there fades a reversal; wide basket (~12 names per
leg); the signal depends on the daily builder download reaching the signal worker.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from botterter.backtest.data import MarketData
from botterter.strategy import Strategy

DAY_MS = 86_400_000


class BfAttentionHerdingFade(Strategy):
    NAME = "bf_attention_herding_fade"
    FAMILY = "wallet"
    TIMEFRAME = "1h"
    PARAM_GRID = {"hold_days": [5]}
    LOOKBACK_BARS = 24 * 3
    Q = 0.2
    MIN_NAMES = 20
    MIN_USERS = 20.0
    BASE_DAYS = 30
    BASE_MIN_DAYS = 20
    LAG_DAYS = 2            # data of day d -> tranche formed on day d + 2 ...
    FORM_HOUR = 6           # ... on the bar closing at 06:00 UTC

    def _scores(self, md: MarketData) -> pd.DataFrame:
        """Herding score per UTC day d (index = day number) x coin, from builder fills of days <= d only."""
        end_ms = md.end_ms + md.tf_ms           # md.end_ms is the open of the last bar; fills before its close
        start_ms = md.start_ms - (self.BASE_DAYS + self.LAG_DAYS + 5) * DAY_MS
        df = md.con.execute(
            """select ts // 86400000 as d, coin, count(distinct "user") as users
               from builder_fills
               where ts >= ? and ts < ? and coin not like '%:%' and coin not like '@%'
               group by 1, 2""", [start_ms, end_ms]).df()
        if df.empty:
            return pd.DataFrame()
        last_full = end_ms // DAY_MS - 1        # days whose fills are complete before end_ms
        df = df[df["d"] <= last_full]
        u = df.pivot(index="d", columns="coin", values="users")
        days = np.arange(int(u.index.min()), int(last_full) + 1)
        u = u.reindex(days)
        has_day = u.notna().any(axis=1)         # a day with no file at all stays missing (no tranche)
        u = u.fillna(0.0)
        u.loc[~has_day.to_numpy()] = np.nan
        share = u.div(u.sum(axis=1), axis=0)
        prev = share.shift(1)
        base = prev.rolling(self.BASE_DAYS, min_periods=self.BASE_MIN_DAYS).mean()
        base_users = u.shift(1).rolling(self.BASE_DAYS, min_periods=self.BASE_MIN_DAYS).mean()
        s3 = share.rolling(3, min_periods=3).mean()
        with np.errstate(divide="ignore", invalid="ignore"):
            sc = 0.5 * (np.log(share / base) + np.log(s3 / base))
        sc = sc.where((base_users >= self.MIN_USERS) & (base > 0) & (share > 0) & (s3 > 0))
        sc = sc.where(has_day, np.nan)
        return sc.replace([np.inf, -np.inf], np.nan)

    def weights(self, md: MarketData) -> pd.DataFrame:
        hold = int(self.params["hold_days"])
        cols = md.close.columns
        sc = self._scores(md)
        sc = sc.reindex(columns=cols) if not sc.empty else pd.DataFrame(columns=cols, dtype=float)

        epoch = pd.Timestamp("1970-01-01", tz="UTC")
        hours = np.asarray((md.index - epoch) // pd.Timedelta(hours=1), dtype=np.int64)
        close_h = hours + 1                      # row t uses data to the close of bar t
        form = (close_h % 24) == self.FORM_HOUR
        src_day = close_h // 24 - self.LAG_DAYS  # the UTC day whose fills this formation uses
        slot = (close_h // 24) % hold

        valid_px = md.close.notna().to_numpy()
        n, m = len(md.index), len(cols)
        tranches = np.zeros((hold, m))
        out = np.zeros((n, m))
        sc_idx = {int(d): i for i, d in enumerate(sc.index)}
        sc_arr = sc.to_numpy(dtype=float) if len(sc) else np.zeros((0, m))
        for t in range(n):
            if form[t]:
                new = np.zeros(m)
                i = sc_idx.get(int(src_day[t]))
                if i is not None:
                    row = np.where(valid_px[t], sc_arr[i], np.nan)
                    valid = ~np.isnan(row)
                    nv = int(valid.sum())
                    if nv >= self.MIN_NAMES:
                        k = max(1, int(np.floor(nv * self.Q)))
                        idx = np.flatnonzero(valid)
                        order = idx[np.argsort(row[idx], kind="stable")]
                        new[order[-k:]] = -0.5 / k     # herded coins: short
                        new[order[:k]] = 0.5 / k       # attention fading: long
                tranches[slot[t]] = new          # missing day or too few names: this slot holds nothing
            w = tranches.sum(axis=0) / hold
            out[t] = np.where(valid_px[t], w, 0.0)
        return pd.DataFrame(out, index=md.index, columns=cols)
