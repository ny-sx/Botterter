r"""Acquirer underperformance after a completed deal (Loughran & Vijh 1997; Moeller, Schlingemann & Stulz 2005):
an 8-K item 2.01 (completion of an acquisition or disposition of assets) marks the close of a deal. Acquirers tend to
overpay (empire building, hubris) and integration problems surface over the following months while investors
anchor on the announced synergies. Event on the first close at or after the 8-K acceptance: -1 for 21 days. Item
2.01 also covers disposals (sellers), which dilutes the signal; survivorship (acquirers in today's list grew)
works against it.
"""
import numpy as np
import pandas as pd

NAME = "eq_8k_acquirer_drift"
KIND = "event"
HORIZONS = [5, 21]
EXECUTION = "close"
EXIT = None
CONFIRM = {"horizon_days": 21, "side": "follow"}
ITEMS = ("2.01",)
SIGN = -1.0
MECHANISM = {
    "counterparty": "holders of acquirers who anchor on announced synergies",
    "why_they_lose": "acquirers overpay on average and integration costs appear slowly after the deal closes",
    "why_not_arbitraged": "deal completion is old news to most; a slow drift on a few events per month, short-side borrow",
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
