r"""Earnings seasonality (E9; Chang, Hartzmark, Solomon & Soltes 2017, "Being surprised by the unsurprising"). Some firms
earn predictably more in one fiscal quarter. Investors extrapolate from the most recent, lower quarters and are
positively surprised when the strong quarter is reported (and the mirror for weak-season quarters). Three rows before
the predicted reaction day, mark +1 when the upcoming quarter's seasonal score is in the top fifth of stocks and -1 in
the bottom fifth; hold 5 days across the release.

Seasonal score: for the same fiscal quarter 1, 2 and 3 years ago, (net income of that quarter - mean of the five quarters
centred on it) / std of the last 14 quarters, averaged. Centring removes growth, so this is not a growth tilt. Only
values already filed are used. eq_habitual_beater_premium tested past announcement RETURNS, not the earnings pattern.
Thresholds fixed before any return was read (run eq-20261222-010107).
"""
import numpy as np
import pandas as pd

NAME = "eq_earnings_seasonality"
KIND = "event"
HORIZONS = [1, 5, 21]
EXECUTION = "close"
EXIT = None
CONFIRM = {"horizon_days": 5, "side": "follow"}
MECHANISM = {
    "counterparty": "investors who form earnings expectations from the most recent quarters",
    "why_they_lose": "they overweight recent quarters and underweight the same quarter of earlier years, so a regular "
                     "seasonal high (low) quarter surprises them",
    "why_not_arbitraged": "single-name jump risk at the release and a small effect per event",
    "cost_budget_bps": "one round trip ~30 bps per event over 5 days, plus ~3 bps borrow on shorts",
    "kill_rule": "stop if 12 months of paper events have net 5-day follow return <= 0",
}

LAG = 249
NQ = 14


def _score(ni: pd.Series, filed: pd.Series) -> pd.Series:
    out = pd.Series(np.nan, index=ni.index)
    vals, last = [], -10**9
    f, v = filed.to_numpy(), ni.to_numpy()
    for i in np.flatnonzero(f > 0):
        if i - last < 30 or not np.isfinite(v[i]):         # amendments / a second filing of the same quarter
            continue
        last = i
        vals.append(v[i])
        if len(vals) < NQ:
            continue
        w = np.array(vals[-NQ:])
        sd = w.std()
        if sd > 0:                                         # w[-1] = last filed quarter; w[-4] = the coming quarter, 1y ago
            out.iloc[i] = np.mean([(w[-k] - w[NQ - k - 2:NQ - k + 3].mean()) / sd for k in (4, 8, 12)])
    return out.ffill(limit=100)


def events(md) -> pd.DataFrame:
    ni = md.fund("net_income_q")
    filed = md.filing_events(forms=("10-Q", "10-K")).reindex(index=md.index, columns=md.symbols).fillna(0)
    s = pd.DataFrame({c: _score(ni[c], filed[c]) for c in md.symbols}, index=md.index)
    rank = s.rank(axis=1, pct=True)
    due = (md.earnings().fillna(0).shift(LAG) > 0) & (md.days_since_earnings() >= 40)
    out = pd.DataFrame(0.0, index=md.index, columns=md.symbols)
    out[due & (rank >= 0.8)] = 1.0
    out[due & (rank <= 0.2)] = -1.0
    return out
