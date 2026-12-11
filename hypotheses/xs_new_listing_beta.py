"""Competition from new lottery tickets (cross; new mechanism): rank established coins by their 30-day beta to the
young-coin basket (equal-weight mean of coins listed < 90 days, all returns relative to the cross-sectional mean,
so BTC / market moves are removed). Long coins with LOW young-basket beta, short coins with HIGH beta.

Mechanism: the coins that co-move with fresh listings are held by the same speculative clientele (meme / narrative
traders) that rotates into every new listing. Binance and HL list new coins every week, so this clientele's money
is constantly pulled out of yesterday's tickets into today's; coins with high young-basket beta face a steady
supply from holders rotating out, while low-beta coins are held by slower, fundamental or passive holders.
(The young-coin bleed itself is well documented in this wiki: new_perp_fade, young_attention_exit; here the young
coins are NOT traded, only used as the factor, and only coins >= 90 days old are ranked.)
Who loses: rotating speculators who buy the next ticket and leave the old ones to bleed, and anyone holding coins
whose marginal buyer is that clientele.

Choices made before exploring: hourly bars, 30-day window, young = Binance perp age < 90 days, ranked coins >= 90
days old with >= $20M mean daily volume, equal weight, 20 % quantiles, CONFIRM 7 days follow (long low beta).
Overlap risk stated: may load on the lottery / volatility family (B4, low_vol, low_beta, all weak or dead); if it
does (t near low_beta's 1.2), it is the same thing.
"""
import numpy as np
import pandas as pd

NAME = "xs_new_listing_beta"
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
    "counterparty": "speculative clientele that rotates from older narrative coins into each new listing",
    "why_they_lose": "a steady stream of new listings pulls their money out of coins that co-move with new "
                     "listings; those coins face persistent rotation supply",
    "why_not_arbitraged": "dollar-neutral alt book, weekly holding, squeeze risk on meme coins; capacity small",
    "cost_budget_bps": "beta ranks are slow: turnover ~0.3-0.6 per 7d x ~10 bps; needs > 25 bps gross per 7d",
    "kill_rule": "mean net <= 0 over 20 forward weeks, or the gate's 3-year Binance history negative",
}

H = 1
D = 24 * H


def scores(panel: dict[str, pd.DataFrame]) -> pd.DataFrame:
    qv = panel["quote_volume"]
    close = panel["close"]
    age = panel["age_days"]
    qv_day = qv.rolling(7 * D, min_periods=3 * D).mean() * D
    established = (age >= 90) | age.isna() & close.notna().rolling(90 * D).sum().ge(90 * D)
    liquid = (qv_day >= 20e6) & established
    r = np.log(close / close.shift(1))
    r_ex = r.sub(r.mean(axis=1), axis=0)
    y = r_ex.where(age < 90).mean(axis=1)              # young-coin basket, market-relative
    n_young = r_ex.where(age < 90).notna().sum(axis=1)
    y = y.where(n_young >= 3)
    w = 30 * D
    yc = y - y.rolling(w, min_periods=10 * D).mean()
    cov = r_ex.mul(yc, axis=0).rolling(w, min_periods=10 * D).mean()
    var = (yc ** 2).rolling(w, min_periods=10 * D).mean()
    beta = cov.div(var, axis=0)
    return (-beta).where(liquid)
