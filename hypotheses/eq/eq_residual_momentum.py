r"""Residual momentum (Blitz, Huij & Martens 2011): rank stocks by their 12-1 month return net of the market (daily
return minus beta x SPY, beta from the trailing 252 days), scaled by the residual volatility, within liquidity
thirds. Investors underreact to firm-specific news; total-return momentum mixes this with factor exposure (and
crashes when the market turns), the residual part is the underreaction alone. Survivorship in today's 250 names
favours past losers that recovered, which works AGAINST momentum: a positive result here would be conservative.
"""
import numpy as np
import pandas as pd

NAME = "eq_residual_momentum"
KIND = "cross"
HORIZONS = [5, 21]
EXECUTION = "close"
EXIT = None
QUANTILE = 0.2
BOOK = "long_short"
CONFIRM = {"horizon_days": 21, "side": "follow"}
MECHANISM = {
    "counterparty": "investors who underreact to firm-specific news (anchoring, disposition effect: they sell "
                    "winners early and hold losers)",
    "why_they_lose": "firm-specific information is incorporated over months, so the residual return trends",
    "why_not_arbitraged": "momentum books crash in rebounds; the residual version needs a beta model and a "
                          "long-short book; capacity is used by large quant funds but the effect persisted in studies",
    "cost_budget_bps": "monthly rebalance of a 12-month signal, ~25 % one-side turnover -> ~8 bps per month",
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
    m = r["US.SPY"]
    cov = r.rolling(252, min_periods=200).cov(m)
    beta = cov.div(m.rolling(252, min_periods=200).var(), axis=0)
    res = r - beta.shift(1).mul(m, axis=0)
    s = res.rolling(231, min_periods=200).sum().shift(21) / res.rolling(231, min_periods=200).std().shift(21)
    ldv = np.log(md.dollar_volume_median(20))
    out = _bucket_neutral(s, [ldv])
    return out.drop(columns=[c for c in out.columns if c in ETFS])
