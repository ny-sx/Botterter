"""Money for every strategy of the one account (human decisions 2026-12-18): portfolio Kelly across strategies, from
what each strategy holds now and the current volatility and correlation of those instruments, then the account caps.

Each strategy s holds unlevered weights w_s (a vector over symbols). With Sigma = the annualized covariance of the
symbols' returns (EWMA of H1 returns: it follows the current volatility):
  sigma_s = sqrt(w_s' Sigma w_s)   ex-ante volatility of the strategy at leverage 1
  mu_s    = SR_s x sigma_s         its expected return; SR_s = the FX gate's out-of-sample Sharpe x haircut, or the
                                   configured probe Sharpe for strategies not validated yet (demo only)
  C       = W' Sigma W             covariance between strategies (two strategies long USDJPY are correlated)
  f       = k x C^-1 mu, f >= 0    leverage multiplier per strategy (k = kelly_fraction)
Uncorrelated strategies each get their own Kelly leverage SR_s / sigma_s; when an instrument's volatility rises, the
leverage of the strategies holding it falls (decision: leverage per instrument, dynamic). Correlated strategies
share one Kelly budget instead of stacking. Caps in config/fx_risk_limits.yaml then bound gross leverage, each
symbol, each currency (forex pairs: long base / short quote) and the margin level.

Conviction (fixed 2026-12-18): Kelly is computed on each strategy's FULL book (its weights scaled to sum |w| = 1),
and the strategy's own sum |w| (capped at 1) then scales it: sum |w| = 1 is the full Kelly size, 0.3 is 30 % of it.
Computing Kelly on the raw weights would make the position independent of their size (f = SR / sigma(w) scales
inversely with w), so a weak signal, a tentative entry or an averaging-down add would all trade at full size.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

HOURS_PER_YEAR = 24 * 5 * 52        # the FX week: H1 returns annualize with this


def ewma_cov(rets: pd.DataFrame, halflife: float) -> pd.DataFrame:
    """Covariance of per-bar returns with exponential weights (newest = heaviest), zero mean (short horizons).
    Missing bars (a closed market) count as zero return."""
    cols = list(rets.columns)
    r = rets.fillna(0.0).to_numpy(dtype=float)
    if len(r) < 2:
        return pd.DataFrame(0.0, index=cols, columns=cols)
    w = 0.5 ** (np.arange(len(r))[::-1] / float(halflife))
    w /= w.sum()
    return pd.DataFrame((r * w[:, None]).T @ r, index=cols, columns=cols)


def kelly(W: pd.DataFrame, sr: pd.Series, cov_ann: pd.DataFrame, k: float = 1.0, ridge: float = 1e-3) -> pd.Series:
    """Leverage multiplier f >= 0 per strategy (rows of W), by active set: a strategy whose unconstrained f is
    negative (dominated by a correlated, better one) is dropped and the rest re-solved."""
    names = list(W.index)
    syms = list(W.columns)
    S = cov_ann.reindex(index=syms, columns=syms).fillna(0.0).to_numpy()
    Wv = W.fillna(0.0).to_numpy(dtype=float)
    C = Wv @ S @ Wv.T
    sig = np.sqrt(np.clip(np.diag(C), 0.0, None))
    srv = sr.reindex(names).fillna(0.0).to_numpy(dtype=float)
    mu = srv * sig
    f = np.zeros(len(names))
    active = [i for i in range(len(names)) if sig[i] > 0 and srv[i] > 0]
    while active:
        Ca = C[np.ix_(active, active)]
        Ca = Ca + np.eye(len(active)) * ridge * float(np.mean(np.diag(Ca)))
        fa = np.linalg.solve(Ca, mu[active])
        if (fa >= 0).all():
            f[active] = fa
            break
        active.pop(int(np.argmin(fa)))
    return pd.Series(f * float(k), index=names)


def multipliers(W: pd.DataFrame, sr: pd.Series, cov_ann: pd.DataFrame, k: float = 1.0
                ) -> tuple[pd.Series, pd.Series, pd.Series]:
    """Leverage multiplier m per strategy that keeps its conviction: position = m x W.
    Returns (m, f_full = the Kelly multiplier of the full book, conviction = min(sum |w|, 1))."""
    gross = W.abs().sum(axis=1)
    safe = gross.where(gross > 0, 1.0)
    f_full = kelly(W.div(safe, axis=0), sr, cov_ann, k)
    conviction = gross.clip(upper=1.0)
    return f_full * conviction / safe, f_full, conviction


def fixed_multipliers(W: pd.DataFrame, leverage: float) -> tuple[pd.Series, pd.Series, pd.Series]:
    """The demo lab (fx/lab.py): every strategy's full book at the same leverage, times its conviction; no Kelly, so
    the strategies' results compare. Same returns as multipliers()."""
    gross = W.abs().sum(axis=1)
    safe = gross.where(gross > 0, 1.0)
    conviction = gross.clip(upper=1.0)
    f_full = pd.Series(float(leverage), index=W.index)
    return f_full * conviction / safe, f_full, conviction


@dataclass(frozen=True)
class Caps:
    max_gross: float              # sum |notional| / equity
    max_symbol: float             # |notional of one symbol| / equity
    max_currency: float           # |net exposure to one currency (forex pairs)| / equity
    min_margin_level_pct: float   # equity / used margin x 100 after the trade


@dataclass(frozen=True)
class SymInfo:
    asset_class: str
    base: str
    quote: str
    leverage: float               # the instrument's leverage at this broker (notional / margin of 1 lot)


def combine(W: pd.DataFrame, f: pd.Series, equity: float, caps: Caps, info: dict[str, SymInfo],
            account_ccy: str) -> tuple[pd.Series, pd.Series]:
    """Target notional per symbol in the account currency (signed) and the scale each symbol's strategies got from the
    caps (1 = untouched). A strategy's own levered weight on a symbol is f_s x W[s, symbol] x scale[symbol]."""
    syms = [s for s in W.columns if s in info and info[s].leverage > 0]
    Wf = W.reindex(columns=syms).fillna(0.0)
    x = (Wf.mul(f.reindex(Wf.index).fillna(0.0), axis=0)).sum(axis=0) * equity
    scale = pd.Series(1.0, index=syms)
    if equity <= 0 or not syms:
        return x * 0.0, scale
    lim = caps.max_symbol * equity
    for s in syms:
        if abs(x[s]) > lim:
            scale[s] = lim / abs(x[s])
    exp: dict[str, float] = {}
    for s in syms:
        i = info[s]
        if i.asset_class == "forex" and i.base and i.quote:
            v = x[s] * scale[s]
            exp[i.base] = exp.get(i.base, 0.0) + v
            exp[i.quote] = exp.get(i.quote, 0.0) - v
    clim = caps.max_currency * equity
    for c, v in exp.items():
        if c != account_ccy and abs(v) > clim:
            for s in syms:
                i = info[s]
                if i.asset_class == "forex" and c in (i.base, i.quote):
                    scale[s] = min(scale[s], scale[s] * clim / abs(v))
    xs = x * scale
    gross = xs.abs().sum() / equity
    if gross > caps.max_gross:
        scale *= caps.max_gross / gross
        xs = x * scale
    margin = sum(abs(xs[s]) / info[s].leverage for s in syms)
    if margin > 0:
        level = equity / margin * 100
        if level < caps.min_margin_level_pct:
            scale *= level / caps.min_margin_level_pct
            xs = x * scale
    return xs, scale
