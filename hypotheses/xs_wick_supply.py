r"""Wick supply (cross): rank coins by their 7-day net wick share = sum(lower wick - upper wick) / sum(high - low) over
hourly bars; long the coins whose dips are bought (long lower wicks), short the coins whose rallies are sold into
(long upper wicks); inverse-vol legs, hold 7 days.

Mechanism (new: bar shape, not return or volume). Large patient sellers in crypto (vesting recipients, foundations and
treasuries, market makers working off token loans, OTC desks) mostly distribute with resting limit orders above the
market: every rally runs into them and closes off its high, leaving upper wicks hour after hour. Patient accumulators
leave the mirror image (bids that absorb every dip). Such programmes last weeks, so a coin with a week of upper-wick
footprints should keep underperforming while the distribution continues, and vice versa. The score is the bar shape
summed over 168 hourly bars, normalised by the range, so it is not a return or volatility measure.

Who loses: takers who buy the rallies into the hidden supply (and sell the dips into hidden demand) without reading
the footprint; the patient side is the informed or forced one whose programme is not finished.
Why it is not arbitraged: the footprint is noisy per bar and only visible in aggregate; the patient seller's size is
unknown; funds that see it trade it at faster horizons where we cannot compete, but the programme's remaining size
should still move a 7-day book.

Thresholds before looking: 7 d of 1 h bars (a week of a distribution programme), >= $20M daily volume (as the factor
sweep), top / bottom 20 %, inverse-vol legs, horizons 1 / 3 / 7 d; pre-registered at 7 d follow.
"""
import numpy as np
import pandas as pd

NAME = "xs_wick_supply"
KIND = "cross"
FAMILY = "other"
BAR_MINUTES = 60
HORIZONS = [1440, 4320, 10080]
QUANTILE = 0.2
WEIGHTING = "inv_vol"
MIN_COINS = 10
WARMUP_DAYS = 10
CONFIRM = {"horizon": 10080, "side": "follow"}   # follow = long lower-wick (dips bought) coins, short upper-wick coins
MECHANISM = {
    "counterparty": "takers who buy rallies into hidden limit-order supply (vesting / treasury / market-maker "
                    "distribution) and sell dips into hidden accumulation",
    "why_they_lose": "the patient programme lasts weeks and keeps absorbing their flow, so price drifts its way",
    "why_not_arbitraged": "the footprint is visible only in aggregate and its remaining size is unknown; fast funds "
                          "trade it intraday, the weekly drift is left to slow capital",
    "cost_budget_bps": "ranks turn over ~1 per 7 d x HL taker ~12 bps round trip = ~12-15 bps; needs > 40 bps per period",
    "kill_rule": "confirm-year mean net <= 0 at 7 d, or a negative mean over 30 forward periods",
}

D = 24


def scores(panel: dict[str, pd.DataFrame]) -> pd.DataFrame:
    o, h, l, c = panel["open"], panel["high"], panel["low"], panel["close"]
    body_hi = np.maximum(o, c)
    body_lo = np.minimum(o, c)
    upper = (h - body_hi) / c
    lower = (body_lo - l) / c
    rng = (h - l) / c
    net = (lower - upper).rolling(7 * D, min_periods=5 * D).sum()
    tot = rng.rolling(7 * D, min_periods=5 * D).sum()
    s = net / tot
    liquid = panel["quote_volume"].rolling(7 * D, min_periods=3 * D).mean() * D >= 20e6
    s = s.where(liquid & np.isfinite(s) & (tot > 0))
    return s
