"""Large average trade size (new information source, B/C family). When the average trade size (quote volume per
trade) over the last hour is >= 2x (rev 1; first explore 3x) its 7-day average while the coin moves >= 1 % versus BTC, the move is being made
by fewer, larger orders: institutions or whales, who are on average better informed than the many small traders.
Expected: follow over 4-24 h. Who loses: small traders taking the other side of informed size. Differs from
taker_flow_persist (taker buy share, no size information)."""
import numpy as np
import pandas as pd

NAME = "big_trade_size"
FAMILY = "other"
HORIZONS = [240, 720, 1440]
REFRACTORY_MINUTES = 720
WARMUP_DAYS = 8
CONFIRM = None

SIZE_X = 2.0       # rev 1 (2026-12-09): 3.0 gave only 44 events / 20 coins, too rare to judge
MOVE = 0.01


def events(bars: pd.DataFrame) -> pd.DataFrame:
    qv = bars["quote_volume"].fillna(0.0)
    tr = bars["trades"].fillna(0.0)
    s1 = qv.rolling(60, min_periods=45).sum() / tr.rolling(60, min_periods=45).sum()
    s7 = qv.rolling(7 * 1440, min_periods=3 * 1440).sum() / tr.rolling(7 * 1440, min_periods=3 * 1440).sum()
    r = (bars["close"] / bars["close"].shift(60)) - (bars["btc_close"] / bars["btc_close"].shift(60))
    hit = (s1 >= SIZE_X * s7) & (r.abs() >= MOVE) & (tr.rolling(60).sum() >= 100)
    return pd.DataFrame({"direction": np.sign(r[hit])}, index=bars.index[hit])
