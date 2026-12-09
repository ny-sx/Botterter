r"""<One paragraph: which coins you rank high / low, why the high ones should beat the low ones over the horizon,
and WHO IS ON THE OTHER SIDE (why the spread exists and is not arbitraged away).>

Cross-sectional hypothesis (KIND = "cross"): at every rebalance the engine ranks all coins by scores(), goes long
the top QUANTILE and short the bottom QUANTILE (0.5 gross per leg, dollar neutral), holds for the horizon and pays
Hyperliquid taker costs on the turnover and funding (Binance rates) on the positions. Copy to hypotheses/<name>.py (NAME = file name), then:
  .venv\Scripts\botterter.exe screen hypotheses/<name>.py            explore (repeatable, logged)
  .venv\Scripts\botterter.exe screen hypotheses/<name>.py --confirm  ONCE per file version, hidden newest year
Same rules as event hypotheses: decide CONFIRM from the exploration before confirming; every confirmation raises
the bar for all later ones. A confirmed cross hypothesis is not forward-tracked by the ledger: write it as a
strategy in strategies/ and take it through the gate. Funding is charged at Binance rates (HL rates differ: check them in the gate).
"""
import numpy as np
import pandas as pd

NAME = "_template_cross"
KIND = "cross"
FAMILY = "other"            # funding_oi | wallet | listing_event | lead_lag | other
BAR_MINUTES = 60            # panel resolution: 15 | 60 | 240 | 1440
HORIZONS = [240, 1440, 4320]  # holding periods in minutes: multiples of BAR_MINUTES, <= 10080, at most 6
QUANTILE = 0.2              # long the top 20%, short the bottom 20% of coins with a finite score
WEIGHTING = "equal"         # "equal" | "inv_vol" (equal risk within each leg, trailing 30-day volatility)
MIN_COINS = 10              # no position at a rebalance with fewer scored coins
WARMUP_DAYS = 30            # history scores() needs before the first rebalance
CONFIRM = None              # REQUIRED before the first explore (since 2026-12-09): the ONE test you would confirm,
                            # e.g. {"horizon": 1440, "side": "fade"}  (follow = long high scores, fade = opposite)
MECHANISM = {               # REQUIRED before the first explore (the five questions; one or two sentences each)
    "counterparty": "<who is on the other side>",
    "why_they_lose": "<the constraint, mistake or forced flow that makes them pay>",
    "why_not_arbitraged": "<friction, capital, capacity, risk or attention that keeps it alive>",
    "cost_budget_bps": "<turnover x round-trip cost the edge must beat>",
    "kill_rule": "<when you would stop trading it>",
}


def scores(panel: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """panel: wide frames, index = bar open time (UTC), columns = coins, at BAR_MINUTES resolution:
    open high low close volume quote_volume trades taker_buy_quote_volume   (Binance perp bars)
    oi_usd                                                                 (last 5m open interest, >= 5 min old)
    premium                                                                (premium index, last close of the bar)
    funding_h                                                              (last settled funding rate, per hour)
    age_days                                                               (days since the Binance USD-M listing)
    NaN where a coin did not trade (not listed yet, delisted, gaps).

    Decide at the CLOSE of bar t using rows <= t only (rolling windows and shift(+n) are fine; shift(-n), centred
    windows and full-sample statistics are look-ahead: the engine truncates the panel and refuses if scores change).
    Return a DataFrame of the same shape: higher score = more attractive to buy. NaN = not ranked.
    Cross-sectional operations along a row (rank, demean across coins) are fine: they use the same bar only."""
    close = panel["close"]
    ret_3d = close / close.shift(72) - 1          # 3 days of 1h bars
    liquid = panel["quote_volume"].rolling(24 * 7, min_periods=24 * 3).mean() > 2e6
    return ret_3d.where(liquid)
