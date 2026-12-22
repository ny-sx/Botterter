r"""Short-term momentum among high-turnover stocks (Medhat & Schmeling 2022, "Short-term momentum"). Last month's return
reverses in stocks with little trading but CONTINUES in stocks with high share turnover, and the paper finds the
continuation among large, liquid stocks. Within the third of stocks with the highest 21-day dollar volume / market cap,
rank by the last 21-day return: top fifth long, bottom fifth short, 21 days.

Who pays: investors who underestimate how much information is in prices moved by heavy disagreement trading, and stay
with their own signal. The earlier 1-month tests here (eq_sector_resid21_reversal, eq_peer_momentum) were not split by
turnover. Thresholds fixed before any return was read (run eq-20261222-010107). Survivorship works against the short leg
(high-turnover losers in today's list recovered).
"""
import numpy as np
import pandas as pd

NAME = "eq_turnover_st_momentum"
KIND = "cross"
HORIZONS = [5, 21]
EXECUTION = "close"
EXIT = None
QUANTILE = 0.2
BOOK = "long_short"
CONFIRM = {"horizon_days": 21, "side": "follow"}
MECHANISM = {
    "counterparty": "traders who hold on to their own view and underweight what others' heavy trading reveals",
    "why_they_lose": "they underreact to the information in prices set on high turnover, so the month's move continues",
    "why_not_arbitraged": "the plain 1-month signal looks like reversal, high monthly turnover, and crash risk of the "
                          "short leg in rebounds",
    "cost_budget_bps": "monthly rebalance with nearly full turnover: ~30 bps per month on the book",
    "kill_rule": "stop if the 21-day net return is <= 0 over 24 months on paper",
}


def scores(md) -> pd.DataFrame:
    from botterter.equity.features import ETFS
    turn = md.dollar_volume.rolling(21, min_periods=15).mean() / md.market_cap()
    turn = turn.drop(columns=[c for c in turn.columns if c in ETFS])
    hi = turn.rank(axis=1, pct=True) >= 2.0 / 3.0
    r21 = md.close / md.close.shift(21) - 1
    return r21[turn.columns].where(hi)
