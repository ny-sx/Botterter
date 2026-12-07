"""Performance metrics, Probabilistic / Deflated Sharpe Ratio (Bailey & López de Prado 2014)."""
from __future__ import annotations

import math
from statistics import NormalDist

import numpy as np
import pandas as pd

_N = NormalDist()
EULER_GAMMA = 0.5772156649


def sharpe_per_bar(pnl: pd.Series) -> float:
    sd = pnl.std(ddof=1)
    return float(pnl.mean() / sd) if sd and sd > 0 else 0.0


def max_drawdown(pnl: pd.Series) -> float:
    eq = (1.0 + pnl).cumprod()
    return float((eq / eq.cummax() - 1.0).min()) if len(eq) else 0.0


def expected_max_sharpe(n_trials: int, sr_variance: float) -> float:
    """Expected maximum per-bar SR among n_trials skill-less strategies (the 'deflated' benchmark)."""
    if n_trials <= 1 or sr_variance <= 0:
        return 0.0
    a = _N.inv_cdf(1.0 - 1.0 / n_trials)
    b = _N.inv_cdf(1.0 - 1.0 / (n_trials * math.e))
    return math.sqrt(sr_variance) * ((1.0 - EULER_GAMMA) * a + EULER_GAMMA * b)


def expected_max_t(n_trials: int) -> float:
    """Expected maximum of n_trials independent standard normals (the luckiest t-statistic among
    n_trials skill-less strategies)."""
    if n_trials <= 1:
        return 0.0
    a = _N.inv_cdf(1.0 - 1.0 / n_trials)
    b = _N.inv_cdf(1.0 - 1.0 / (n_trials * math.e))
    return (1.0 - EULER_GAMMA) * a + EULER_GAMMA * b


def probabilistic_sharpe(sr: float, sr_benchmark: float, n_obs: int, skew: float, kurt: float) -> float:
    """P(true SR > benchmark) given an observed per-bar SR. kurt = (non-excess) kurtosis."""
    if n_obs < 3:
        return 0.0
    denom = 1.0 - skew * sr + (kurt - 1.0) / 4.0 * sr * sr
    if denom <= 0:
        return 0.0
    return _N.cdf((sr - sr_benchmark) * math.sqrt(n_obs - 1) / math.sqrt(denom))


def deflated_sharpe(pnl: pd.Series, n_trials: int, sr_variance: float) -> dict:
    sr = sharpe_per_bar(pnl)
    x = pnl.to_numpy()
    skew = float(pd.Series(x).skew()) if len(x) > 2 else 0.0
    kurt = float(pd.Series(x).kurt()) + 3.0 if len(x) > 3 else 3.0
    skew = 0.0 if not np.isfinite(skew) else skew   # constant pnl (e.g. never traded)
    kurt = 3.0 if not np.isfinite(kurt) else kurt
    sr0 = expected_max_sharpe(n_trials, sr_variance)
    return {"sr_per_bar": sr, "sr0_per_bar": sr0, "dsr": probabilistic_sharpe(sr, sr0, len(x), skew, kurt),
            "skew": skew, "kurt": kurt}


def summarize(pnl: pd.Series, trades: pd.DataFrame | None, bars_per_year: float,
              positions: pd.DataFrame | None = None, costs: pd.Series | None = None,
              funding: pd.Series | None = None) -> dict:
    n = len(pnl)
    total = float((1.0 + pnl).prod() - 1.0) if n else 0.0
    years = n / bars_per_year if bars_per_year else 0.0
    sr = sharpe_per_bar(pnl)
    out = {
        "bars": n,
        "total_return": total,
        "ann_return": float((1.0 + total) ** (1.0 / years) - 1.0) if years > 0 and total > -1 else float("nan"),
        "ann_vol": float(pnl.std(ddof=1) * math.sqrt(bars_per_year)) if n > 1 else 0.0,
        "sharpe": sr * math.sqrt(bars_per_year),
        "max_drawdown": max_drawdown(pnl),
    }
    if costs is not None:
        out["cost_total"] = float(costs.sum())
    if funding is not None:
        out["funding_total"] = float(-funding.sum())  # + = received
    if positions is not None and len(positions):
        out["exposure"] = float((positions.abs().sum(axis=1) > 0).mean())
        out["avg_gross"] = float(positions.abs().sum(axis=1).mean())
    if trades is not None:
        t = trades
        out["trades"] = int(len(t))
        out["win_rate"] = float((t["ret"] > 0).mean()) if len(t) else float("nan")
        # per unit of NOTIONAL: comparable with a round-trip cost (~10-20 bps). The capital-unit figure shrinks
        # with the number of names sharing the capital and is kept for reference only.
        per_notional = t["ret_notional"] if "ret_notional" in t else t["ret"]
        out["avg_trade_bps"] = float(per_notional.mean() * 1e4) if len(t) else float("nan")
        out["avg_trade_bps_capital"] = float(t["ret"].mean() * 1e4) if len(t) else float("nan")
        out["avg_bars_held"] = float(t["bars"].mean()) if len(t) else float("nan")
    return out


def fmt_metrics(m: dict) -> str:
    pct = {"total_return", "ann_return", "ann_vol", "max_drawdown", "win_rate", "exposure", "cost_total",
           "funding_total"}
    parts = []
    for k, v in m.items():
        if isinstance(v, float) and np.isnan(v):
            parts.append(f"{k}=nan")
        elif k in pct:
            parts.append(f"{k}={v * 100:.2f}%")
        elif isinstance(v, float):
            parts.append(f"{k}={v:.3f}")
        else:
            parts.append(f"{k}={v}")
    return ", ".join(parts)
