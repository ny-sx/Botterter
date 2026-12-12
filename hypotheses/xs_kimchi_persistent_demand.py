r"""Persistent Korean demand drags the offshore price along (K3, cross; new data 2026-12-12).

Score = 7-day mean of the coin's Korean premium relative to BTC's (`kimchi`), over the coins with an Upbit KRW market
(~38 in the explore window) and >= $20M 7-day mean Binance volume. Long the top 20 % (Koreans persistently pay up),
short the bottom 20 % (persistent Korean discount), equal weight, rebalanced every 7 days, hold 7 days
(pre-registered: follow @7d).

Mechanism: a premium that persists for a week is not a transient spike but sustained Korean net buying that the
coin-transfer arbitrage cannot fully absorb (KRW capital controls: the gap is closed with coins, not money, by a
few residents with offshore accounts and limited KRW). As long as the premium persists, arbitrageurs keep buying
offshore and selling in Korea, a steady price-insensitive offshore bid. The 7-day mean filters wallet-maintenance
spikes (deposit suspensions rarely last a week). Who loses: offshore sellers into the arbitrage bid.

Relation to earlier work (stated before exploring): the sweep's kimchi_contrarian (1-day level) has the high-premium
coins outperforming (contrarian follow t -3.4 @1d; fade +18 bps net @3d, t 1.28, long leg only). This file is the
slower, smoothed version with a mechanism; K1 (kimchi_spike_follow) is the event version of the same flow. If both
are flat, Korean flow carries no offshore signal at hourly-or-slower speed.
Caveats: ~38 names -> ~7 per leg (>= 10 names per book needed for a confirmation: OK at 14); not available on HL
forward data.
"""
import numpy as np
import pandas as pd

NAME = "xs_kimchi_persistent_demand"
KIND = "cross"
FAMILY = "other"
BAR_MINUTES = 60
HORIZONS = [1440, 4320, 10080]
QUANTILE = 0.2
WEIGHTING = "equal"
MIN_COINS = 15
WARMUP_DAYS = 31
CONFIRM = {"horizon": 10080, "side": "follow"}
MECHANISM = {
    "counterparty": "offshore sellers into coin-transfer arbitrageurs who keep buying offshore while Koreans pay a "
                    "persistent premium",
    "why_they_lose": "the arbitrage bid is steady and price-insensitive for as long as the premium persists",
    "why_not_arbitraged": "KRW capital controls; only residents with offshore accounts and KRW capital close the gap",
    "cost_budget_bps": "turnover ~1 per 7 d x ~12 bps; needs > 40 bps gross per 7 d",
    "kill_rule": "net <= 0 over 20 weekly periods on forward data once kimchi is collected live",
}
D = 24


def scores(panel: dict[str, pd.DataFrame]) -> pd.DataFrame:
    k = panel["kimchi"]
    qv_day = panel["quote_volume"].rolling(7 * D, min_periods=3 * D).mean() * D
    k7 = k.rolling(7 * D, min_periods=4 * D).mean()
    return k7.where(qv_day >= 20e6)
