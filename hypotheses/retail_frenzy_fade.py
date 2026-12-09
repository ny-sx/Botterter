"""Retail frenzy (B1 retail chasing, measured by trade size). A 1-hour move >= 3 % vs BTC made by a burst of SMALL
trades -- trade count >= 3x its 7-day hourly average while average trade size (quote/trade) <= 0.8x its 7-day
average -- is retail chasing, not informed size. Retail-driven moves carry no information and revert as liquidity
providers lean on them. Who loses: small late chasers. Mirror of big_trade_size (where big prints on a move were
mildly wrong-way, i.e. exhaustion): here we fade the small-print frenzy. Expected: fade over 4-24 h.
Rev 1 (2026-12-09): size threshold 0.6x -> 0.8x because 0.6x gave only 46 events on 15 days (too rare to judge)."""
import numpy as np
import pandas as pd

NAME = "retail_frenzy_fade"
FAMILY = "other"
HORIZONS = [240, 720, 1440]
REFRACTORY_MINUTES = 720
WARMUP_DAYS = 8
CONFIRM = None

H, D7 = 60, 7 * 1440
MOVE = 0.03


def events(bars: pd.DataFrame) -> pd.DataFrame:
    n1 = bars["trades"].rolling(H, min_periods=H).sum()
    q1 = bars["quote_volume"].rolling(H, min_periods=H).sum()
    n7 = bars["trades"].rolling(D7, min_periods=D7 // 2).sum()
    q7 = bars["quote_volume"].rolling(D7, min_periods=D7 // 2).sum()
    avg_n7 = n7 / (D7 / H)
    size1 = q1 / n1.where(n1 > 0)
    size7 = q7 / n7.where(n7 > 0)
    r = (bars["close"] / bars["close"].shift(H)) - (bars["btc_close"] / bars["btc_close"].shift(H))
    hit = (n1 >= 3 * avg_n7) & (size1 <= 0.8 * size7) & (r.abs() >= MOVE)
    return pd.DataFrame({"direction": np.sign(r[hit])}, index=bars.index[hit])
