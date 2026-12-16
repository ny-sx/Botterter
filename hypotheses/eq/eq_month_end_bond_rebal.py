r"""Month-end pension rebalancing (E2; Harvey, Mazzoleni & Melone 2025): balanced funds and pensions with fixed
stock / bond weights rebalance in the last days of the month. When stocks beat bonds by a lot during the month they
sell stocks and buy bonds, and vice versa. Event on the bond ETFs (TLT, IEF, LQD, AGG, BND) four business days before
the month end: +1 (bonds should beat the stock universe until early next month) when SPY's month-to-date return minus
TLT's is > +2 %, -1 when it is < -2 %. The screen measures each bond ETF against the equal-weighted stock universe,
which is exactly the stock-vs-bond spread the rebalancing trades. No survivorship (ETFs). Business days are counted
with the US federal holiday calendar (a fixed schedule known in advance, no look-ahead into prices).
"""
import numpy as np
import pandas as pd

NAME = "eq_month_end_bond_rebal"
KIND = "event"
HORIZONS = [5]
EXECUTION = "close"
EXIT = None
CONFIRM = {"horizon_days": 5, "side": "follow"}
BONDS = ("US.TLT", "US.IEF", "US.LQD", "US.AGG", "US.BND")
MECHANISM = {
    "counterparty": "pension funds, target-date and balanced funds rebalancing to fixed stock / bond weights at the "
                    "month end",
    "why_they_lose": "rule-based, calendar-dated, price-insensitive flows: they sell what outperformed into the "
                     "month end and buy it back later",
    "why_not_arbitraged": "the dollar flow is huge relative to arbitrage capital on the stock-bond spread; the "
                          "size depends on the month's drift, so it is noisy month to month",
    "cost_budget_bps": "one round trip ~28 bps per ETF event (tier-1 spread), plus borrow when short a bond ETF",
    "kill_rule": "5 d net < 0 over 24 months of events, or confirm fails",
}


def _days_left(idx: pd.DatetimeIndex) -> np.ndarray:
    from pandas.tseries.holiday import USFederalHolidayCalendar
    hol = USFederalHolidayCalendar().holidays(idx.min() - pd.Timedelta(days=40), idx.max() + pd.Timedelta(days=40))
    hol = np.array(hol.values.astype("datetime64[D]"))
    d = np.array(idx.values.astype("datetime64[D]"))
    me = np.array((idx + pd.offsets.MonthEnd(0)).values.astype("datetime64[D]")) + 1
    return np.busday_count(d + 1, me, holidays=hol)        # business days after t until the month end


def events(md):
    out = pd.DataFrame(0.0, index=md.index, columns=md.symbols)
    left = pd.Series(_days_left(md.index), index=md.index)
    c = md.close
    month = md.index.to_period("M")
    first = pd.Series(md.index, index=md.index).groupby(month).transform("min")
    prev_close = c.shift(1)
    # month-to-date return: close of t over the close before the month's first day
    start_px = prev_close.groupby(month).transform("first")
    mtd = c / start_px - 1
    spread = mtd["US.SPY"] - mtd["US.TLT"]
    day = (left == 4)
    sig = pd.Series(0.0, index=md.index)
    sig[day & (spread > 0.02)] = 1.0
    sig[day & (spread < -0.02)] = -1.0
    for b in BONDS:
        if b in out.columns:
            out[b] = sig
    return out
