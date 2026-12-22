r"""B11 (new, 2026-12-22): salience theory (Bordalo-Gennaioli-Shleifer 2012; Cosemans-Frehen 2021 for stocks).
Investors who choose from a screen of returns overweight the days on which a coin stood out most from the market.
A coin whose stand-out days were UP days looks better than it is and is overbought; one whose stand-out days were
DOWN days is shunned and underpriced. Rank by minus ST, where ST = cov(salience weight, daily return) over 28 days.

Who loses: retail buyers who pick coins from "top movers" screens. Difference from the dead lottery files
(`xs_max_lottery` = largest up move, `xs_realized_skew` = shape): salience is measured against the market's return
on the same day and is signed, so a coin that rises 10 % on a day when everything rises 10 % is not salient, and
salient losses (the long leg) count as much as salient gains. It is still price-only data, so the prior is low.
Parameters are the paper's: theta 0.1, delta 0.7, one month of daily returns; market = equal-weight mean.
Expected shape: reversal, i.e. both legs contribute and the effect builds over days; 1 d alone would be noise.
"""
import numpy as np
import pandas as pd

NAME = "xs_salience_avoidance"
KIND = "cross"
FAMILY = "other"
BAR_MINUTES = 1440
HORIZONS = [1440, 4320, 10080]
QUANTILE = 0.2
WEIGHTING = "inv_vol"
MIN_COINS = 10
WARMUP_DAYS = 60
CONFIRM = {"horizon": 10080, "side": "follow"}   # follow = long low-ST (shunned), short high-ST (salient winners)
MECHANISM = {
    "counterparty": "retail buyers who pick coins by their most eye-catching days on top-mover screens",
    "why_they_lose": "they overweight the days on which the coin stood out from the market, so salient winners are "
                     "overbought and salient losers are shunned",
    "why_not_arbitraged": "shorting recently eye-catching coins carries squeeze risk, and the mispricing is spread "
                          "over many small coins",
    "cost_budget_bps": "turnover ~1 per 7 d x HL taker ~12 bps = ~12-15 bps; needs > 30 bps gross per week",
    "kill_rule": "explore t_day < 2 at 7 d, or confirm-year mean net per week <= 0",
}
N, THETA, DELTA = 28, 0.1, 0.7


def scores(panel: dict[str, pd.DataFrame]) -> pd.DataFrame:
    r = panel["close"].pct_change(fill_method=None)
    liquid = (panel["quote_volume"].rolling(7, min_periods=3).mean() >= 20e6) & (panel["age_days"] >= 60)
    mkt = r.where(liquid).mean(axis=1)
    diff = r.sub(mkt, axis=0).abs()
    sal = (diff / (r.abs().add(mkt.abs(), axis=0) + THETA)).to_numpy()
    rv = r.to_numpy()
    out = np.full(rv.shape, np.nan)
    for t in range(N - 1, len(rv)):
        w_s, w_r = sal[t - N + 1:t + 1], rv[t - N + 1:t + 1]
        ok = np.isfinite(w_s).all(axis=0) & np.isfinite(w_r).all(axis=0)
        if not ok.any():
            continue
        s, x = w_s[:, ok], w_r[:, ok]
        rank = (-s).argsort(axis=0, kind="stable").argsort(axis=0, kind="stable") + 1   # 1 = most salient day
        w = DELTA ** rank
        w = w / w.mean(axis=0)
        out[t, ok] = -((w * x).mean(axis=0) - x.mean(axis=0))
    s = pd.DataFrame(out, index=r.index, columns=r.columns).where(liquid)
    if "BTC" in s:
        s["BTC"] = np.nan
    return s
