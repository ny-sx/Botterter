r"""Breakeven supply in old coins: short a coin listed >= 365 days when it closes back above its 90-day VWAP for the
first time after having been >= 25 % below it within the last 30 days. Event file, HL universe, entry hourly,
short, 3 days.

Mechanism (disposition effect at the cost basis; L10 moved to old coins). `listing_anchor_breakeven` tested the same
breakeven supply at the listing-day VWAP of young coins and died on the young-coin bleed (same-age excess ~ 0).
Old coins have no such base rate, so the mechanism can be tested cleanly: the 90-day VWAP is the cost basis of the
quarter's buyers; when the price comes back to it after a deep drawdown, the holders who refused to sell at a loss
sell at breakeven ("get me out even"), capping the rally.

Who loses: late rally buyers who meet the breakeven supply; the breakeven sellers themselves give up the upside.
Why it is not arbitraged: the cost basis must be estimated from volume; the signal is rare per coin and the
rally often has news behind it (squeeze risk).

Fixed before looking: 90-day VWAP (same reference as `xs_capital_gains_overhang`), -25 % drawdown below it within 30
days (a real underwater cohort), the first close back above (the breakeven moment), one event per coin per 30
days, 3-day hold.
"""
import numpy as np
import pandas as pd

NAME = "vwap_breakeven_old"
FAMILY = "other"
UNIVERSE = "hl"
ENTRY = "hourly"
HORIZONS = [1440, 4320, 10080]
REFRACTORY_MINUTES = 30 * 1440
WARMUP_DAYS = 91
CONFIRM = {"horizon": 4320, "side": "follow"}   # follow = trade `direction` = short
MECHANISM = {
    "counterparty": "late rally buyers who meet the breakeven supply of holders who refused to sell at a loss",
    "why_they_lose": "underwater holders sell at their cost basis (disposition effect), capping the rally there",
    "why_not_arbitraged": "the cost basis must be estimated from volume; rare per coin; rallies may carry news",
    "cost_budget_bps": "HL taker round trip ~15-25 bps plus 3 d funding (shorts usually receive after a rally); "
                       "needs > 50 bps gross at 3 d",
    "kill_rule": "confirm-year mean net <= 0 at 3 d, or forward mean net < 0 after 30 HL events",
}

DAY = 1440


def events(bars: pd.DataFrame) -> pd.DataFrame:
    empty = pd.DataFrame({"direction": pd.Series(dtype=int)})
    # hourly resample keeps the 90-day sums cheap; the VWAP is known at each hour's close
    h = pd.DataFrame({
        "qv": bars["quote_volume"].fillna(0.0).resample("60min").sum(),
        "close": bars["close"].resample("60min").last(),
    })
    base_vol = (h["qv"] / h["close"]).where(h["close"] > 0)
    win = 90 * 24
    vwap_h = h["qv"].rolling(win, min_periods=win - 48).sum() / base_vol.rolling(win, min_periods=win - 48).sum()
    # stamp the hourly VWAP on the minute grid at the hour's last minute and forward-fill (no look-ahead)
    vwap_h.index = vwap_h.index + pd.Timedelta(minutes=59)
    vwap = vwap_h.reindex(bars.index).ffill()
    c = bars["close"]
    below = (c <= 0.75 * vwap).astype(float)
    was_deep = below.rolling(30 * DAY, min_periods=1).max().shift(1) > 0
    above = c > vwap
    first_above = above & ~above.shift(1, fill_value=True)
    hit = (first_above & was_deep & (bars["listed_days"] >= 365)).fillna(False)
    if not hit.any():
        return empty
    return pd.DataFrame({"direction": -1}, index=bars.index[hit.to_numpy()])
