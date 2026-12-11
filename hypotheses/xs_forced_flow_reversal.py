r"""Forced-flow reversal vs peers: a coin's move made while its open interest shrinks (liquidations, short covering,
stop-outs) overshoots the other coins and gives it back over the next hours.

Score (hourly panel, decided at the close of hour t): the coin's 4h log return minus the cross-coin median 4h
return (its move vs peers), multiplied by how much of the move was position CLOSING: w = clip(-(4h change of OI in
coins) / 5 %, 0, 1), and negated. Moves made on rising OI get score 0 (not this mechanism). Follow = long coins
that were pushed down by closing flow vs peers (long liquidations), short coins pushed up by it (short squeezes).
Extreme deciles (QUANTILE 0.1), inverse-volatility legs, dollar neutral, so the alt basket's own move cancels.

POST HOC, stated: this file was written on 2026-12-12 after re-exploring two old event files with the screen's new
"excess vs market" column (added 2026-12-11): `liq_overshoot` (15m >= 3 % with OI -3 %, fade) showed excess vs
same-age coins +75 bps @4h (t 7.3, 259 batches) while its BTC-hedged t_day was 2.3, and `squeeze_exhaustion` (4h
>= 5 % vs BTC with OI -5 %, fade) excess +139 / +134 / +146 bps @4h / 12h / 1d (t 4.5 / 3.8 / 3.0) with a BTC-hedged
t_day of -0.3. The BTC hedge hid the effect: these events cluster on days when the whole alt basket keeps moving the
same way vs BTC. A cross book is the honest way to screen the peer-relative effect under the queue rule. The
thresholds (4h window, 5 % OI scale, decile legs) come from the existing `squeeze_exhaustion` file, not from a
search; the 12h horizon is pre-registered as the compromise between the decay (strongest at 4h) and the turnover
cost of rebalancing every 4h.

Who loses: the forced side (liquidated longs, squeezed shorts, stop orders) trades price-insensitively and pushes
the coin away from its peers; the liquidity providers who absorb it are paid by the reversal. Coin OI data starts
in 2024-12 (Binance metrics): one explore year.
"""
import numpy as np
import pandas as pd

NAME = "xs_forced_flow_reversal"
KIND = "cross"
FAMILY = "funding_oi"
BAR_MINUTES = 60
HORIZONS = [240, 720, 1440]
QUANTILE = 0.1
WEIGHTING = "inv_vol"
MIN_COINS = 10
WARMUP_DAYS = 30
CONFIRM = {"horizon": 720, "side": "follow"}   # follow = long high score = long coins pushed down by closing flow
MECHANISM = {
    "counterparty": "forced, price-insensitive closers: liquidated longs, squeezed shorts and stop orders whose "
                    "closing flow pushes one coin away from its peers within hours",
    "why_they_lose": "they must trade now regardless of price; the move they cause is temporary pressure, not news, "
                     "so it reverts relative to the other coins once the closing is done",
    "why_not_arbitraged": "providing liquidity into a cascade is risky (it may be news), margin-intensive at the "
                          "worst moment, and the effect is hidden under the alt basket's own momentum vs BTC; "
                          "small coins limit size",
    "cost_budget_bps": "decile legs turn over most of the book every 12h: turnover ~1.5 x ~12 bps = ~18 bps per "
                       "period; needs > 40 bps gross per 12h period",
    "kill_rule": "confirm-year mean net per period <= 0, or 60 forward periods with mean net <= 0",
}
H = 4


def scores(panel: dict[str, pd.DataFrame]) -> pd.DataFrame:
    close = panel["close"]
    r = np.log(close / close.shift(H))
    rel = r.sub(r.median(axis=1), axis=0)
    oi_coins = panel["oi_usd"] / close
    doi = oi_coins / oi_coins.shift(H) - 1
    w = (-doi / 0.05).clip(lower=0, upper=1)
    liquid = panel["quote_volume"].rolling(7 * 24, min_periods=3 * 24).mean() * 24 >= 20e6
    s = (-rel * w).where(liquid & doi.notna())
    if "BTC" in s:
        s["BTC"] = np.nan
    return s
