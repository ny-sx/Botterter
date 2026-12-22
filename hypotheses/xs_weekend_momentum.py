r"""B3b (new, 2026-12-22): cross-sectional momentum held only over the weekend. On Friday and Saturday at 24:00 UTC rank
coins by their 7-day return, long the winners / short the losers for one day; flat Monday to Friday.

Mechanism. On weekdays funded desks (market makers' inventory books, stat-arb, basis traders with bank rails) lean
against retail trend chasing. From Friday night their banks, wires and risk staff are off, so they carry smaller books
and retail trend-following flow meets less resistance. The trend therefore runs over the weekend.
Who loses: the desks / holders who supply the losers' and winners' liquidity over the weekend at stale weekday levels.

Prior evidence, stated: `weekend_fade` (2026-12-08) found no Monday reversal of weekend moves; that result made the
opposite reading (weekend trends run) plausible, so the direction is partly post hoc. It tested what happens AFTER the
weekend, not during it. Plain `mom_7d` @1d in the sweep is weak (t 0.70 net); this file must beat that by timing alone.
Expected shape: only the 1-day hold matters (each book lives one day). Longer horizons would leave the weekend, so
none is listed. 7-day lookback = the sweep's standard week; no grid.
"""
import numpy as np
import pandas as pd

NAME = "xs_weekend_momentum"
KIND = "cross"
FAMILY = "other"
BAR_MINUTES = 1440
HORIZONS = [1440]
QUANTILE = 0.2
WEIGHTING = "inv_vol"
MIN_COINS = 10
WARMUP_DAYS = 60
CONFIRM = {"horizon": 1440, "side": "follow"}
MECHANISM = {
    "counterparty": "weekday desks and holders whose resting liquidity meets retail trend chasing over the weekend",
    "why_they_lose": "banks, wires and risk staff are off, so they run smaller books and do not lean against the "
                     "trend; those who do quote are run over",
    "why_not_arbitraged": "the capital that would lean against or front-run it is the capital that is constrained on "
                          "weekends",
    "cost_budget_bps": "a full round trip per weekend, ~12-15 bps over two days; needs > 15 bps gross per day",
    "kill_rule": "explore t_day < 2, or confirm-year mean net per day <= 0",
}


def scores(panel: dict[str, pd.DataFrame]) -> pd.DataFrame:
    close = panel["close"]
    liquid = (panel["quote_volume"].rolling(7, min_periods=3).mean() >= 20e6) & (panel["age_days"] >= 60)
    s = (close / close.shift(7) - 1).where(liquid)
    s = s.where(pd.Series(close.index.dayofweek, index=close.index).isin([4, 5]), axis=0)  # Fri / Sat daily bars
    if "BTC" in s:
        s["BTC"] = np.nan
    return s
