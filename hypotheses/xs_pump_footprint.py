"""Pump footprint (cross, new mechanism): spikiness of volume over the last 7 days, max hourly quote volume divided by
the mean hourly quote volume. Coordinated pumps (Telegram groups, insiders, market-maker "campaigns" on thin coins)
leave a few huge hours in an otherwise quiet tape. Short the spikiest coins, long the smoothest.

Who loses: retail who buy into a coordinated pump and hold the bags while the organisers distribute over the
following days. Different from tested ideas: attention decay / volume shock compare 7d volume with 60d (a level
shift); MAX uses returns. This uses the intra-week shape of volume, which a pump leaves even when the price round-trips.
"""
import numpy as np
import pandas as pd

NAME = "xs_pump_footprint"
KIND = "cross"
FAMILY = "other"
BAR_MINUTES = 60
HORIZONS = [1440, 4320, 10080]
QUANTILE = 0.2
WEIGHTING = "inv_vol"
MIN_COINS = 10
WARMUP_DAYS = 30
CONFIRM = {"horizon": 4320, "side": "follow"}   # follow = long smooth volume, short spiky
MECHANISM = {
    "counterparty": "retail who chase coordinated pumps in thin coins and hold the bags",
    "why_they_lose": "organisers distribute into their demand over days after the burst",
    "why_not_arbitraged": "thin coins, small capacity, squeeze risk; funds cannot trade them at size",
    "cost_budget_bps": "turnover ~0.6 per 3d x ~20 bps (thin coins) -> needs > 25 bps per 3d",
    "kill_rule": "mean net <= 0 over 60 forward periods",
}


def scores(panel: dict[str, pd.DataFrame]) -> pd.DataFrame:
    qv = panel["quote_volume"]
    w = 24 * 7
    spik = qv.rolling(w, min_periods=24 * 5).max() / qv.rolling(w, min_periods=24 * 5).mean()
    liquid = qv.rolling(w, min_periods=24 * 5).mean() * 24 > 5e6
    return (-np.log(spik)).where(liquid)
