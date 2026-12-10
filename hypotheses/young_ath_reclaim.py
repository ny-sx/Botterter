r"""Young-coin all-time-high reclaim: long a Binance perp aged 14-180 days the first time it closes a minute above its
highest price since listing AFTER having fallen at least 40 % below that high. Event file, UNIVERSE all, entry hourly,
long, 3 days.

Mechanism (new; the mirror image of L10 `listing_anchor_breakeven`, which shorted the cross back above the listing-day
VWAP). Young coins carry two well-known supply sources: holders anchored to a higher cost basis (who sell at
breakeven) and a systematic short crowd that bets on the young-coin bleed (airdrop recipients hedging, "new listings
always fall" shorts; base rate here: < 30-day coins lose ~680 bps per 7 d vs BTC). At a reclaimed all-time high the
first source is empty by construction: every holder since listing is in profit, so there is no breakeven supply
overhead. The second source is underwater: shorts opened anywhere during the >= 40 % drawdown are now losing on
the whole move and must cover into a market that has no natural sellers left above. Expected: continuation over days
(short covering + no overhead supply), i.e. FOLLOW (long), despite the young-coin base rate working against it.

Who loses: young-coin shorts who sized on the bleed base rate and cover late; holders who sold during the drawdown.
Why it is not arbitraged: the coins are small, young and thin; buying a coin that just ran +67 % (from -40 % back to
the high) looks like chasing, and capacity is small.

Control stated before exploring: the BTC hedge does not remove the young-coin bleed (strongly negative), so a positive
follow result here is conservative; a negative one may just be the base rate (then the same-age control decides).
Thresholds chosen from the mechanism before looking: age 14-180 days (after the listing-week chaos, while the young
coin short crowd is active), drawdown >= 40 % from the high (a real round trip, so the reclaim is not just a new leg of
the listing pump), one event per coin per 30 days.
"""
import numpy as np
import pandas as pd

NAME = "young_ath_reclaim"
FAMILY = "listing_event"
UNIVERSE = "all"
ENTRY = "hourly"
HORIZONS = [1440, 4320, 10080]
REFRACTORY_MINUTES = 30 * 1440
WARMUP_DAYS = 14
CONFIRM = {"horizon": 4320, "side": "follow"}   # follow = long
MECHANISM = {
    "counterparty": "young-coin shorts betting on the post-listing bleed (airdrop hedgers, systematic new-listing "
                    "shorts) and holders who sold during the >= 40 % drawdown",
    "why_they_lose": "at a reclaimed all-time high no holder has a breakeven to sell at, while every short opened "
                     "during the drawdown is underwater and must cover into thin books",
    "why_not_arbitraged": "small, young, thin coins; buying after a +67 % rebound looks like chasing; capacity tiny",
    "cost_budget_bps": "worst HL tier ~30-40 bps round trip + 3 d funding (longs pay in hot coins, maybe 30-60 bps); "
                       "needs > 100 bps gross",
    "kill_rule": "confirm-year mean net <= 0 at 3 d, or forward mean net < 0 after 20 HL events",
}

DAY = 1440


def events(bars: pd.DataFrame) -> pd.DataFrame:
    empty = pd.DataFrame({"direction": pd.Series(dtype=int)})
    high = bars["high"]
    low = bars["low"]
    close = bars["close"]
    age = bars["listed_days"]
    first_age = age.dropna()
    if first_age.empty or first_age.iloc[0] > 2:       # listed before the data starts: the listing high is unknown
        return empty
    ath = high.cummax().shift(1)                       # highest high before this minute
    seg = (ath != ath.shift(1)).cumsum()               # a new segment each time the high is raised
    min_since = low.groupby(seg).cummin()              # lowest low since the current high was set
    deep = min_since <= 0.6 * ath
    hit = deep & (close > ath) & (age >= 14) & (age <= 180)
    hit = hit.fillna(False)
    if not hit.any():
        return empty
    return pd.DataFrame({"direction": 1}, index=bars.index[hit.to_numpy()])
