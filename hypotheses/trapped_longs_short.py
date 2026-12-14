r"""Trapped leveraged longs: a coin-specific decline on RISING open interest while longs still pay funding, short 3 d.

Event (HL universe, Binance OI / funding, explore data from 2024-12): the coin fell >= 10 % vs BTC over 7 days,
its open interest in coins rose >= 15 % over the same 7 days, and its 3-day mean funding is still >= the neutral
rate (0.125 bp/h = 0.01 % per 8 h). Rising OI in a decline is ambiguous (new shorts or longs averaging down);
positive funding resolves it: longs are the side demanding leverage, so the new open interest is mostly long
dip-buyers adding to losing positions. First time per 7 days.

Expected move: further decline over 3 days. Who loses: leveraged dip-buyers anchored to the pre-decline price; their
stock of underwater longs is future forced supply (margin calls, stops) and they pay funding while they wait.
This is R6 (`retail_dip_buyers`: right sign, excess +87 bps, only 53 events) measured on the whole leveraged book
(OI + funding) instead of the retail account ratio, which gives more events and a direct measure of position
size. It is not C8 (`xs_oi_confirmed_trend`, a cross book of 3d return x OI change, dead): the funding filter
selects the trapped-long case only, and the horizon follows the liquidation pressure (3 d).
Thresholds from the mechanism before looking (10 %, 15 %, neutral funding). Explore 2026-12-14 (run 20261214-100108).
"""
import numpy as np
import pandas as pd

NAME = "trapped_longs_short"
FAMILY = "funding_oi"
UNIVERSE = "hl"
ENTRY = "hourly"
HORIZONS = [1440, 4320, 10080]
REFRACTORY_MINUTES = 7 * 1440
WARMUP_DAYS = 8
CONFIRM = {"horizon": 4320, "side": "follow"}   # follow = short (direction -1)
MECHANISM = {
    "counterparty": "leveraged dip-buyers who add longs into a coin-specific decline and keep paying funding",
    "why_they_lose": "anchoring to the pre-decline price; their growing underwater long stock is forced supply when "
                     "margin runs out or stops trigger",
    "why_not_arbitraged": "shorting into a decline with crowded positioning carries squeeze risk; the signal needs "
                          "OI and funding together, and capacity in mid caps is small",
    "cost_budget_bps": "HL taker round trip 10-25 bps + 3 d funding (received while longs pay); needs > 50 bps gross",
    "kill_rule": "confirm-year mean <= 0; forward mean net < 0 after 50 HL events",
}
DAY = 1440


def events(bars: pd.DataFrame) -> pd.DataFrame:
    empty = pd.DataFrame({"direction": pd.Series(dtype=int)})
    lc, lb = np.log(bars["close"]), np.log(bars["btc_close"])
    ex7 = (lc - lc.shift(7 * DAY)) - (lb - lb.shift(7 * DAY))
    oi = bars["oi"]
    oi_up = oi / oi.shift(7 * DAY) >= 1.15
    f3 = bars["funding_rate_h"].rolling(3 * DAY, min_periods=2 * DAY).mean()
    cond = (ex7 <= -0.10) & oi_up & (f3 >= 0.125e-4)
    cond = cond.fillna(False).astype(bool)
    hit = cond & ~cond.shift(1, fill_value=False)
    if not hit.any():
        return empty
    return pd.DataFrame({"direction": -1}, index=bars.index[hit.to_numpy()])
