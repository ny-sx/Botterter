r"""Frog in the pan (Da, Gurun & Warachka 2014), momentum-neutral: inside each third of 12-1 month momentum (and of
liquidity), go long the names whose past-year move came as many small same-direction days (continuous information)
and short the names whose move came in a few jumps (discrete information). Investors underreact to information that
arrives gradually (limited attention: a string of small moves does not make headlines), so continuous winners keep
rising and continuous losers keep falling, while jump-driven moves are already priced. Ranking WITHIN momentum and
liquidity thirds keeps both legs at the same past return and size, so the survivorship drift of today's 250 names
(past losers and small names that recovered) cancels between the legs.

Score = sign(mom_12_1) x (share of up days - share of down days over days 252..21) = -ID, rank-demeaned within
3 x 3 buckets of mom_12_1 and log dollar volume. High = continuous winner / jumpy loser.
"""
import numpy as np
import pandas as pd

NAME = "eq_frog_in_pan_ls"
KIND = "cross"
HORIZONS = [5, 21]
EXECUTION = "close"
EXIT = None
QUANTILE = 0.2
BOOK = "long_short"
CONFIRM = {"horizon_days": 21, "side": "follow"}
MECHANISM = {
    "counterparty": "investors with limited attention who react to salient jumps but not to a slow string of small "
                    "moves; they hold continuous losers too long and buy continuous winners too late",
    "why_they_lose": "gradual information is underweighted (Da-Gurun-Warachka): prices keep drifting in the "
                     "direction of the continuous move for months",
    "why_not_arbitraged": "small per-month spread, needs a long-short book held for months; large funds trade "
                          "plain momentum, not its information-discreteness split",
    "cost_budget_bps": "monthly rebalance, ~30-40 % one-side turnover x ~29 bps round trip x 2 legs x 0.5 gross "
                       "= ~10 bps per month must be beaten",
    "kill_rule": "21 d net < 0 over a rolling 24 months on paper, or confirm fails",
}


def _bucket_neutral(score: pd.DataFrame, keys: list[pd.DataFrame], n: int = 3) -> pd.DataFrame:
    """score's cross-sectional percentile within the n x n x ... buckets of keys (each key cut into n row-wise
    quantiles), minus 0.5. NaN where any input is NaN."""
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


def scores(md) -> pd.DataFrame:
    from botterter.equity.features import ETFS
    r = md.returns()
    up = (r > 0).astype(float).where(r.notna())
    dn = (r < 0).astype(float).where(r.notna())
    pos = up.rolling(231, min_periods=200).mean().shift(21)
    neg = dn.rolling(231, min_periods=200).mean().shift(21)
    mom = md.close.shift(21) / md.close.shift(252) - 1
    s = np.sign(mom) * (pos - neg)
    ldv = np.log(md.dollar_volume_median(20))
    out = _bucket_neutral(s, [mom, ldv])
    return out.drop(columns=[c for c in out.columns if c in ETFS])
