"""Absorption (new mechanism, order-flow vs price divergence). Over 24 hours aggressive (taker) flow is clearly
one-sided -- taker buy share of quote volume <= 46 % (sellers hitting bids) -- yet the coin still rose >= 2 % versus
BTC. Someone patient is absorbing the aggressive selling with resting limit orders and winning: a large passive
buyer accumulating. When the aggressive sellers run out, price moves further in the absorber's direction. Mirror:
taker buy share >= 52 % while the coin fell >= 2 % versus BTC (passive distribution into aggressive buying), short.
Expected: follow the price direction (the absorber's side) over 4-24 h. Who loses: aggressive takers leaning on a
level held by a patient large trader. Differs from taker_flow_persist (follows the flow, 30m) -- here the flow and the
price DISAGREE over a day and we bet with price. Thresholds: daily share median 48.9 %, 3rd/97th pct ~46 %/52 %
(distribution checked, not outcomes)."""
import numpy as np
import pandas as pd

NAME = "absorption"
FAMILY = "other"
HORIZONS = [240, 720, 1440]
REFRACTORY_MINUTES = 1440
WARMUP_DAYS = 2
CONFIRM = None

W = 1440
LOW, HIGH = 0.46, 0.52
MOVE = 0.02


def events(bars: pd.DataFrame) -> pd.DataFrame:
    tb = bars["taker_buy_quote_volume"].rolling(W, min_periods=W).sum()
    qv = bars["quote_volume"].rolling(W, min_periods=W).sum()
    share = tb / qv.where(qv > 0)
    r = (bars["close"] / bars["close"].shift(W)) - (bars["btc_close"] / bars["btc_close"].shift(W))
    up = (share <= LOW) & (r >= MOVE)
    dn = (share >= HIGH) & (r <= -MOVE)
    d = pd.Series(np.where(up, 1, np.where(dn, -1, 0)), index=bars.index)
    d = d[d != 0]
    return pd.DataFrame({"direction": d})
