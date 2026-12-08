"""Top-trader vs crowd divergence (C2). Binance's top-trader long/short POSITION ratio rising >= 10 % over 24h while the
price fell >= 3 % (or falling >= 10 % while the price rose >= 3 %) means the largest accounts are adding against the
move. Large accounts are on average better informed / better capitalised than the crowd that drives the move.
Who loses: the crowd chasing the 24h move. Direction = side the top traders are adding (+1 = top traders adding
longs into a drop); expected: FOLLOW at 4-24h."""
import numpy as np
import pandas as pd

NAME = "top_trader_divergence"
FAMILY = "other"
HORIZONS = [240, 720, 1440]
REFRACTORY_MINUTES = 720
WARMUP_DAYS = 2
CONFIRM = None

LS_CHG = 0.10
MOVE = 0.03


def events(bars: pd.DataFrame) -> pd.DataFrame:
    ls = bars["top_ls_positions"]
    ls_chg = ls / ls.shift(1440) - 1
    ret = bars["close"] / bars["close"].shift(1440) - 1
    up = (ls_chg >= LS_CHG) & (ret <= -MOVE)
    dn = (ls_chg <= -LS_CHG) & (ret >= MOVE)
    d = pd.Series(0, index=bars.index)
    d[up] = 1
    d[dn] = -1
    d = d[d != 0]
    return pd.DataFrame({"direction": d.astype(int)}, index=d.index)
