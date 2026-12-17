r"""Retail optimism unwound by the earnings release (Aboody, Even-Tov, Lehavy & Trueman 2018 "Overnight returns and
firm-specific investor sentiment"; Berkman et al. 2012): retail investors buy attention-grabbing stocks at the open,
so a stock's sum of overnight (close-to-open) returns over the past month measures firm-specific retail sentiment.
High-sentiment stocks are overpriced going into the release and fall when the release replaces sentiment with
facts; low-sentiment stocks rise.

Event: a stock whose last-year same-quarter reaction day was 247-249 trading days ago (release expected in ~3-5 days;
never the actual future date) and that has not reported in the last 40 days. Its 21-day sum of overnight log returns,
ranked against all stocks that day: top fifth -> -1 (expect it to lag), bottom fifth -> +1. Hold 5 days from the close
of t+1 (covers the release), relative to the equal-weighted universe. Thresholds fixed before this explore.

Equity event hypothesis (moomoo domain, KIND = "event").
"""
import numpy as np
import pandas as pd

from botterter.equity import features as F

NAME = "eq_overnight_sentiment_earnings"
KIND = "event"
HORIZONS = [1, 5, 21]
EXECUTION = "close"
EXIT = None
CONFIRM = {"horizon_days": 5, "side": "follow"}
MECHANISM = {
    "counterparty": "retail investors who buy attention-grabbing stocks at the open (high overnight returns) and "
                    "hold optimistic beliefs into the earnings release",
    "why_they_lose": "sentiment-driven overpricing is corrected when the release delivers hard information",
    "why_not_arbitraged": "short-selling high-sentiment names before a release is risky (jump risk, borrow); the "
                          "correction is concentrated in a few days per quarter per name",
    "cost_budget_bps": "one round trip ~30 bps per event over 5 days, plus borrow ~3 bps on shorts",
    "kill_rule": "stop if 12 months of paper events have net 5-day excess return <= 0",
}
LAG_LO, LAG_HI = 247, 249


def events(md) -> pd.DataFrame:
    on = np.log(md.open / md.close.shift(1))
    sent = on.rolling(21, min_periods=15).sum()
    stocks = [c for c in md.symbols if c not in F.ETFS]
    rk = sent[stocks].rank(axis=1, pct=True).reindex(columns=md.symbols)
    e = md.earnings().reindex(index=md.index, columns=md.symbols).fillna(0) > 0
    due = pd.DataFrame(False, index=md.index, columns=md.symbols)
    for lag in range(LAG_LO, LAG_HI + 1):
        due |= e.shift(lag, fill_value=False)
    dse = md.days_since_earnings().reindex(index=md.index, columns=md.symbols)
    ok = due & (dse >= 40)
    out = pd.DataFrame(0.0, index=md.index, columns=md.symbols)
    out[ok & (rk >= 0.8)] = -1.0
    out[ok & (rk <= 0.2)] = 1.0
    return out
