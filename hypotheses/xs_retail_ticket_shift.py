r"""Retail ticket-size shift (cross, new R9): rank liquid coins by the change in their average trade size
(Binance quote volume / number of trades) over the last 7 days relative to their own prior 60 days. Long the coins
whose average ticket grew (larger participants arrived), short the coins whose average ticket shrank (small retail
tickets took over the tape), inverse-volatility legs, hold 7 days.

Mechanism. A shrinking average ticket at a given coin means its volume is increasingly made of small orders: retail
discovered it (social media, "top gainers" lists, copy trading). Retail flow is attention-driven and buys late; once
the attention fades there is no marginal buyer and the coin underperforms. A growing ticket means larger,
better-informed accounts (funds, OTC hedges, market makers re-entering) are trading it. Who loses: the small-ticket
crowd that arrives late. This uses a third proxy of the retail counterparty with data not used before (trade
COUNT): the dead crowd files used Binance's long/short account ratios (`retail_*`, `top_trader_divergence`) and
weekend volume share (`xs_retail_clientele`, t 1.0); none used ticket size. The event file `big_trade_size`
(single large prints, taker side) is a different question.

Thresholds before looking: 7 d vs prior 60 d mean ticket (log ratio), >= $20M/day and >= 60 days listed, 20 % legs,
7 d hold. Risk stated before exploring: a volume shock usually comes with SMALLER tickets, and the sweep's
`volume_shock` follow (long shocked coins) is positive (t 3.2), so this score may be partly a negative volume-shock
bet; read the legs.
"""
import numpy as np
import pandas as pd

NAME = "xs_retail_ticket_shift"
KIND = "cross"
FAMILY = "other"
BAR_MINUTES = 60
HORIZONS = [1440, 4320, 10080]
QUANTILE = 0.2
WEIGHTING = "inv_vol"
MIN_COINS = 10
WARMUP_DAYS = 70
CONFIRM = {"horizon": 10080, "side": "follow"}   # follow = long growing ticket, short shrinking ticket
MECHANISM = {
    "counterparty": "late, attention-driven small-ticket retail that takes over a coin's tape",
    "why_they_lose": "they buy after attention peaks; when it fades no marginal buyer is left and the coin lags",
    "why_not_arbitraged": "shorting the retail favourite of the week is squeeze-prone and capacity is small in the "
                          "coins where retail dominates",
    "cost_budget_bps": "turnover ~0.8-1.2 per 7 d x HL taker ~12 bps = ~12 bps; needs > 30 bps per week gross",
    "kill_rule": "confirm-year mean net per week <= 0, or 26 forward weeks with mean <= 0",
}

D = 24


def scores(panel: dict[str, pd.DataFrame]) -> pd.DataFrame:
    qv = panel["quote_volume"]
    tr = panel["trades"]
    qv7 = qv.rolling(7 * D, min_periods=5 * D).sum()
    tr7 = tr.rolling(7 * D, min_periods=5 * D).sum()
    qv60 = qv.shift(7 * D).rolling(60 * D, min_periods=40 * D).sum()
    tr60 = tr.shift(7 * D).rolling(60 * D, min_periods=40 * D).sum()
    t7 = qv7 / tr7.where(tr7 > 0)
    t60 = qv60 / tr60.where(tr60 > 0)
    s = np.log(t7 / t60)
    liquid = (qv.rolling(7 * D, min_periods=3 * D).mean() * D >= 20e6) & (panel["age_days"] >= 60)
    s = s.where(liquid).replace([np.inf, -np.inf], np.nan)
    if "BTC" in s:
        s["BTC"] = np.nan
    return s
