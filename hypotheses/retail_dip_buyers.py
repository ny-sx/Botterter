r"""Retail buys the falling knife: a coin has fallen >= 15 % against BTC over 7 days while Binance's all-accounts
long/short account ratio (`ls_accounts`, the retail crowd) makes a new 30-day HIGH, i.e. small accounts keep
adding longs into the decline. Expected move: the coin keeps underperforming BTC over the next 1-7 days (short).

Who is on the other side: retail accounts averaging down. Their longs are supply that has not been sold yet (the
"capitulation" has not happened), they are levered, and their liquidation prices sit below the market. When they
give up, they sell. The informed seller that drove the 15 % decline is still distributing against their bids.
Contrast: `retail_capitulation` (written in the same batch) is the other half of the same theory: the bottom
comes when retail has given up (ratio collapsing), not while it is still buying.

Caveat known before exploring: the factor sweep's `retail_ls_change_3d` says that at 1 day a rising retail ratio
predicts slight OUTPERFORMANCE (short-term reversal: retail are liquidity providers to the 1-day move). This file
asks a different question at a different horizon: a large 7-day decline plus a 30-day extreme in retail buying,
held 3 days. Data: Binance 5m metrics from 2024-12 (one explore year); not forward-trackable on HL (no account
ratio there). Thresholds (15 %, 7 d, 30-day high) chosen from the mechanism before looking.
"""
import numpy as np
import pandas as pd

NAME = "retail_dip_buyers"
FAMILY = "funding_oi"
UNIVERSE = "hl"
ENTRY = "hourly"
HORIZONS = [1440, 4320, 10080]
REFRACTORY_MINUTES = 3 * 1440
WARMUP_DAYS = 31
CONFIRM = {"horizon": 4320, "side": "follow"}   # follow = short (direction -1)
MECHANISM = {
    "counterparty": "retail accounts averaging down into a coin-specific decline (account ratio at a 30-day high)",
    "why_they_lose": "anchoring on the pre-decline price; their levered longs are unsold supply with liquidation "
                     "prices below the market, and the informed seller is still distributing",
    "why_not_arbitraged": "shorting after -15 % looks late and risks a squeeze; the account ratio is ignored by most "
                          "funds; small coins",
    "cost_budget_bps": "HL taker ~15-30 bps round trip + 3 d funding (longs crowded -> shorts usually receive); "
                       "needs > 60 bps",
    "kill_rule": "confirm-year mean <= 0 at 3 d, or excess vs market <= 0 in the explore screen",
}
DAY = 1440


def events(bars: pd.DataFrame) -> pd.DataFrame:
    empty = pd.DataFrame({"direction": pd.Series(dtype=int)})
    if "ls_accounts" not in bars:
        return empty
    ls = bars["ls_accounts"].where(bars["ls_accounts"] > 0)
    if ls.notna().sum() < 31 * DAY:
        return empty
    c, b = bars["close"], bars["btc_close"]
    exc7 = (c / c.shift(7 * DAY) - 1) - (b / b.shift(7 * DAY) - 1)
    prior_max = ls.shift(1).rolling(30 * DAY, min_periods=25 * DAY).max()
    cond = (exc7 <= -0.15) & (ls > prior_max)
    cond = cond.fillna(False).astype(bool)
    hit = cond & ~cond.shift(1, fill_value=False)
    if not hit.any():
        return empty
    return pd.DataFrame({"direction": -1}, index=bars.index[hit.to_numpy()])
