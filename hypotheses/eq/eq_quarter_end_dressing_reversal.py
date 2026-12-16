r"""Quarter-end window dressing reverses (Lakonishok et al. 1991, Ng & Wang 2004): fund managers buy the quarter's
winners and dump its losers in the last days before the quarter-end holdings report, then stop. At the close
of the last trading day of each calendar quarter, the top quintile of quarter-to-date return (stocks only, no ETFs)
is marked -1 and the bottom quintile +1; entry at the close of the new quarter's first day (the earliest causal
fill), held 5 days. Counterparty: window-dressing managers whose quarter-end trades
are calendar-forced and price-insensitive.

Equity event hypothesis (moomoo domain, KIND = "event").
"""
import numpy as np
import pandas as pd

from botterter.equity import features as F

NAME = "eq_quarter_end_dressing_reversal"
KIND = "event"
HORIZONS = [1, 5, 21]
EXECUTION = "close"
EXIT = None
CONFIRM = {"horizon_days": 5, "side": "follow"}
MECHANISM = {
    "counterparty": 'fund managers who window-dress holdings reports at quarter end (buy winners, sell losers) regardless of price',
    "why_they_lose": 'their demand is set by the reporting calendar; prices of winners are pushed up / losers down into the quarter end and revert once the flow stops',
    "why_not_arbitraged": 'four events a year, a short window and modest size; few desks run it; in large caps the effect is diluted',
    "cost_budget_bps": 'one round trip ~30 bps per position per quarter + borrow on the short winners ~1 bps',
    "kill_rule": 'stop if 8 quarters of paper events have net 5-day follow return <= 0',
}


def events(md) -> pd.DataFrame:
    idx = md.index
    q = idx.year * 10 + (idx.month - 1) // 3
    nxt = idx + pd.offsets.BDay(1)                          # next weekday (holidays ignored: a quarter whose last
    qn = nxt.year * 10 + (nxt.month - 1) // 3               # weekday is a holiday is skipped; uses only the date)
    dec = pd.Series(q != qn, index=idx)                     # last trading day of the quarter
    stocks = [c for c in md.symbols if c not in F.ETFS]
    c = md.close[stocks]
    prev_end = c.where(dec, axis=0).shift(1).ffill()        # close of the previous quarter's last day
    qtd = c / prev_end - 1
    out = pd.DataFrame(0.0, index=idx, columns=md.symbols)
    for t in idx[dec.to_numpy()]:
        row = qtd.loc[t].dropna()
        if len(row) < 50:
            continue
        k = int(len(row) * 0.2)
        o = row.sort_values()
        out.loc[t, o.index[:k]] = 1.0
        out.loc[t, o.index[-k:]] = -1.0
    return out
