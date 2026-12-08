"""OI build-up without a price move, then a break (C4). Open interest (coins) up >= 10 % over 24h while the price stayed
within +-1 % means new positions crowded into a range on both sides. When the price then moves >= 2 % in 1h, one side
of that fresh, crowded positioning is offside near its entry; their stops and liquidations push the break further.
Who loses: the side that opened in the range and gets stopped out. Setup measured on the 24h ending 1h ago, break =
last 1h return; direction = break direction; expected: FOLLOW at 4-24h."""
import numpy as np
import pandas as pd

NAME = "oi_buildup_break"
FAMILY = "funding_oi"
HORIZONS = [60, 240, 720, 1440]
REFRACTORY_MINUTES = 720
WARMUP_DAYS = 3
CONFIRM = None

OI_UP = 0.10
FLAT = 0.01
BREAK = 0.02


def events(bars: pd.DataFrame) -> pd.DataFrame:
    c = bars["close"]
    oi = bars["oi"]
    oi_chg = (oi / oi.shift(1440) - 1).shift(60)
    ret_setup = (c / c.shift(1440) - 1).shift(60)
    ret1h = c / c.shift(60) - 1
    setup = (oi_chg >= OI_UP) & (ret_setup.abs() < FLAT)
    hit = setup & (ret1h.abs() >= BREAK)
    d = np.sign(ret1h[hit]).astype(int)
    return pd.DataFrame({"direction": d}, index=d.index)
