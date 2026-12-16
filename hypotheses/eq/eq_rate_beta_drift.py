r"""Slow diffusion of rate news (Hong, Torous & Valkanov 2007: industries lead the market; Cohen & Frazzini style
gradual information flow): each stock's sensitivity to long bonds (slope of its daily return on TLT's, controlling for
SPY, trailing 252 days) times TLT's return over the last 21 days predicts the stock's next-month return relative to
other stocks of similar liquidity. A large move in rates is priced at once in the rate-heavy names everyone watches
(banks, utilities, REITs), but more slowly in stocks whose rate exposure is less obvious. Survivorship: none
specific (the score is the product of an exposure and a recent macro move, not a past level).
"""
import numpy as np
import pandas as pd

NAME = "eq_rate_beta_drift"
KIND = "cross"
HORIZONS = [5, 21]
EXECUTION = "close"
EXIT = None
QUANTILE = 0.2
BOOK = "long_short"
CONFIRM = {"horizon_days": 21, "side": "follow"}
MECHANISM = {
    "counterparty": "stock investors who do not map a bond-market move into the stocks whose rate exposure is "
                    "not obvious (attention limits across asset classes)",
    "why_they_lose": "rate information reaches less obvious rate-sensitive stocks over weeks",
    "why_not_arbitraged": "cross-asset exposure needs a regression per stock; the effect is a timing bet that is "
                          "absent in quiet bond months",
    "cost_budget_bps": "monthly rebalance; the TLT move changes sign often, so turnover can be ~60-100 % one side "
                       "-> up to ~29 bps per month",
    "kill_rule": "21 d net < 0 over a rolling 24 months, or confirm fails",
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
    m, b = r["US.SPY"], r["US.TLT"]
    # partial slope on TLT controlling for SPY: regress TLT on SPY, use the TLT residual as the regressor
    bm = b.rolling(252, min_periods=200).cov(m) / m.rolling(252, min_periods=200).var()
    bres = b - bm * m
    beta_r = r.rolling(252, min_periods=200).cov(bres).div(bres.rolling(252, min_periods=200).var(), axis=0)
    tlt21 = md.close["US.TLT"] / md.close["US.TLT"].shift(21) - 1
    s = beta_r.mul(tlt21, axis=0)
    ldv = np.log(md.dollar_volume_median(20))
    out = _bucket_neutral(s, [ldv])
    return out.drop(columns=[c for c in out.columns if c in ETFS])
