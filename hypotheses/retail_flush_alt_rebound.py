"""Whole-market retail flush, read as market timing for alts vs BTC (new R8; the reading suggested by
`retail_capitulation` / `retail_short_flip`, run 20261211-100107: retail account-ratio moves are market-wide
liquidation gauges, not coin-specific signals).

Event: on a stress day (BTC 24h <= -3 %), the coin's Binance all-accounts long/short account ratio (`ls_accounts`,
the retail crowd) falls >= 15 % in 24 h, i.e. small long accounts are liquidated or give up across the market.
Trade: long the coin, BTC-hedged (= long alts vs BTC), from the first HH:11, hold 1-7 days.

Difference from tested files: `retail_capitulation` (R7) required a COIN-SPECIFIC drop (-10 % vs BTC on a calm BTC
day) and was flat (t -0.4); `crash_overshoot_rebound` (F5) uses a price overshoot, not the retail gauge. Here the
trigger is the market-wide flush itself and the bet is on the alt basket vs BTC; the screen clusters by day, so the
effective sample is the number of flush days, not coins. The "excess vs market" column will be ~0 by construction
(every alt fires on the same day); read the pooled net and t_day.

Thresholds fixed from the mechanism before exploring: -15 % in 24 h (half of the largest daily ratio swings seen in
R7's notes), BTC -3 % (a stress day, not a crash filter). `ls_accounts` exists from 2024-12, so the explore window
has about one year: years 1/1 at best, weak evidence by construction.
"""
import numpy as np
import pandas as pd

NAME = "retail_flush_alt_rebound"
FAMILY = "funding_oi"
UNIVERSE = "hl"
ENTRY = "hourly"
HORIZONS = [1440, 4320, 10080]
REFRACTORY_MINUTES = 3 * 1440
WARMUP_DAYS = 2
CONFIRM = {"horizon": 4320, "side": "follow"}   # follow = long the alt vs BTC for 3 days
MECHANISM = {
    "counterparty": "small leveraged long accounts on alts, liquidated or capitulating on a market-wide stress day",
    "why_they_lose": "forced, price-insensitive selling concentrated in alts (where retail leverage sits); once the "
                     "small-account supply is gone, alts recover part of the overshoot vs BTC",
    "why_not_arbitraged": "buying alts in a deleveraging day needs balance sheet when makers withdraw; the payoff is "
                          "lumpy (one bet per flush day) and Sharpe-poor per coin",
    "cost_budget_bps": "HL taker ~15-25 bps round trip + 3 d funding; needs > 60 bps gross at 3 d",
    "kill_rule": "confirm-year mean <= 0 at 3 d, or forward HL flush days (positions data) show no alt rebound",
}
DAY = 1440


def events(bars: pd.DataFrame) -> pd.DataFrame:
    empty = pd.DataFrame({"direction": pd.Series(dtype=int)})
    if "ls_accounts" not in bars:
        return empty
    ls = bars["ls_accounts"].where(bars["ls_accounts"] > 0)
    if ls.notna().sum() < 2 * DAY:
        return empty
    b = bars["btc_close"]
    rb = b / b.shift(DAY) - 1
    dls = ls / ls.shift(DAY) - 1
    cond = ((dls <= -0.15) & (rb <= -0.03)).fillna(False).astype(bool)
    hit = cond & ~cond.shift(1, fill_value=False)
    if not hit.any():
        return empty
    return pd.DataFrame({"direction": 1}, index=bars.index[hit.to_numpy()])
