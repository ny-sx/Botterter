r"""Abnormal Korean crowding (K5, cross; new data 2026-12-17: Upbit KRW traded value).

Score = the coin's 24 h Upbit KRW share of traded value (`korea_share_24h`) divided by its own trailing 30-day median
of the same quantity: how much more Korean retail trades this coin today than it usually does. Ranked only among
coins with an Upbit KRW market (finite share), >= $5M/day Binance volume. Side pre-registered: FADE (short the coins
Korean retail suddenly crowds into, long the ones it suddenly ignores), 3 days, inv-vol, top / bottom 25 %.

Difference to the factor sweep: `korea_share_1d` ranks the LEVEL, which is mostly a fixed clientele (BSV, XRP, ZETA,
ONDO always sit at 15-30 %: research/chk_korea_share_dist.py); `korea_share_change_3d` is a 3-day difference that
also scales with the level. The ratio to the coin's own baseline isolates a change of attention by one crowd, which
is the mechanism; both sweep cells were read before this file (fade side, t 1.13 and t 0.6).

Who loses: Korean spot retail (long-only, no leverage, high turnover) piling into a coin outside its usual habit;
global holders and arbitrageurs supply them at prices the coin does not keep once the Korean attention fades.
Long leg: coins Korean retail abandoned, where the extra selling of the departing crowd has stopped.
Why not arbitraged: the measure needs Upbit volume data, the edge is a slow multi-day drift in mid caps that
large funds cannot size, and Korean residents cannot short on Upbit.
Caveat: korea_share is NaN on HL forward data, so a pass can be confirmed but not traded until a live Upbit feed
exists (human decision).
"""
import numpy as np
import pandas as pd

NAME = "xs_korea_abnormal_share_fade"
KIND = "cross"
FAMILY = "other"
BAR_MINUTES = 60
HORIZONS = [1440, 4320, 10080]
QUANTILE = 0.25
WEIGHTING = "inv_vol"
MIN_COINS = 10
WARMUP_DAYS = 35
CONFIRM = {"horizon": 4320, "side": "fade"}
MECHANISM = {
    "counterparty": "Korean spot retail crowding into a coin beyond its usual share of the coin's volume",
    "why_they_lose": "a temporary attention burst of a long-only crowd lifts the price above what holders keep "
                     "supplying into; the crowd leaves and the premium decays over days",
    "why_not_arbitraged": "Upbit volume data is not watched offshore; no shorting on Upbit; mid-cap capacity too "
                          "small for funds",
    "cost_budget_bps": "turnover ~0.5-1 per 3 d x ~12 bps taker => ~6-12 bps per period; needs > 20 bps gross",
    "kill_rule": "confirm fails, or (with a live Upbit feed) 60 forward days with mean net <= 0",
}


def scores(panel: dict[str, pd.DataFrame]) -> pd.DataFrame:
    ks = panel["korea_share_24h"]
    base = ks.rolling(24 * 30, min_periods=24 * 15).median().shift(24)
    ratio = np.log(ks / base)
    liquid = panel["quote_volume"].rolling(24 * 7, min_periods=24 * 3).mean() * 24 > 5e6
    return ratio.where(liquid & np.isfinite(ratio) & (base > 0))
