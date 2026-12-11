r"""Retail gives up in a coin-specific drop: the coin falls >= 10 % against BTC in 24 h on a day BTC itself is
not crashing (BTC 24h >= -5 %), and Binance's all-accounts long/short account ratio (`ls_accounts`) falls >= 20 %
over the same 24 h, i.e. small long accounts were liquidated or closed (normally the ratio RISES in a drop because
retail buys dips). Expected move: the coin rebounds against BTC over the next 1-7 days (long).

Who is on the other side: retail longs forced out (liquidation engine sells at market) or capitulating by hand at
the low. Their selling is price-insensitive and concentrated, so the price overshoots; once they are gone the
marginal seller is gone too. This is the counterpart of `retail_dip_buyers` (same batch): retail still buying =
supply ahead, retail flushed = supply exhausted. It differs from `long_flush_rebound` (F1b, OI -20 %, t 1.38) in the
measure: OI counts contracts (big accounts dominate), the account ratio counts accounts, so it isolates the small
accounts' capitulation; and from `idio_crash_follow` (N1: -20 % news crashes continue) by requiring the retail
flush, which a news crash without leverage does not have.

Data: Binance 5m metrics from 2024-12 (one explore year); not forward-trackable on HL (no account ratio there).
Thresholds (10 %, 20 %, BTC -5 % to separate it from the market-wide F5 overshoot) chosen before looking.
"""
import numpy as np
import pandas as pd

NAME = "retail_capitulation"
FAMILY = "funding_oi"
UNIVERSE = "hl"
ENTRY = "hourly"
HORIZONS = [1440, 4320, 10080]
REFRACTORY_MINUTES = 3 * 1440
WARMUP_DAYS = 2
CONFIRM = {"horizon": 4320, "side": "follow"}   # follow = long the flushed coin
MECHANISM = {
    "counterparty": "small long accounts liquidated or capitulating in a coin-specific drop (account ratio -20 %)",
    "why_they_lose": "forced or panicked, price-insensitive selling concentrated in hours; the concession reverts "
                     "once the small-account supply is gone",
    "why_not_arbitraged": "buying a coin that just fell 10 % on its own looks like catching bad news; rare events in "
                          "small coins, small capacity",
    "cost_budget_bps": "HL taker ~15-30 bps round trip + 3 d funding; needs > 60 bps",
    "kill_rule": "confirm-year mean <= 0 at 3 d, or excess vs market <= 0 in the explore screen",
}
DAY = 1440


def events(bars: pd.DataFrame) -> pd.DataFrame:
    empty = pd.DataFrame({"direction": pd.Series(dtype=int)})
    if "ls_accounts" not in bars:
        return empty
    ls = bars["ls_accounts"].where(bars["ls_accounts"] > 0)
    if ls.notna().sum() < 2 * DAY:
        return empty
    c, b = bars["close"], bars["btc_close"]
    rb = b / b.shift(DAY) - 1
    exc = (c / c.shift(DAY) - 1) - rb
    dls = ls / ls.shift(DAY) - 1
    cond = (exc <= -0.10) & (rb >= -0.05) & (dls <= -0.20)
    cond = cond.fillna(False).astype(bool)
    hit = cond & ~cond.shift(1, fill_value=False)
    if not hit.any():
        return empty
    return pd.DataFrame({"direction": 1}, index=bars.index[hit.to_numpy()])
