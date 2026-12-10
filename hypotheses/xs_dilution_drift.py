r"""Supply dilution drift (cross): rank coins by their 90-day return skipping the last 7 days; long the top 20 %,
short the bottom 20 %, hold 7 days.

Mechanism (new; the equity "net issuance" anomaly, Pontiff-Woodgate / Daniel-Titman, in token form). Crypto supply
is not fixed: emissions, linear team / investor vesting and ecosystem grants inflate the float by 2-10 % a month for
many alts. A coin under heavy, continuing dilution shows up as a long, steady underperformer over a quarter, and the
supply keeps arriving next week, so the drift persists. Coins without dilution pressure (fixed supply, buybacks, real
demand) are the long-horizon winners. Who loses: holders who treat a 90-day loser as "cheap" and buy the dip while
the unlock schedule keeps selling into them. We cannot see token supply locally, so the 90-day relative return is the
proxy; the last 7 days are skipped so the 1-7 day reversal (`xs_reversal_3d`) does not contaminate it.
Differs from the sweep's mom_28d / mom_28d_skip7 (t 1.2-1.6, monthly horizon) by the quarterly window that matches
vesting schedules (monthly tranches add up over a quarter).

Pre-registered before exploring: follow @7d, equal weight, coins with >= $5M daily volume and >= 100 days of history.
"""
import numpy as np
import pandas as pd

NAME = "xs_dilution_drift"
KIND = "cross"
FAMILY = "other"
BAR_MINUTES = 60
HORIZONS = [4320, 10080]
QUANTILE = 0.2
WEIGHTING = "equal"
MIN_COINS = 15
WARMUP_DAYS = 100
CONFIRM = {"horizon": 10080, "side": "follow"}   # follow = long 90d winners, short 90d losers (diluting coins)
MECHANISM = {
    "counterparty": "dip buyers of long-run losers who ignore the vesting / emission schedule that keeps selling",
    "why_they_lose": "continuous dated supply (monthly unlocks, emissions) outlasts their demand; the drift persists",
    "why_not_arbitraged": "unlock data is fragmented and costly; shorting many small alts for weeks has squeeze and "
                          "funding risk; capacity small for funds",
    "cost_budget_bps": "slow signal, turnover ~0.3-0.5 per week x ~10-15 bps; needs > 20 bps gross per week",
    "kill_rule": "mean net <= 0 over 20 forward weeks, or Binance 3-year history negative at the gate",
}
D = 24


def scores(panel: dict[str, pd.DataFrame]) -> pd.DataFrame:
    close = panel["close"]
    r = np.log(close.shift(7 * D) / close.shift(97 * D))
    qv_day = panel["quote_volume"].rolling(7 * D, min_periods=3 * D).mean() * D
    hist = close.notna().rolling(100 * D, min_periods=1).sum() >= 100 * D
    return r.where((qv_day >= 5e6) & hist)
