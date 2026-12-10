r"""Vol-targeting pressure (cross): rank coins by minus log(3-day / 30-day realised volatility of hourly returns);
long the coins whose volatility has fallen most, short the ones whose volatility just spiked; inverse-vol legs,
hold 3 days.

Mechanism (new). Much crypto capital is sized by trailing volatility: volatility-targeting and risk-parity funds,
retail position sizing by ATR, exchange risk tiers and margin requirements that rise with volatility, and market makers
whose inventory limits shrink with volatility. When a coin's volatility jumps, all of them must cut exposure to it over
the following days regardless of its prospects (they rebalance on daily-to-weekly schedules with smoothed vol
estimates), and when volatility falls they add. That predictable, information-free flow should push vol-spike coins
down and calm coins up for a few days after the ranking.
Who loses: vol-targeted holders who sell after volatility rises and buy after it falls (pro-cyclical de-risking).
Honest caveat stated before exploring: the factor sweep's `volume_shock` (long coins with a volume spike, @7d t 3.2)
points the other way if vol spikes come with volume spikes, so this file is also a test of which effect dominates;
it is a distinct score (volatility, not volume) and I expect a positive follow only if de-risking pressure is real.
Thresholds before looking: 3 d vs 30 d (short vs medium estimators used by vol-targeters), >= $20M daily volume, top /
bottom 20 %, inverse-volatility legs (so the short leg is not just the riskiest names).
"""
import numpy as np
import pandas as pd

NAME = "xs_vol_target_pressure"
KIND = "cross"
FAMILY = "other"
BAR_MINUTES = 60
HORIZONS = [1440, 4320, 10080]
QUANTILE = 0.2
WEIGHTING = "inv_vol"
MIN_COINS = 10
WARMUP_DAYS = 32
CONFIRM = {"horizon": 4320, "side": "follow"}   # follow = long falling-vol coins, short vol-spike coins
MECHANISM = {
    "counterparty": "volatility-targeted holders (vol-target funds, ATR-sized retail, margin-tier-constrained "
                    "traders, inventory-limited market makers) who de-risk after a coin's volatility jumps",
    "why_they_lose": "their selling (buying) follows volatility, not information, and is spread over days by "
                     "rebalancing schedules and smoothed estimators, so it is predictable price pressure",
    "why_not_arbitraged": "providing liquidity against de-risking means buying the coins that just became the most "
                          "volatile: risk-limited capital avoids exactly those names",
    "cost_budget_bps": "vol ranks turn over ~1 per 3 d x HL taker ~12 bps = ~12 bps; needs > 30 bps per period",
    "kill_rule": "confirm-year mean net <= 0 at 3 d, or a negative mean over 60 forward periods",
}
D = 24


def scores(panel: dict[str, pd.DataFrame]) -> pd.DataFrame:
    close = panel["close"]
    lr = np.log(close).diff()
    rv3 = lr.rolling(3 * D, min_periods=2 * D).std()
    rv30 = lr.rolling(30 * D, min_periods=20 * D).std()
    s = -np.log(rv3 / rv30)
    liquid = panel["quote_volume"].rolling(7 * D, min_periods=3 * D).mean() * D >= 20e6
    s = s.where(liquid & np.isfinite(s))
    return s
