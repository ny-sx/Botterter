"""Return seasonality by weekday (cross; Heston & Sadka 2008, Keloharju, Linnainmaa & Nyberg 2016). Score at the
close of day t = mean of the coin's market-demeaned daily return on the same weekday as day t+1 over the last 8
weeks. Long coins that have tended to rise on tomorrow's weekday, short those that tended to fall.
Mechanism: recurring, calendar-bound flows that are coin specific: weekly treasury / payroll conversions of
projects, weekly token emissions or reward claims (staking epochs, weekly buy-backs and burns, launchpool
distribution days), regional retail activity on particular days. Such flows push the same coins on the same
weekday, and the traders who must execute on schedule pay the move.
Who loses: scheduled sellers / buyers (emissions, buy-backs, treasury ops) who trade on a fixed weekday.
Fixed before exploring: 8 weeks, daily bars, 1-day hold, >= $5M volume. Expected weak (costs every day).
"""
import numpy as np
import pandas as pd

NAME = "xs_weekday_seasonality"
KIND = "cross"
FAMILY = "other"
BAR_MINUTES = 1440
HORIZONS = [1440]
QUANTILE = 0.2
WEIGHTING = "inv_vol"
MIN_COINS = 15
WARMUP_DAYS = 60
CONFIRM = {"horizon": 1440, "side": "follow"}   # follow = long coins with a positive same-weekday history
MECHANISM = {
    "counterparty": "scheduled traders on a fixed weekday: token emissions / reward claims, buy-backs, treasury conversions",
    "why_they_lose": "they must execute on schedule regardless of price, so their flow moves the same coin on the same day",
    "why_not_arbitraged": "coin-specific, small flows, noisy to detect; daily turnover costs deter large funds",
    "cost_budget_bps": "near full daily turnover (~1.5) x ~10 bps = ~15 bps per day; needs > 20 bps gross per day",
    "kill_rule": "mean net <= 0 over 60 forward days",
}


def scores(panel: dict[str, pd.DataFrame]) -> pd.DataFrame:
    close = panel["close"]
    r = np.log(close / close.shift(1))
    r = r.sub(r.mean(axis=1), axis=0)
    # day t+1 has the weekday of days t+1-7k = t-(7k-1): return of the bar shifted by 7k-1
    same = sum(r.shift(7 * k - 1) for k in range(1, 9)) / 8.0
    qv_day = panel["quote_volume"].rolling(7, min_periods=3).mean()
    age = panel["age_days"]
    old = (age >= 30) | age.isna() & close.notna().rolling(30).sum().ge(30)
    return same.where((qv_day >= 5e6) & old)
