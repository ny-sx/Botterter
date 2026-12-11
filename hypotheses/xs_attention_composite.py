"""Attention + liquidity + anchoring composite (cross; POST HOC, stated before exploring): the three factor-sweep
cells with the highest t that are positive in every year with both legs positive (reports/factors.md 2026-12-11):
volume_shock follow (1-day / 30-day volume, t 3.15 @7d), size_liquidity follow (log 7-day volume, t 2.2 @3d,
1.8 @7d) and near_30d_high follow (close / 30-day high, t 2.2 @3d, 1.7 @7d). Score = mean of the three
cross-sectional percentile ranks, same universe as the sweep (>= $20M mean daily volume, >= 30 days listed),
equal weight, 20 % quantiles. Long coins with fresh attention, deep books and price near the month's high; short
faded, thin coins far below their high.

Mechanism (three different counterparties, so the spreads should be only partly correlated and the composite
should have a higher Sharpe than any one of them):
- volume shock: late buyers of a faded attention burst hold while the flow dries up (short leg bleeds);
- liquidity: thin coins carry unlock / emission supply and retail holders; market makers price their inventory risk
  into the thin coins' drift (the crypto liquidity premium has the opposite sign to equities: liquid coins win);
- near the 30-day high: holders far below their purchase price sell every bounce (disposition / breakeven supply),
  coins near the high have little overhead supply (George-Hwang anchoring).

Honest caveats: (1) post hoc, the top 3 of ~130 sweep cells, so the explore t is inflated by selection;
(2) the legs overlap (volume shock and near-high both load on recent strength). Decision rule fixed now, as for
xs_volume_shock_follow: request a confirmation only if this file's explore e >= 10 (the pilot bar) AND t_day is
clearly above the best single factor (>= 3.5); otherwise record it and leave the confirmation budget alone.
It would be confirmed INSTEAD of, never in addition to, xs_volume_shock_follow / xs_participation_shock.
"""
import numpy as np
import pandas as pd

NAME = "xs_attention_composite"
KIND = "cross"
FAMILY = "other"
BAR_MINUTES = 60
HORIZONS = [1440, 4320, 10080]
QUANTILE = 0.2
WEIGHTING = "equal"
MIN_COINS = 20
WARMUP_DAYS = 31
CONFIRM = {"horizon": 10080, "side": "follow"}
MECHANISM = {
    "counterparty": "late holders of faded attention bursts, holders of thin emission-heavy coins, and breakeven "
                    "sellers far below their entry (all on the short leg); sellers into fresh news (long leg)",
    "why_they_lose": "no new buyers once attention fades while unlock supply and breakeven sellers keep exiting; "
                     "market makers charge thin coins for inventory risk",
    "why_not_arbitraged": "weekly holding of a dollar-neutral alt book with squeeze risk on the short leg and low "
                          "per-coin Sharpe; funds trade the liquid leg only",
    "cost_budget_bps": "turnover ~1.0 per 7d x ~10 bps = ~10-15 bps; needs > 40 bps gross per 7d",
    "kill_rule": "mean net <= 0 over 20 forward weeks, or the gate's 3-year Binance history negative",
}

H = 1
D = 24 * H


def scores(panel: dict[str, pd.DataFrame]) -> pd.DataFrame:
    qv = panel["quote_volume"]
    close = panel["close"]
    qv_day = qv.rolling(7 * D, min_periods=3 * D).mean() * D
    age = panel["age_days"]
    old = (age >= 30) | age.isna() & close.notna().rolling(30 * D).sum().ge(30 * D)
    liquid = (qv_day >= 20e6) & old
    shock = qv.rolling(D).sum() / (qv.rolling(30 * D, min_periods=10 * D).mean() * D)
    size = np.log(qv.rolling(7 * D, min_periods=3 * D).mean())
    near_high = close / panel["high"].rolling(30 * D, min_periods=10 * D).max()
    ranks = [f.where(liquid).rank(axis=1, pct=True) for f in (shock, size, near_high)]
    comp = (ranks[0] + ranks[1] + ranks[2]) / 3.0
    return comp.where(liquid)
