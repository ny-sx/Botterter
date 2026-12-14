r"""Young-coin all-time-low break (L25): a coin 30-365 days after its Binance perp listing closes below its lowest
close since listing, after holding that low for >= 14 days (a base that buyers defended). Short, hourly entry,
hold 3 days (pre-registered).

Who loses: dip buyers who bought the post-listing base and put stops just under it, plus every holder: at a new
all-time low nobody who ever bought is in profit, so there is no breakeven buyer anywhere below and the stops
under the base cascade into a holder base that is entirely underwater (capitulation sellers). Differs from
`young_ath_reclaim` (L12, the top of the range), `capitulation_low_long` (F6, old coins, long the flush) and
`listing_anchor_breakeven` (L10, a VWAP anchor): this is the break of a defended base in young coins.
The obvious confound is the young-coin bleed: read the same-age excess first; a raw net with excess t < 2 is the
bleed. Thresholds (14-day base, 30-365 days of age) are round numbers chosen before exploring. The coin's full
post-listing history must be in the 1m data (Binance klines start 2023-12), else the 'all-time' low is not one.
"""
import numpy as np
import pandas as pd

NAME = "young_atl_break_short"
FAMILY = "other"
UNIVERSE = "all"
ENTRY = "hourly"
HORIZONS = [1440, 4320, 10080]
REFRACTORY_MINUTES = 14 * 1440
WARMUP_DAYS = 30
CONFIRM = {"horizon": 4320, "side": "follow"}    # follow = trade `direction` = short
MECHANISM = {
    "counterparty": "dip buyers of a young coin's post-listing base (stops under it) and a holder base that is "
                    "entirely underwater once the all-time low breaks",
    "why_they_lose": "no holder has a breakeven above which to sell later, so the stop cascade meets no natural "
                     "buyer; capitulation follows the break",
    "why_not_arbitraged": "young coins are thin and expensive to short (high funding, squeeze risk), and funds do "
                          "not trade them at size",
    "cost_budget_bps": "worst HL tier ~30-40 bps round trip + funding; needs > 100 bps same-age excess at 3 d",
    "kill_rule": "confirm-year same-age excess t < 1 at 3 d, or forward mean net < 0 after 30 HL events",
}
DAY = 1440


def events(bars: pd.DataFrame) -> pd.DataFrame:
    empty = pd.DataFrame({"direction": pd.Series(dtype=int)})
    close = bars["close"]
    age = bars["listed_days"]
    n_seen = close.notna().cumsum()
    full_hist = n_seen >= (age * DAY * 0.9)       # data covers (almost) the whole post-listing life
    prev_min = close.cummin().shift(1)
    new_low = close < prev_min
    t = pd.Series(np.arange(len(close), dtype=float), index=close.index)
    last_low = t.where(new_low).ffill().shift(1)  # minute index of the previous new low
    gap_ok = (t - last_low) >= 14 * DAY
    hit = new_low & gap_ok & (age >= 30) & (age <= 365) & full_hist
    hit = hit.fillna(False)
    if not hit.any():
        return empty
    return pd.DataFrame({"direction": -1}, index=bars.index[hit.to_numpy()])
