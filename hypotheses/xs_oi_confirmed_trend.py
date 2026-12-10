r"""OI-confirmed moves continue, position-closing moves revert (cross): score = 3-day return x sign(3-day change in
open interest measured in coins). Long coins that rose on new positions or fell while positions were closed; short
coins that fell on new positions or rose while positions were closed. Hold 3 days.

Mechanism (futures tape reading, a cross-sectional test of what F1 / C4 tested as events). A move made while open
interest grows is new risk being taken by traders who chose to trade it (information, or at least conviction that
keeps the position on); a move made while open interest shrinks is positions being closed — liquidations, stop-outs,
short covering — i.e. price pressure from forced or impatient exits, which is temporary. Who loses: traders who chase
short-covering rallies and liquidation drops as if they were news (they buy / sell into a flow that ends when the
closing is done), and the side that opened against an informed build-up.
Differs from tested ideas: `oi_change_3d` in the factor sweep ranks the OI change alone; `liq_overshoot` /
`squeeze_exhaustion` faded 15m / 4h moves with OI drops on single coins (t 2.3 / 0); `oi_buildup_break` waited for a
break after a flat build-up. Here the sign of the OI change decides whether the 3-day move is followed or faded,
as a dollar-neutral book. Data: oi_usd (Binance metrics) from 2024-12, so about one year of exploration.
Thresholds before looking: 3-day windows for both (one horizon, no tuning), plain sign of the OI change.
"""
import numpy as np
import pandas as pd

NAME = "xs_oi_confirmed_trend"
KIND = "cross"
FAMILY = "funding_oi"
BAR_MINUTES = 60
HORIZONS = [1440, 4320, 10080]
QUANTILE = 0.2
WEIGHTING = "inv_vol"
MIN_COINS = 10
WARMUP_DAYS = 30
CONFIRM = {"horizon": 4320, "side": "follow"}   # follow = long high score (OI-confirmed up / OI-closing down)
MECHANISM = {
    "counterparty": "traders chasing liquidation drops and short-covering rallies as if they were news; the side "
                    "that opens against an informed build-up",
    "why_they_lose": "closing flows are temporary price pressure that stops when the closing is done; new-position "
                     "flows carry conviction / information that keeps pushing",
    "why_not_arbitraged": "OI is noisy at the coin level and needs a futures-data feed; the edge is slow and "
                          "small per coin, so it lives only as a diversified book",
    "cost_budget_bps": "turnover ~1.0-1.5 per 3 d x HL taker ~12 bps = 12-18 bps per period; needs > 30",
    "kill_rule": "confirm-year mean net per period <= 0, or 60 forward periods with mean <= 0",
}
D = 24


def scores(panel: dict[str, pd.DataFrame]) -> pd.DataFrame:
    close = panel["close"]
    oi_coins = panel["oi_usd"] / close
    d_oi = np.log(oi_coins / oi_coins.shift(3 * D))
    r3 = close / close.shift(3 * D) - 1
    liquid = panel["quote_volume"].rolling(7 * D, min_periods=3 * D).mean() * D >= 20e6
    s = (r3 * np.sign(d_oi)).where(liquid & np.isfinite(d_oi) & (d_oi != 0))
    if "BTC" in s:
        s["BTC"] = np.nan
    return s
