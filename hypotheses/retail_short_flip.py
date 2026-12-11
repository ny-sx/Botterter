r"""Retail majority flips short: the first time in 7 days that Binance's all-accounts long/short ACCOUNT ratio
(`ls_accounts`, the retail crowd: one vote per account, so it counts small accounts) drops below 1.0, i.e. more
accounts are short than long. Expected move: the coin outperforms BTC over the next 1-7 days (long).

Who is on the other side: small accounts that open shorts after a rise ("it has gone too far"). Retail is long most
of the time (median ratio ~1.9, below 1 only ~9 % of the time), so a majority-short crowd is an unusual, crowded,
small-account short with tight liquidation prices; its stops and liquidations are buy orders above the market.
This is a time-series reading of the retail ratio on one coin. The factor sweep's `retail_contrarian` ranks the raw
LEVEL across coins (t 0.84) and mixes in structural differences between coins (some coins always have a low ratio);
here each coin is compared with its own 1.0 boundary and only the crossing is an event.

Data: Binance 5m metrics from 2024-12, so the explore window holds about one year. Not forward-trackable on HL
(HL has no account ratio: the ledger sees NaN); a strategy would need the Binance metrics feed. Thresholds (1.0 =
majority short, 7 days of no prior crossing) come from the mechanism, chosen before looking.
"""
import numpy as np
import pandas as pd

NAME = "retail_short_flip"
FAMILY = "funding_oi"
UNIVERSE = "hl"
ENTRY = "hourly"
HORIZONS = [1440, 4320, 10080]
REFRACTORY_MINUTES = 7 * 1440
WARMUP_DAYS = 8
CONFIRM = {"horizon": 4320, "side": "follow"}   # follow = long after the retail crowd turns majority short
MECHANISM = {
    "counterparty": "small (retail) accounts that turn majority-short a coin, usually after it rose",
    "why_they_lose": "a crowded small-account short with high leverage and tight stops; its stop and liquidation "
                     "orders are market buys that push the price up, and retail fades trends that persist",
    "why_not_arbitraged": "the account ratio is a public but noisy sentiment number most funds ignore; going long "
                          "a coin that already rose feels late; small coins and small size",
    "cost_budget_bps": "HL taker ~15-30 bps round trip + 3 d funding (shorts crowded -> often received); needs > 60 bps",
    "kill_rule": "confirm-year mean <= 0 at 3 d, or excess vs market <= 0 in the explore screen",
}
DAY = 1440


def events(bars: pd.DataFrame) -> pd.DataFrame:
    empty = pd.DataFrame({"direction": pd.Series(dtype=int)})
    if "ls_accounts" not in bars:
        return empty
    ls = bars["ls_accounts"].where(bars["ls_accounts"] > 0)
    if ls.notna().sum() < 8 * DAY:
        return empty
    below = (ls < 1.0)
    known = ls.notna()
    # no crossing below 1.0 in the previous 7 days, and the ratio was observed over those 7 days
    prior_below = below.astype(float).shift(1).rolling(7 * DAY, min_periods=1).max()
    prior_known = known.astype(float).shift(1).rolling(7 * DAY, min_periods=1).mean()
    hit = below & (prior_below == 0) & (prior_known > 0.9)
    hit = hit.fillna(False).astype(bool)
    if not hit.any():
        return empty
    return pd.DataFrame({"direction": 1}, index=bars.index[hit.to_numpy()])
