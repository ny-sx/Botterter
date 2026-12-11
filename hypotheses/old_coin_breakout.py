r"""Old-coin half-year breakout: buy a coin listed >= 365 days the first time its close exceeds its highest close of
the previous 180 days, if it has not made such a high in the previous 60 days. Event file, UNIVERSE all (incl.
delisted coins, against survivorship), entry hourly, long, 7 days.

Mechanism (George & Hwang 2004 overhead supply, at the event level; A2 `xs_high_anchor` tested the continuous
cross-sectional ratio and found t 1.3, this tests the discrete moment of the break). Below a multi-month high, every
holder who bought higher is a breakeven seller (disposition effect): rallies stall as they get out. Once the price
clears the half-year high, there is no holder left at a loss above the market, while traders who anchor on the old
high as "resistance" (and short it) are wrong-footed. The price should drift up as the anchor is re-priced.

Who loses: anchored sellers and resistance shorts who sell or short at the old high.
Why it is not arbitraged: the information is "no supply above", which nobody can see in the book; breakouts also fail
often enough that systematic trend followers size them small in alts.
Survivorship: UNIVERSE all includes delisted coins; worst-tier HL costs are charged. A 2024 bull-market cluster is
likely; the day-clustered t is the evidence, not the event mean.

Thresholds before looking: age >= 365 d (has real holders), 180-day high (half-year anchor; the bulk data starts
2023-12 so a 365-day anchor would leave one year), no break in the previous 60 days (a fresh break), 7 d hold.
"""
import numpy as np
import pandas as pd

NAME = "old_coin_breakout"
FAMILY = "other"
UNIVERSE = "all"
ENTRY = "hourly"
HORIZONS = [1440, 4320, 10080]
REFRACTORY_MINUTES = 60 * 1440
WARMUP_DAYS = 181
CONFIRM = {"horizon": 10080, "side": "follow"}   # follow = trade `direction` = long
MECHANISM = {
    "counterparty": "breakeven sellers and resistance shorts who sell or short at an old multi-month high",
    "why_they_lose": "above the half-year high there is no trapped holder left to sell, so the anchor is re-priced "
                     "upwards after the break",
    "why_not_arbitraged": "overhead supply is invisible in the book; alt breakouts fail often, so trend followers "
                          "keep them small",
    "cost_budget_bps": "worst-tier HL round trip ~30-40 bps plus 7 d funding (longs usually pay after a breakout, "
                       "~20-50 bps); needs > 100 bps gross at 7 d",
    "kill_rule": "confirm-year mean net <= 0 at 7 d, or forward mean net < 0 after 30 HL events",
}

DAY = 1440


def events(bars: pd.DataFrame) -> pd.DataFrame:
    empty = pd.DataFrame({"direction": pd.Series(dtype=int)})
    c = bars["close"]
    hi = c.rolling(180 * DAY, min_periods=179 * DAY).max().shift(1)
    brk = (c > hi) & (bars["listed_days"] >= 365)
    brk = brk.fillna(False)
    prior = brk.astype(float).rolling(60 * DAY, min_periods=1).max().shift(1).fillna(1.0)
    hit = brk & (prior == 0)
    if not hit.any():
        return empty
    return pd.DataFrame({"direction": 1}, index=bars.index[hit.to_numpy()])
