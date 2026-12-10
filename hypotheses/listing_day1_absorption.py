r"""Listing day-1 absorption: 24 hours after a Binance USD-M perp launches, look at where its first-day candle closed
within the day's range. Close in the top third (the day-1 selling was absorbed) -> long; close in the bottom third (the
sellers won the day) -> short; middle third -> no event. Event file, UNIVERSE all, entry hourly, 7 days.

Mechanism (new; a conditional sort inside L2 instead of a blanket short). On a new perp's first day the size of the
zero-cost-basis supply (airdrop recipients, unlocked early investors, hedgers who can now short) meets the size of
first-day demand. The close location tells which side was larger: a close near the low says the supply was bigger
than the bids and much of it is still to come (recipients sell over days, hedgers keep adding shorts); a close near
the high says the bids absorbed the day-1 dump and the remaining overhang is smaller. Day-1 range is huge, so the
signal is coarse but cheap and fixed in time.
Design: because every event is a young coin, the young-coin bleed vs BTC (base rate about -680 bps / 7 d) hits both
sides; with longs and shorts in one file the pooled FOLLOW mean is roughly the long-minus-short spread, so it largely
cancels the base rate (the 'self-controlled' idea from 2026-12-10). The screen's per-side split is not shown, so read
the pooled follow row as the test.

Who loses: day-1 buyers of coins whose supply overhang is still large (bottom third), and shorts piling into coins
whose overhang is already absorbed (top third).
Why it is not arbitraged: day-1 books are thin and wild; funds avoid sizing into newly launched perps; the payoff
is a spread across many small, noisy events.

Thresholds before looking: thirds of the day-1 range (no tuning), event 24 h after the first bar, 7-day hold (the
supply programme of airdrop recipients takes days), one event per coin. Coins listed before the data starts are
skipped (no first day).
"""
import numpy as np
import pandas as pd

NAME = "listing_day1_absorption"
FAMILY = "listing_event"
UNIVERSE = "all"
ENTRY = "hourly"
HORIZONS = [1440, 4320, 10080]
REFRACTORY_MINUTES = 365 * 1440
WARMUP_DAYS = 0
CONFIRM = {"horizon": 10080, "side": "follow"}   # follow = long top-third closes, short bottom-third closes
MECHANISM = {
    "counterparty": "day-1 buyers of new perps whose zero-cost-basis supply overhang is still large, and shorts who "
                    "pile into coins whose overhang was absorbed on day 1",
    "why_they_lose": "the day-1 close location reveals whether first-day demand absorbed the airdrop / unlock / "
                     "hedger supply; the rest of that supply arrives over the next days",
    "why_not_arbitraged": "thin, chaotic day-1 books; funds do not size into fresh listings; payoff is a noisy spread",
    "cost_budget_bps": "worst HL tier ~30-40 bps round trip + 7 d funding (young coins: +-50 bps); needs > 150 bps "
                       "gross spread",
    "kill_rule": "confirm-year pooled follow mean net <= 0 at 7 d, or forward mean net < 0 after 20 HL events",
}

DAY = 1440


def events(bars: pd.DataFrame) -> pd.DataFrame:
    empty = pd.DataFrame({"direction": pd.Series(dtype=int)})
    age = bars["listed_days"].dropna()
    if age.empty or age.iloc[0] > 0.1 or len(bars) < DAY + 1:
        return empty
    first = bars.iloc[:DAY]
    hi, lo, cl = first["high"].max(), first["low"].min(), first["close"].iloc[-1]
    if not (np.isfinite(hi) and np.isfinite(lo) and np.isfinite(cl)) or hi <= lo:
        return empty
    loc = (cl - lo) / (hi - lo)
    if loc >= 2 / 3:
        d = 1
    elif loc <= 1 / 3:
        d = -1
    else:
        return empty
    return pd.DataFrame({"direction": [d]}, index=[bars.index[DAY - 1]])
