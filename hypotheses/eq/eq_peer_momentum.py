r"""Connected-firm momentum (Cohen & Frazzini 2008, Lee, Sun, Wang & Zhang 2019 "technological links", Ali & Hirshleifer
2020): news about economically linked firms reaches a stock's price slowly. Peers here = the 10 stocks whose daily
returns correlated most with it over the trailing 126 days (recomputed monthly, features.peer_mean). Score = the
peers' mean 21-day return minus the stock's own 21-day return: long stocks whose peers rose while they did not yet,
short those whose peers fell while they held up. Weekly rebalance of a slow signal.
Who pays: investors with limited attention who price each name on its own news; the lagged reaction to peers' news
is the counterparty's delay.

Equity cross hypothesis (moomoo domain, KIND = "cross").
"""
import numpy as np
import pandas as pd

from botterter.equity import features as F

NAME = "eq_peer_momentum"
KIND = "cross"
HORIZONS = [5, 21]
EXECUTION = "close"
EXIT = None
QUANTILE = 0.2
BOOK = "long_short"
CONFIRM = {"horizon_days": 5, "side": "follow"}
MECHANISM = {
    "counterparty": 'attention-limited investors who update a stock on its own news but not on its linked peers',
    "why_they_lose": 'they sell / ignore the laggard of a group whose fundamentals moved together; the gap closes when the stock catches up',
    "why_not_arbitraged": 'linkages are noisy and change; the effect is a few bps per week with sector risk; large funds trade it slowly',
    "cost_budget_bps": 'weekly rebalance of a 21-day signal: ~30 % one-side turnover per week ~ 10 bps per week + borrow',
    "kill_rule": 'stop if 26 weeks of paper / live trading net <= 0',
}


def scores(md) -> pd.DataFrame:
    f = F.build(md, ["peer_mom_21", "ret_21"])
    s = (f["peer_mom_21"] - f["ret_21"]).reindex(columns=md.symbols)
    s.loc[:, [c for c in md.symbols if c in F.ETFS]] = np.nan
    return s
