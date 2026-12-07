"""Liquidation overshoot. A sharp 15-minute move while open interest (in coins, not dollars) FALLS means positions
were closed, not opened: in a fast move that is mostly forced closing (liquidations, stop-outs). Forced flow is
price-insensitive, so the move overshoots and partly reverts once it is exhausted. The other side: the liquidation
engine and stopped-out traders who must trade now; we supply liquidity just after the cascade.
Expected side: fade. Scanner counterpart on HL: liquidation_proxy (60 s OI resolution)."""
import numpy as np
import pandas as pd

NAME = "liq_overshoot"
FAMILY = "listing_event"    # same family as the liquidation_proxy scanner
HORIZONS = [15, 60, 240]
REFRACTORY_MINUTES = 120
WARMUP_DAYS = 2
CONFIRM = None

MOVE = 0.03                 # |15m return| at least 3 %
OI_DROP = 0.03              # open interest (coins) down at least 3 % over the same 15 minutes


def events(bars: pd.DataFrame) -> pd.DataFrame:
    ret15 = bars["close"] / bars["close"].shift(15) - 1
    oi_chg = bars["oi"] / bars["oi"].shift(15) - 1
    hit = (ret15.abs() >= MOVE) & (oi_chg <= -OI_DROP)
    return pd.DataFrame({"direction": np.sign(ret15[hit])}, index=bars.index[hit])
