r"""Carry exhaustion (C16): a coin's longs have paid >= 1 % of notional in funding over the last 7 days (about 52 %
APR, Binance settled rates normalised per hour) while the coin went nowhere against BTC (|7 d excess| <= 5 %).
Short it, hourly entry, hold 3 days (pre-registered).

Who loses: leveraged longs who pay a large, visible carry for a position that does not move. Each settlement
drains their margin; the longs that give up close by selling, and the high funding also keeps new longs away,
so the marginal flow is net selling. Short sellers are paid the carry while they wait (charged in the screen).
Differs from `funding_carry` (rejected: shorts extreme funding regardless of price, i.e. mostly pumping coins
that keep trending) and from `trapped_longs_short` (price falling, OI rising): here the price is flat, so the
event isolates longs paying for nothing. Thresholds are round numbers chosen from the mechanism before exploring
(1 % / 7 d, 5 % band, >= 60 days listed so new-listing funding chaos is excluded); refractory 7 days.
"""
import numpy as np
import pandas as pd

NAME = "carry_exhaustion_short"
FAMILY = "funding_oi"
UNIVERSE = "hl"
ENTRY = "hourly"
HORIZONS = [1440, 4320, 10080]
REFRACTORY_MINUTES = 7 * 1440
WARMUP_DAYS = 8
CONFIRM = {"horizon": 4320, "side": "follow"}    # follow = trade `direction` = short
MECHANISM = {
    "counterparty": "leveraged longs who keep paying ~1 %/week in funding on a coin that is flat vs BTC",
    "why_they_lose": "the carry drains their margin with no price reward; the ones who give up sell, and the "
                     "carry deters new longs, so the marginal flow is net selling",
    "why_not_arbitraged": "shorting a crowded-long coin risks a squeeze; carry funds harvest the funding with "
                          "spot hedges (no directional view), so the price pressure is left alone",
    "cost_budget_bps": "HL taker ~12-25 bps round trip, funding received ~40 bps over 3 d; needs > 30 bps "
                       "gross excess vs same-age coins",
    "kill_rule": "confirm-year mean net <= 0 at 3 d, or forward mean net < 0 after 30 HL events",
}
DAY = 1440


def events(bars: pd.DataFrame) -> pd.DataFrame:
    empty = pd.DataFrame({"direction": pd.Series(dtype=int)})
    f = bars["funding_rate_h"]
    if f.notna().sum() < 8 * DAY:
        return empty
    cum7 = f.rolling(7 * DAY, min_periods=int(6.5 * DAY)).mean() * 168
    rel = np.log(bars["close"] / bars["btc_close"])
    ex7 = np.exp(rel - rel.shift(7 * DAY)) - 1
    hit = (cum7 >= 0.01) & (ex7.abs() <= 0.05) & (bars["listed_days"] >= 60)
    hit = hit.fillna(False)
    if not hit.any():
        return empty
    return pd.DataFrame({"direction": -1}, index=bars.index[hit.to_numpy()])
