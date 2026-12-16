r"""52-week-high anchoring (George & Hwang 2004): traders use the 52-week high as a reference point; they sell into
strength near it and are slow to bid a stock through it, so good news is under-reflected for stocks near their high
and bad news for stocks far below it. Score = close / 252-day high (stocks only). Long the top quintile (nearest the
high), short the bottom, weekly rebalance (the score changes slowly). Survivorship note: in today's 250 names, a stock
that was far below its high in the past and is still large today must have recovered, which favours the SHORT leg:
the screen is conservative against this hypothesis.

Equity cross hypothesis (moomoo domain, KIND = "cross").
"""
import numpy as np
import pandas as pd

from botterter.equity import features as F

NAME = "eq_52w_high_anchor"
KIND = "cross"
HORIZONS = [5, 21]
EXECUTION = "close"
EXIT = None
QUANTILE = 0.2
BOOK = "long_short"
CONFIRM = {"horizon_days": 5, "side": "follow"}
MECHANISM = {
    "counterparty": 'anchored traders who take profits near the 52-week high and hold losers far below it (disposition effect)',
    "why_they_lose": 'their reference-point selling delays the price response to good news near the high; their reluctance to realise losses delays bad news far below',
    "why_not_arbitraged": 'momentum-like crash risk in rebounds; the premium is modest and long-short in large caps needs borrow',
    "cost_budget_bps": 'weekly rebalance of a slow signal: ~15-20 % one-side turnover per week ~ 6 bps per week + borrow',
    "kill_rule": 'stop if 26 weeks of paper / live trading net <= 0',
}


def scores(md) -> pd.DataFrame:
    s = F.build(md, ["near_high_252"])["near_high_252"].reindex(columns=md.symbols)
    s.loc[:, [c for c in md.symbols if c in F.ETFS]] = np.nan
    return s
