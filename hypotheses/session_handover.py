"""Session handover (S1 intraday seasonality, new angle). A coin that moved >= 4 % vs BTC during the US session
(13:00-21:00 UTC) is handed to the thinner Asian session. US-session moves are driven by the most active
(momentum/news) traders; overnight liquidity providers lean against them and part of the move reverts. Decide at
the 20:59 bar close, once per day. Who loses: US-session chasers who hold into the illiquid hours. Differs from
weekend_fade (days of week) and daily_close_chase (UTC day breakout, follow). Expected: fade over 4-12 h."""
import numpy as np
import pandas as pd

NAME = "session_handover"
FAMILY = "other"
HORIZONS = [240, 720, 1440]
REFRACTORY_MINUTES = 1200
WARMUP_DAYS = 1
CONFIRM = None

S = 480
MOVE = 0.04


def events(bars: pd.DataFrame) -> pd.DataFrame:
    r = (bars["close"] / bars["close"].shift(S)) - (bars["btc_close"] / bars["btc_close"].shift(S))
    idx = bars.index
    at = (idx.hour == 20) & (idx.minute == 59)
    hit = at & (r.abs() >= MOVE).to_numpy()
    return pd.DataFrame({"direction": np.sign(r[hit])}, index=idx[hit])
