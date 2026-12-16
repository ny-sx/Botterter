r"""Equity issuance (Loughran & Ritter 1995 new-issues puzzle; convertible-arbitrage pressure): an 8-K item 3.02
(unregistered sale of equity securities: private placements, equity issued for acquisitions, conversions) marks a
firm selling its own stock. Managers issue when they think the stock is rich, and investors underreact to the
signal; the stock should lag the universe over the next month. Event on the first close at or after the 8-K
acceptance: -1 for 21 days. Survivorship works against this (issuers in today's list mostly did well), so a
positive result would be conservative.
"""
import numpy as np
import pandas as pd

NAME = "eq_8k_equity_issuance_short"
KIND = "event"
HORIZONS = [5, 21]
EXECUTION = "close"
EXIT = None
CONFIRM = {"horizon_days": 21, "side": "follow"}
ITEMS = ("3.02",)
SIGN = -1.0
MECHANISM = {
    "counterparty": "buyers of newly issued shares and holders who ignore the issuer's market timing",
    "why_they_lose": "managers know more and sell when the stock is rich; the post-issue drift is slow",
    "why_not_arbitraged": "an 8-K item that few watch, short-side borrow, a few events per month",
    "cost_budget_bps": "one round trip ~29 bps plus ~1 bps borrow over 21 days",
    "kill_rule": "21 d net < 0 over 24 months of events, or confirm fails",
}


def events(md):
    from botterter.equity import fundamentals as fundm
    out = pd.DataFrame(0.0, index=md.index, columns=md.symbols)
    f = md._filings
    if f is None or f.empty:
        return out
    cm = fundm.close_ms(md.index)
    m = f["form"].str.startswith("8-K") & f["items"].apply(lambda s: any(i in str(s).split(",") for i in ITEMS))
    for sym, g in f[m].groupby("symbol"):
        if sym not in out.columns:
            continue
        pos = np.searchsorted(cm, np.sort(g["ts"].to_numpy()), side="left")
        pos = np.unique(pos[pos < len(cm)])
        col = out[sym].to_numpy().copy()
        col[pos] = SIGN
        out[sym] = col
    return out
