r"""Revenue growth acceleration: rank stocks by the change in their latest quarter's year-over-year revenue growth
versus the growth one quarter (63 trading days) earlier, within thirds of the growth level and of liquidity. Investors
extrapolate the growth RATE they know and update slowly when it turns (anchoring on the trend); an accelerating grower
beats a decelerating one with the same growth level over the following month. Ranking inside growth-level thirds
removes the survivorship tilt towards past high growers (they are in today's list because they kept growing).
"""
import numpy as np
import pandas as pd

NAME = "eq_rev_acceleration"
KIND = "cross"
HORIZONS = [5, 21]
EXECUTION = "close"
EXIT = None
QUANTILE = 0.2
BOOK = "long_short"
CONFIRM = {"horizon_days": 21, "side": "follow"}
MECHANISM = {
    "counterparty": "investors and analysts who extrapolate the past growth trend and revise slowly when the "
                    "quarterly growth rate turns",
    "why_they_lose": "anchoring on the known growth rate: a turn in growth is priced over weeks, not on the filing day",
    "why_not_arbitraged": "needs point-in-time quarterly fundamentals and a long-short book; the signal changes only "
                          "after filings, so it is slow and small per month",
    "cost_budget_bps": "signal changes quarterly, ~30 % one-side monthly turnover -> ~9 bps per month",
    "kill_rule": "21 d net < 0 over a rolling 24 months on paper, or confirm fails",
}

def _bucket_neutral(score, keys, n=3):
    """score percentile within the n x n buckets of keys, minus 0.5 (NaN where any input is NaN)."""
    code = pd.DataFrame(0.0, index=score.index, columns=score.columns)
    ok = score.notna()
    for k in keys:
        q = k.rank(axis=1, pct=True)
        code = code * n + np.ceil(q * n).clip(1, n)
        ok &= k.notna()
    out = pd.DataFrame(np.nan, index=score.index, columns=score.columns)
    s = score.where(ok)
    for c in np.unique(code.where(ok).stack().dropna().to_numpy()):
        m = (code == c) & ok
        out = out.where(~m, s.where(m).rank(axis=1, pct=True) - 0.5)
    return out


def scores(md):
    q = md.fund("revenue_q")
    d = md.fund("revenue_q_yoy")
    base = (q - d).where(lambda x: x > 0)
    g = d / base
    acc = g - g.shift(63)
    ldv = np.log(md.dollar_volume_median(20))
    return _bucket_neutral(acc, [g, ldv])
