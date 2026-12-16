r"""Intra-industry earnings information transfer (Foster 1981, Thomas & Zhang 2008): the market under-reacts to what
early reporters' earnings imply for peers that have not reported yet. Peers = each stock's 10 most correlated stocks
(trailing 126 days, features). Event at the close of t for a stock that has not reported for >= 30 trading days
(it is still to report this season): if at least 3 of its peers had an earnings reaction day in the last 5 trading
days and their mean reaction-day return in excess of SPY is >= +4 %, +1 (expect the stock to drift up); <= -4 %,
-1. Follow from the close of t+1, 5 days, relative to the universe.

POST HOC VARIANT (written after eq_peer_earnings_readthrough explored gross +23 bps / net -9.6 bps at 5 d on
2026-12-16): same mechanism, only larger peer news (>= 4 %, >= 3 peers), because the transfer should scale with the
peers' surprise while the cost per trade is fixed. Thresholds set before this file's first explore; the v1 result
motivated it, so only a confirmation on the hidden year counts as evidence.

Equity event hypothesis (moomoo domain, KIND = "event").
"""
import numpy as np
import pandas as pd

from botterter.equity import features as F

NAME = "eq_peer_earnings_readthrough_big"
KIND = "event"
HORIZONS = [1, 5, 21]
EXECUTION = "close"
EXIT = None
CONFIRM = {"horizon_days": 5, "side": "follow"}
MECHANISM = {
    "counterparty": 'investors who price a not-yet-reported stock on its own calendar and ignore peers\' releases (limited attention)',
    "why_they_lose": 'peer reactions carry shared demand / cost news; the laggard reprices later, mostly at its own release',
    "why_not_arbitraged": 'linkage is noisy, each event is small, and trading before the stock\'s own release carries event risk',
    "cost_budget_bps": 'one round trip ~28-30 bps per event over 5 days (+ borrow on shorts)',
    "kill_rule": 'stop if 12 months of paper events have net 5-day excess return <= 0',
}


def events(md) -> pd.DataFrame:
    ctx = F.Ctx(md)
    r = md.returns()
    spy = r["US.SPY"]
    e = md.earnings().reindex(index=r.index, columns=r.columns).fillna(0.0)
    react = r.sub(spy, axis=0).where(e > 0)
    last5 = react.rolling(5, min_periods=1).mean()           # each stock's own reaction in the last 5 days, NaN if none
    has5 = last5.notna().astype(float)
    peer_mean = ctx.peer_mean(last5, "react5")
    peer_cnt = ctx.peer_mean(has5, "has5") * F.PEERS
    dse = md.days_since_earnings().reindex(index=r.index, columns=r.columns)
    ok = (dse >= 30) & (peer_cnt >= 3 - 1e-9)
    out = pd.DataFrame(0.0, index=r.index, columns=r.columns)
    out[ok & (peer_mean >= 0.04)] = 1.0
    out[ok & (peer_mean <= -0.04)] = -1.0
    out.loc[:, [c for c in r.columns if c in F.ETFS]] = 0.0
    return out
