r"""Lottery demand within volatility buckets (Bali, Cakici & Whitelaw 2011 MAX effect, neutralised): inside each
third of 63-day volatility and of liquidity, short the names whose largest daily gain of the last 21 days is biggest
and buy those with the smallest. Retail investors overpay for lottery-like right tails; shorting them is costly and
risky, so the overpricing persists for about a month. Plain MAX sorts are dominated by volatility, and in today's
survivor list high-volatility names did well (they grew into the list), so the raw MAX effect is biased against
us; ranking MAX relative to its own volatility bucket removes that level bias and keeps the skewness part.
"""
import numpy as np
import pandas as pd

NAME = "eq_lottery_skew_neutral"
KIND = "cross"
HORIZONS = [5, 21]
EXECUTION = "close"
EXIT = None
QUANTILE = 0.2
BOOK = "long_short"
CONFIRM = {"horizon_days": 21, "side": "follow"}
MECHANISM = {
    "counterparty": "retail buyers of lottery-like stocks after a large one-day spike (call-option-like payoff)",
    "why_they_lose": "skewness preference: they pay a premium for the right tail, so high-MAX names earn less the "
                     "next month than names with the same volatility but no spike",
    "why_not_arbitraged": "shorting spiking names is risky (squeezes) and costly; the spread is a few tens of bps "
                          "per month per name",
    "cost_budget_bps": "monthly rebalance, MAX changes fast (~60 % one-side turnover) -> ~18 bps per month",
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
    from botterter.equity.features import ETFS
    r = md.returns()
    mx = r.rolling(21, min_periods=18).max()
    vol = r.rolling(63, min_periods=50).std()
    ldv = np.log(md.dollar_volume_median(20))
    out = _bucket_neutral(-mx, [vol, ldv])
    return out.drop(columns=[c for c in out.columns if c in ETFS])
