"""Anytime-valid evidence for the discovery ledger.

Why not a t-test: the ledger is looked at every 15 minutes. Re-running a t-test at every look inflates false
positives without bound ("optional stopping"). An e-process can be monitored continuously: under the null, the
probability that it EVER exceeds 1/alpha is at most alpha (Ville's inequality). E-values of many hypotheses combine
with e-BH, which controls the false discovery rate under ANY dependence between the hypotheses (our scanners and
horizons are strongly dependent).

Model used here (deliberately simple, approximately valid):
- The unit of evidence is a BATCH mean of event markouts (bps). Events in the same batch share market moves, so
  they are not independent; the batch mean is (cluster-robust). Batches also tame heavy-tailed single events.
- Batch k is standardised by the scale of batches 1..k-1 only (predictable plug-in), inflated by an upper
  confidence factor while few batches exist.
- One-sided test of H0: mean <= cost, with a half-normal mixture over the drift (closed form, Gaussian
  approximation). Two-sided "is there a tradeable edge in either direction" = average of the follow and fade
  e-processes (valid under the intersection null).
It is exact only for Gaussian batch means with known scale. It is a PROMOTION filter (promoted leads still go
through the gate and paper trading), not a final verdict.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

_SQRT2 = math.sqrt(2.0)


def _log_phi(x: float) -> float:
    """log of the standard normal CDF, stable for very negative x."""
    c = 0.5 * math.erfc(-x / _SQRT2)
    if c > 1e-300:
        return math.log(c)
    # asymptotic: log Phi(x) ~ -x^2/2 - log(-x) - log(sqrt(2 pi))
    return -0.5 * x * x - math.log(-x) - 0.5 * math.log(2 * math.pi)


def halfnormal_mixture_e(s: float, n: int, tau: float = 0.5) -> float:
    """E-value of the one-sided Gaussian mixture test (H0: drift <= 0) after n standardised observations with
    sum s. Mixing distribution: half-normal with scale tau over the drift, in units of the observation SD.

    M = 2 Phi(s / sqrt(a)) exp(s^2 / (2a)) / sqrt(1 + n tau^2),  a = 1/tau^2 + n.
    For every drift d >= 0 the likelihood ratio exp(d s - n d^2 / 2) is a supermartingale when the true drift is
    <= 0, so the mixture is one too."""
    if n <= 0:
        return 1.0
    a = 1.0 / (tau * tau) + n
    log_e = math.log(2.0) + _log_phi(s / math.sqrt(a)) + s * s / (2.0 * a) - 0.5 * math.log1p(n * tau * tau)
    return math.exp(min(log_e, 700.0))


def chi2_quantile(p: float, df: int) -> float:
    """Wilson-Hilferty approximation of the chi-square quantile (no scipy needed)."""
    from statistics import NormalDist

    z = NormalDist().inv_cdf(p)
    h = 2.0 / (9.0 * df)
    return df * max(1e-9, (1.0 - h + z * math.sqrt(h))) ** 3


def conservative_scale(sd: float, k: int, floor: float, conf: float = 0.8) -> float:
    """Upper confidence bound of a SD estimated from k observations (shrinks to sd as k grows), floored.
    Underestimating the scale would inflate the evidence, so early batches are standardised conservatively."""
    if k < 2 or not np.isfinite(sd):
        return float("nan")
    ucb = sd * math.sqrt((k - 1) / chi2_quantile(1.0 - conf, k - 1))
    return max(ucb, floor)


@dataclass
class Evidence:
    e_follow: float = 1.0
    e_fade: float = 1.0
    n_used: int = 0                   # batches that contributed (after the warm-up)

    @property
    def e_two(self) -> float:
        return 0.5 * (self.e_follow + self.e_fade)

    @property
    def side(self) -> str:
        return "follow" if self.e_follow >= self.e_fade else "fade"


def batch_evidence(gross, cost, se=None, tau: float = 0.5, min_prior: int = 5, floor: float = 0.5,
                   inflation: float = 1.0, clip: float = 3.0) -> Evidence:
    """Evidence that the follow (+) or the fade (-) side earns more than its cost per event.

    gross: time-ordered batch means of the follow-side markout before costs (bps). cost: each batch's mean
    round-trip cost. se: each batch's standard error predicted BEFORE its outcome (from the coins' recent
    volatility). See evidence_path."""
    f, d, n = evidence_path(gross, cost, se, tau, min_prior, floor, inflation, clip)
    return Evidence(float(f[-1]), float(d[-1]), n) if len(f) else Evidence()


def evidence_path(gross, cost, se=None, tau: float = 0.5, min_prior: int = 5, floor: float = 0.5,
                  inflation: float = 1.0, clip: float = 3.0) -> tuple[np.ndarray, np.ndarray, int]:
    """(e_follow after each batch, e_fade after each batch, batches that contributed).

    Each batch's net edge is standardised by   se_k x max(1, UCB of the SD of earlier standardised batches)
    x inflation. se_k comes from volatility measured before the batch, so a calm start cannot shrink the scale
    (with a purely data-driven scale, a skewed null - small steady gains, rare large losses - looked significant
    before its first large loss in ~40% of simulations). The data-driven factor can only make the scale larger,
    e.g. when events are more volatile than their coins usually are. Without se (None) the scale is the
    data-driven one alone, floored at `floor`.

    Each side's increment is clipped from ABOVE at `clip`: min(Y, c) <= Y, so the test stays valid for any
    distribution (Y sub-Gaussian with mean <= 0  =>  so is min(Y, c)), while a single lucky outlier can no longer
    create evidence on its own. Large losses are never clipped.

    Ville's inequality bounds the whole path: under the null P(the path EVER reaches 1/a) <= a, exactly for
    Gaussian batches with the right scale, approximately otherwise (tests/test_discovery.py simulates it)."""
    g = np.asarray(gross, dtype=float)
    c = np.broadcast_to(np.asarray(cost, dtype=float), g.shape)
    v = np.ones_like(g) if se is None else np.broadcast_to(np.asarray(se, dtype=float), g.shape)
    ok = np.isfinite(g) & np.isfinite(c) & np.isfinite(v) & (v > 0)
    g, c, v = g[ok], c[ok], v[ok]
    vol_scaled = se is not None
    ef, ed = np.ones(len(g)), np.ones(len(g))
    s_f = s_d = 0.0
    n = 0
    mean = m2 = 0.0                    # Welford running moments of earlier batches (gross / se)
    for k in range(len(g)):
        u = g[k] / v[k]
        if k >= min_prior:
            sd = math.sqrt(m2 / (k - 1))
            if vol_scaled:
                mult = max(1.0, conservative_scale(sd, k, 0.0))
                scale = v[k] * mult * inflation
            else:
                scale = conservative_scale(sd, k, floor) * inflation
            if np.isfinite(scale) and scale > 0:
                s_f += min((g[k] - c[k]) / scale, clip)
                s_d += min((-g[k] - c[k]) / scale, clip)
                n += 1
        dev = u - mean
        mean += dev / (k + 1)
        m2 += dev * (u - mean)
        ef[k], ed[k] = halfnormal_mixture_e(s_f, n, tau), halfnormal_mixture_e(s_d, n, tau)
    return ef, ed, n


def e_bh(evalues: list[float], alpha: float) -> list[bool]:
    """e-BH (Wang & Ramdas 2022): reject the k* largest e-values, k* = max{k: e_(k) >= K / (alpha k)}.
    Controls the FDR at alpha under arbitrary dependence."""
    K = len(evalues)
    if K == 0:
        return []
    order = sorted(range(K), key=lambda i: -evalues[i])
    kstar = 0
    for rank, i in enumerate(order, 1):
        if evalues[i] >= K / (alpha * rank):
            kstar = rank
    rejected = set(order[:kstar])
    return [i in rejected for i in range(K)]


def naive_t(batch_means: np.ndarray | list[float]) -> float:
    """Plain t-statistic of the batch means (for display only: not valid under continuous monitoring)."""
    b = np.asarray(batch_means, dtype=float)
    b = b[np.isfinite(b)]
    if len(b) < 3:
        return float("nan")
    sd = b.std(ddof=1)
    return float(b.mean() / (sd / math.sqrt(len(b)))) if sd > 0 else float("nan")


def self_scaled_e(rets, lams: tuple[float, ...] = (0.1, 0.25, 0.5), burn_in: int = 5) -> float:
    """E-value that daily returns have a positive mean: a mixture of bets (1 + lam x), x = the day's return over the
    SD of the returns BEFORE it (predictable, clipped to +-1.9), after `burn_in` days. Used for paper books without a
    backtest to compare with: equity runtime leads, HL factor-watch leads (moved here 2026-12-17)."""
    r = [float(v) for v in rets if v is not None and math.isfinite(float(v))]
    wealth = np.ones(len(lams))
    for i, v in enumerate(r):
        if i < burn_in:
            continue
        sd = float(np.std(r[:i], ddof=1))
        if not sd > 0:
            continue
        x = float(np.clip(v / sd, -1.9, 1.9))
        wealth *= np.maximum(1 + np.array(lams) * x, 0.0)
    return float(wealth.mean())


def bh(p: list[float]) -> np.ndarray:
    """Benjamini-Hochberg q-values."""
    p = np.asarray(p, dtype=float)
    n = len(p)
    if n == 0:
        return p
    order = np.argsort(p)
    q = p[order] * n / np.arange(1, n + 1)
    q = np.minimum.accumulate(q[::-1])[::-1]
    out = np.empty(n)
    out[order] = np.minimum(q, 1.0)
    return out


SR_LAMBDAS = (0.05, 0.1, 0.2, 0.35, 0.5)


def sr_path(x: np.ndarray, lambdas=SR_LAMBDAS) -> np.ndarray:
    """Shiryaev-Roberts statistic after each standardized observation x (clipped to +-1.9): R_n = (R_{n-1} + 1) x
    mean over lambdas of (1 + l x). Used by the HL and equity forward watches."""
    out = np.empty(len(x))
    r = 0.0
    for i, v in enumerate(np.clip(x, -1.9, 1.9)):
        e = float(np.mean([1.0 + lam * v for lam in lambdas]))
        r = (r + 1.0) * max(e, 0.0)
        out[i] = r
    return out
