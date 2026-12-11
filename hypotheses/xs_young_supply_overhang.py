"""Young-coin supply overhang as a cohort spread (cross; POST HOC, stated before exploring). Score = days since the
Binance USD-M listing. Long the oldest 20 % of liquid coins, short the youngest 20 % (from listing day 3 on), equal
risk per leg (inv_vol), so the book is market- and roughly alt-neutral: it bets on YOUNG vs OLD alts, not on alts
vs BTC.

Why a new file: every earlier listing-event file (new_perp_fade, young_attention_exit, listing_anchor_breakeven,
listing_day1_absorption) was dropped because its BTC-hedged edge was the "young-coin bleed" (base rate: a random
< 30-day coin lost ~680 bps vs BTC per 7 days in the explore window vs ~95 bps for old HL coins,
research/chk_base_rate_alt_bleed.py). Those files claimed an EVENT effect, so the bleed was a confound. Here the
bleed itself is the hypothesis, hedged with old alts instead of BTC so that the alt-vs-BTC drift of 2024-25 cancels.
The sweep's `young_listing` cell (t 1.86 @7d, 2/3 years) excludes coins < 30 days old, i.e. the part of the life
cycle where the overhang should be largest; this file includes them.

Mechanism: a young perp sits on a supply schedule that has barely started: airdrop recipients and points farmers
(zero cost basis), market-maker loan tokens, launchpool / HODLer allocations, and linear vesting of team and
investor tokens all sell into the first months; the float grows every week. Demand is front-loaded (listing
attention). Old coins have a float that is mostly circulating.
Who loses: launch-month buyers and the leveraged longs who pay to hold young coins while the float expands.

Honest caveats: (1) survivorship: the 95 screen coins exclude delisted young coins (most crashed), pessimistic for
the short leg; (2) costs use today's HL tier per coin, optimistic for a coin's thin first weeks (the gate charges
point-in-time slippage); (3) young-coin squeezes are violent, hence inv_vol. CONFIRM 7 days follow (long old, short
young), the horizon at which the base rate was measured.
"""
import numpy as np
import pandas as pd

NAME = "xs_young_supply_overhang"
KIND = "cross"
FAMILY = "listing_event"
BAR_MINUTES = 60
HORIZONS = [1440, 4320, 10080]
QUANTILE = 0.2
WEIGHTING = "inv_vol"
MIN_COINS = 20
WARMUP_DAYS = 31
CONFIRM = {"horizon": 10080, "side": "follow"}
MECHANISM = {
    "counterparty": "launch-month buyers and leveraged longs of young coins while the float expands",
    "why_they_lose": "airdrop, farming, market-maker loan and vesting supply is sold into the first months while "
                     "demand is front-loaded at the listing",
    "why_not_arbitraged": "shorting young coins is squeeze-prone (low float, negative funding, OI caps), thin books, "
                          "and funds cannot short size in them; the old-alt hedge leg ties up capital",
    "cost_budget_bps": "ages change slowly: turnover ~0.3 per 7d x ~15 bps (young coins cost more); needs > 30 bps "
                       "gross per 7d",
    "kill_rule": "mean net <= 0 over 20 forward weeks, or a squeeze loss > 3x the weekly mean in one week",
}

H = 1
D = 24 * H


def scores(panel: dict[str, pd.DataFrame]) -> pd.DataFrame:
    qv = panel["quote_volume"]
    close = panel["close"]
    age = panel["age_days"]
    qv_day = qv.rolling(3 * D, min_periods=D).mean() * D
    known_old = age.isna() & close.notna().rolling(365 * D, min_periods=1).count().ge(365 * D)
    a = age.where(age.notna(), np.where(known_old, 365.0 * 3, np.nan))
    ok = (qv_day >= 20e6) & (a >= 3)
    return a.where(ok)
