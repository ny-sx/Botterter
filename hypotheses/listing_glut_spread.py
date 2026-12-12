"""Listing glut drains young coins (new L17; self-controlled spread, so the young-coin bleed cancels).

Event: every Monday 00:00 UTC, for each coin whose Binance perp is 30-180 days old, count the Binance USD-M perp
launches in the past 7 days (`data/listings.parquet`, `bn_onboard_ms`, only launches at or before the decision) and
compare with the trailing 91-day weekly rate. GLUT week (launches >= max(4, 2x the rate)): short the young coin 7 d.
DRY week (launches <= 0.5x the rate): long it 7 d. Normal weeks: no trade.

Mechanism: the speculative capital that trades young tickets is limited and always moves to the NEWEST listings
(airdrop farmers, listing-week momentum traders, market makers' inventory and attention). A burst of new perps pulls
that capital out of last month's listings, which then lose their marginal buyer; in dry weeks nothing new competes
and young coins keep their clientele. Who loses: holders of 1-6-month-old coins during a listing wave, who are left
with the supply (unlocks, airdrop sellers) and no new buyers.

Design: the signal is the same coin's exposure in glut vs dry weeks, so the average young-coin bleed vs BTC (the
confound that killed L2 / L8 / L10 / L13) enters both legs with opposite signs and cancels when the two kinds of
weeks are balanced; the ratio to the trailing rate detrends the rise from ~1.8 launches a week (2023) to ~4.9
(2025). Different from `xs_new_listing_beta` (B10, beta to the young basket: dead) and `xs_young_supply_overhang`
(L16, age rank): the trigger here is the dated supply of NEW tickets, not a coin attribute.
Thresholds fixed before exploring from the launch-count distribution only (weekly median 3, max 11).
Caveat: a listing wave is itself a symptom of a hot market; that biases AGAINST the short leg (young coins have
high beta). Listings of coins delisted before 2026 that are missing from listings.parquet undercount launches.
"""
from functools import lru_cache

import numpy as np
import pandas as pd

NAME = "listing_glut_spread"
FAMILY = "listing_event"
UNIVERSE = "all"
ENTRY = "hourly"
HORIZONS = [1440, 4320, 10080]
REFRACTORY_MINUTES = 6 * 1440
WARMUP_DAYS = 1
CONFIRM = {"horizon": 10080, "side": "follow"}   # follow = short in glut weeks, long in dry weeks
MECHANISM = {
    "counterparty": "holders of 1-6-month-old perps during a burst of new listings",
    "why_they_lose": "speculative capital (farmers, listing-week traders, maker inventory) rotates to the newest "
                     "tickets, so last month's listings lose their marginal buyer while supply keeps coming",
    "why_not_arbitraged": "young coins are thin and squeeze-prone; the signal is weekly and needs a wide young "
                          "basket, too small for large funds",
    "cost_budget_bps": "worst HL tier ~25 bps round trip + 7 d funding; needs > 100 bps gross at 7 d",
    "kill_rule": "confirm-year spread <= 0 at 7 d, or Binance changes its listing cadence to fixed batches",
}
DAY = 1440


@lru_cache(maxsize=1)
def _onboard_ms() -> np.ndarray:
    li = pd.read_parquet("data/listings.parquet", columns=["bn_onboard_ms"])
    return np.sort(li["bn_onboard_ms"].dropna().to_numpy(dtype="int64"))


def events(bars: pd.DataFrame) -> pd.DataFrame:
    empty = pd.DataFrame({"direction": pd.Series(dtype=int)})
    idx = bars.index
    monday = (idx.dayofweek == 0) & (idx.hour == 0) & (idx.minute == 0)
    age = bars["listed_days"].to_numpy()
    sel = monday & (age >= 30) & (age <= 180)
    if not sel.any():
        return empty
    t = idx[sel]
    t_ms = (t.tz_localize(None) if t.tz is not None else t).asi8 // 1_000_000
    on = _onboard_ms()
    now = np.searchsorted(on, t_ms, side="right")
    n7 = now - np.searchsorted(on, t_ms - 7 * 86_400_000, side="right")
    n91 = now - np.searchsorted(on, t_ms - 91 * 86_400_000, side="right")
    rate = n91 / 13.0
    d = np.where(n7 >= np.maximum(4, 2 * rate), -1, np.where(n7 <= 0.5 * rate, 1, 0))
    keep = d != 0
    if not keep.any():
        return empty
    return pd.DataFrame({"direction": d[keep].astype(int)}, index=t[keep])
