"""Weekend illiquidity (B3). Moves made between Friday 23:59 and Sunday 23:59 UTC happen on thin books with desks offline;
a coin that moved >= 3 % against BTC over the weekend was pushed by a small amount of flow. When institutional
liquidity returns on Monday, part of that move reverts. Who loses: weekend traders who pay for immediacy in a thin
book. Event at the close of Sunday 23:59 UTC; direction = sign of the weekend move vs BTC; expected: FADE at 4-24h."""
import numpy as np
import pandas as pd

NAME = "weekend_fade"
FAMILY = "other"
HORIZONS = [240, 720, 1440]
REFRACTORY_MINUTES = 1440
WARMUP_DAYS = 3
CONFIRM = None

MOVE = 0.03


def events(bars: pd.DataFrame) -> pd.DataFrame:
    rel = np.log(bars["close"]) - np.log(bars["btc_close"])
    wk = rel - rel.shift(2 * 1440)
    idx = bars.index
    at = (idx.dayofweek == 6) & (idx.hour == 23) & (idx.minute == 59)
    hit = pd.Series(at, index=idx) & (wk.abs() >= MOVE)
    d = np.sign(wk[hit]).astype(int)
    return pd.DataFrame({"direction": d}, index=d.index)
