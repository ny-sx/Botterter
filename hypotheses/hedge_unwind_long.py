r"""Unlock-hedge unwind (new mechanism C14): holders of locked or vesting tokens (funds, early backers, airdrop
farmers) hedge them by shorting the perp, which pushes funding negative (they pay to stay short). When the lock ends
they sell the spot (often OTC / over time) and buy back the perp short. A large one-day drop of open interest in
coins (>= 25 %) while the price barely moves (|24 h move vs BTC| <= 3 %) after a week of negative funding marks
such a hedge being closed in size: the short side that was waiting for the supply is gone and the remaining
supply has been delivered off-book. Expected move: the coin drifts up vs BTC over 1-3 d as the hedge-related
selling (spot sales into the book) stops and funding normalises. Who loses: late shorts who read the negative
funding as bearish information and keep shorting a coin whose overhang has just been absorbed.

Thresholds before looking (round numbers from the mechanism): OI (coins) -25 % in 24 h, |24 h excess| <= 3 %,
7 d mean funding < 0, perp >= 30 d old; long, refractory 7 d, hourly entry. OI exists only from 2024-12 (one
explore year), so the event count will be small; this is a first look.
"""
import numpy as np
import pandas as pd

NAME = "hedge_unwind_long"
FAMILY = "funding_oi"
UNIVERSE = "hl"
ENTRY = "hourly"
HORIZONS = [240, 1440, 4320, 10080]
REFRACTORY_MINUTES = 7 * 1440
WARMUP_DAYS = 8
CONFIRM = {"horizon": 4320, "side": "follow"}   # follow = trade `direction` = long
MECHANISM = {
    "counterparty": "shorts who keep pressing a coin with negative funding after the locked-token hedgers have "
                    "closed their hedge (and the spot behind it was sold off-book)",
    "why_they_lose": "they read negative funding as bearish flow, but it was hedging demand that has just left; "
                     "the supply overhang it represented is gone",
    "why_not_arbitraged": "the hedge closure is only visible as an OI drop without a price move; few traders "
                          "separate it from an ordinary long liquidation, and unlock calendars are noisy",
    "cost_budget_bps": "HL taker ~10-25 bps round trip, funding received while it stays negative; needs > 40 bps "
                       "gross at 3 d",
    "kill_rule": "confirm-year mean net <= 0 at 3 d, or forward mean net < 0 after 20 HL events",
}

DAY = 1440


def events(bars: pd.DataFrame) -> pd.DataFrame:
    empty = pd.DataFrame({"direction": pd.Series(dtype=int)})
    oi = bars["oi"]
    if oi.notna().sum() < 8 * DAY:
        return empty
    d_oi = oi / oi.shift(DAY) - 1
    rel = np.log(bars["close"] / bars["btc_close"])
    ex24 = np.exp(rel - rel.shift(DAY)) - 1
    f7 = bars["funding_rate_h"].rolling(7 * DAY, min_periods=6 * DAY).mean()
    hit = (d_oi <= -0.25) & (ex24.abs() <= 0.03) & (f7 < 0) & (bars["listed_days"] >= 30)
    hit = hit.fillna(False)
    if not hit.any():
        return empty
    return pd.DataFrame({"direction": 1}, index=bars.index[hit.to_numpy()])
