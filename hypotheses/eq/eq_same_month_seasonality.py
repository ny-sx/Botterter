r"""Return seasonality (Heston & Sadka 2008): rank by the stock's average return over the same 21-trading-day window
in each of the previous 5 years (the window that starts at t+1 - 252 k, k = 1..5, i.e. the coming month a year ago,
two years ago, ...). High historic same-month returns long, low short, rebalanced monthly. Counterparty: recurring,
calendar-dated flows that are price-insensitive (fiscal-year-end window dressing, earnings-season timing, dividend
months, tax-loss selling and its reversal, index events): they repeat every year at the same dates and someone
supplies the liquidity at a predictable price.

Equity cross-sectional hypothesis (moomoo domain, KIND = "cross").
"""
import numpy as np
import pandas as pd

NAME = "eq_same_month_seasonality"
KIND = "cross"
HORIZONS = [1, 5, 21]
EXECUTION = "close"
EXIT = None
QUANTILE = 0.2
BOOK = "long_short"
CONFIRM = {"horizon_days": 21, "side": "follow"}
MECHANISM = {
    "counterparty": 'calendar-driven traders (tax-loss sellers, window dressers, dividend-month and earnings-month flows) who trade at the same dates every year',
    "why_they_lose": 'their trading is set by the calendar, not by price; liquidity providers earn a predictable premium at those dates',
    "why_not_arbitraged": 'the signal is noisy per name (5 observations) and needs a diversified long-short book; low Sharpe deters arbitrage capital',
    "cost_budget_bps": 'monthly rebalance with near-full turnover: ~30 bps round trip per side per month + borrow ~12 bps/month on shorts',
    "kill_rule": 'stop if the 12-month rolling net long-short return is <= 0',
}


def scores(md) -> pd.DataFrame:
    lr = np.log(md.close).diff()
    # return over days (t+1-252k .. t+21-252k] = sum of log returns in that window, known at t for k >= 1
    win = lr.rolling(21, min_periods=15).sum()                   # window ending at row j
    acc = []
    for k in range(1, 6):
        acc.append(win.shift(252 * k - 21))                      # window ending at t + 21 - 252k (<= t for k >= 1)
    s = pd.concat(acc).groupby(level=0).mean()
    cnt = pd.concat([a.notna().astype(float) for a in acc]).groupby(level=0).sum()
    return s.where(cnt >= 3).reindex(md.index)
