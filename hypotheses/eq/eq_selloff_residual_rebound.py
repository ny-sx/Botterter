r"""Liquidity provision in market selloffs (E1 + Nagel 2012; forced deleveraging): on a day SPY falls >= 2 %, the
stocks that fell most beyond their beta (bottom 10 % of return - beta x SPY) are pushed by forced, price-insensitive
sellers (margin calls, risk-parity / vol-target deleveraging, ETF redemptions that sell the most liquid names), and
the ones that held up best (top 10 %) were the defensive hiding place. Expect the losers to beat the universe and
the defensive names to lag over the next week: +1 bottom decile, -1 top decile. Only stress days, so few, larger
moves than the everyday reversal that costs ate.
"""
import numpy as np
import pandas as pd

NAME = "eq_selloff_residual_rebound"
KIND = "event"
HORIZONS = [1, 5, 21]
EXECUTION = "close"
EXIT = None
CONFIRM = {"horizon_days": 5, "side": "follow"}
MECHANISM = {
    "counterparty": "forced sellers on market stress days (margin calls, volatility-target and risk-parity funds "
                    "deleveraging, redemptions) and flight-to-safety buyers of defensive names",
    "why_they_lose": "they demand immediacy when liquidity providers are scarce: the non-fundamental part of the "
                     "residual move reverts once the stress passes",
    "why_not_arbitraged": "liquidity providers' capital is constrained exactly on those days (Nagel 2012); "
                          "buying the worst names in a crash is risky",
    "cost_budget_bps": "one round trip ~29 bps per event (+ borrow on the short side)",
    "kill_rule": "5 d net < 0 over 24 months of stress days, or confirm fails",
}


def events(md):
    from botterter.equity.features import ETFS
    r = md.returns()
    m = r["US.SPY"]
    beta = r.rolling(252, min_periods=200).cov(m).div(m.rolling(252, min_periods=200).var(), axis=0).shift(1)
    res = (r - beta.mul(m, axis=0)).drop(columns=[c for c in r.columns if c in ETFS])
    pct = res.rank(axis=1, pct=True)
    stress = (m <= -0.02)
    ev = pd.DataFrame(0.0, index=r.index, columns=r.columns)
    lo = (pct <= 0.1).mul(stress, axis=0)
    hi = (pct >= 0.9).mul(stress, axis=0)
    ev.loc[:, res.columns] = lo.astype(float) - hi.astype(float)
    return ev
