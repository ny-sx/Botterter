"""Crowd fights the trend (C1 positioning, new angle). A coin rose >= 10 % vs BTC over 3 days while its perp traded
at a DISCOUNT to index on average (3-day mean premium <= -5 bps; median is about -2 bps): leveraged traders are net
short into the rally, paying to fight it. As the trend continues they are squeezed out, adding buying. Mirror: down
>= 10 % in 3 days with mean premium >= +3 bps (longs averaging down), follow down. Who loses: counter-trend leveraged
traders. Differs from crowded_premium_slow (premium with a flat price, fade) and leveraged_chase (premium WITH the
move, fade): here positioning is AGAINST the move and we follow the move. Expected: follow over 4-24 h."""
import numpy as np
import pandas as pd

NAME = "shorts_fight_trend"
FAMILY = "funding_oi"
HORIZONS = [240, 720, 1440]
REFRACTORY_MINUTES = 1440
WARMUP_DAYS = 4
CONFIRM = None

W = 3 * 1440
MOVE = 0.10


def events(bars: pd.DataFrame) -> pd.DataFrame:
    p = bars["premium"].rolling(W, min_periods=W // 2).mean()
    r = (bars["close"] / bars["close"].shift(W)) - (bars["btc_close"] / bars["btc_close"].shift(W))
    up = (r >= MOVE) & (p <= -0.0005)
    dn = (r <= -MOVE) & (p >= 0.0003)
    d = pd.Series(np.where(up, 1, np.where(dn, -1, 0)), index=bars.index)
    d = d[d != 0]
    return pd.DataFrame({"direction": d})
