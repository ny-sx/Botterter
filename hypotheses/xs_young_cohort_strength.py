r"""Young-cohort relative strength: among coins whose Binance perp is 30-365 days old only, long the ones with the
best 14-day return and short the worst (cross book, inverse-vol legs), hold 7 days.

Mechanism (supply absorption within the unlock cohort; new). Young coins carry a steady, datable supply overhang:
airdrop recipients, unlocking investors and market-maker loans that are returned. Every young coin bleeds on average
(`new_perp_fade`, `unlock_cliff_fade`, `listing_anchor_breakeven` all died on that base rate), so event tests on
young coins keep measuring the bleed. Ranking young coins only against each other cancels the base rate. Within the
cohort, a coin whose price held up over two weeks has had its overhang absorbed by real buyers (or has a small one);
a coin that kept falling is still being sold by recipients and has more to come. The overhang is slow, so the
spread should persist for a week.

Who loses: buyers of the weak young coins who read the drop as cheapness while airdrop / unlock holders keep selling
into them, and sellers of the strong ones who expect them to bleed like the rest.
Why it is not arbitraged: young coins are thin and volatile, have short histories that quant books exclude, and the
supply schedule has to be read per coin.

Fixed before looking: cohort 30-365 days (after the listing chaos, inside the usual 12-month vesting window),
14-day return (two weeks of absorption), 7-day hold, top / bottom 30 % because the cohort is small (10-25 coins).
"""
import numpy as np
import pandas as pd

NAME = "xs_young_cohort_strength"
KIND = "cross"
FAMILY = "listing_event"
BAR_MINUTES = 60
HORIZONS = [1440, 4320, 10080]
QUANTILE = 0.3
WEIGHTING = "inv_vol"
MIN_COINS = 10
WARMUP_DAYS = 30
CONFIRM = {"horizon": 10080, "side": "follow"}   # follow = long the strongest young coins
MECHANISM = {
    "counterparty": "buyers of weak young coins who read the drop as cheapness while airdrop / unlock / MM-loan "
                    "holders keep selling into them",
    "why_they_lose": "the weak coins' supply overhang is not absorbed yet; it keeps arriving for weeks",
    "why_not_arbitraged": "young coins are thin, volatile and excluded by quant books with history requirements",
    "cost_budget_bps": "weekly turnover ~1x at ~20-30 bps on young coins; needs > 40 bps per 7 d gross",
    "kill_rule": "confirm-year mean net <= 0 at 7 d, or gate OOS <= 0",
}


def scores(panel: dict[str, pd.DataFrame]) -> pd.DataFrame:
    close = panel["close"]
    ret_14d = close / close.shift(14 * 24) - 1
    age = panel["age_days"]
    young = (age >= 30) & (age <= 365)
    liquid = panel["quote_volume"].rolling(24 * 7, min_periods=24 * 3).mean() * 24 > 2e6
    return ret_14d.where(young & liquid)
