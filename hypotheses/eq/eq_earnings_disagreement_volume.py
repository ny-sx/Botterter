r"""Unexplained volume at earnings (Garfinkel & Sokobin 2006, "Volume, opinion divergence and returns: a study of
post-earnings announcement drift"). On an earnings reaction day (8-K 2.02, `md.earnings()`) mark +1 when the stock
trades >= 2.5x its usual dollar volume (median of the 60 days before, shifted) while its excess move vs SPY is SMALL
(|move| <= 1.5 x its own 60-day daily std): many shares changed hands, but the price barely moved. Expect the stock
to beat the equal-weighted universe over the next month (follow, 21 d, long only).

Who pays: the release split opinions (bulls and bears traded heavily against each other at an unchanged price).
Garfinkel-Sokobin find such opinion divergence earns a positive drift: holders demand a premium to keep a stock whose
value is disputed, and the sellers on the day (those who disagree with the news) leave the price below where it
settles once the dispute resolves. It is a long-only event, so no short-sale constraint is needed to trade it.
Thresholds fixed from the mechanism before exploring: 2.5x the usual volume is the volume-shock level used in
eq_high_volume_premium / eq_earnings_volume_conviction (which conditioned on a LARGE move or no news, and failed);
1.5 sigma separates "the price barely moved" from a normal earnings reaction (typical earnings moves are 2-4 sigma).
Survivorship: long-only events measured against the equal-weighted survivor universe: roughly neutral.
"""
import numpy as np
import pandas as pd

NAME = "eq_earnings_disagreement_volume"
KIND = "event"
HORIZONS = [1, 5, 21]
EXECUTION = "close"
EXIT = None
CONFIRM = {"horizon_days": 21, "side": "follow"}
MECHANISM = {
    "counterparty": "investors who sold into the release because they disagree with the news, at a price the "
                    "heavy two-sided volume kept from moving",
    "why_they_lose": "opinion divergence carries a premium (Garfinkel-Sokobin 2006): the price settles upward over "
                     "the following weeks as the dispute resolves and the stock is held by the more optimistic side",
    "why_not_arbitraged": "21 days of idiosyncratic risk per event; the signal needs volume relative to the stock's own "
                          "norm on the reaction day, which headline-driven traders ignore when the price is flat",
    "cost_budget_bps": "one round trip ~28-30 bps per event over 21 days (long only, no borrow)",
    "kill_rule": "stop if 12 months of paper events have net 21-day excess return <= 0",
}


def events(md) -> pd.DataFrame:
    r = md.returns()
    spy = md.market("US.SPY").pct_change().reindex(r.index)
    x = r.sub(spy, axis=0)
    sd = x.rolling(60, min_periods=40).std().shift(1)
    dv = md.dollar_volume
    base = dv.rolling(60, min_periods=40).median().shift(1)
    e = md.earnings() > 0
    trig = e & (dv >= 2.5 * base) & (x.abs() <= 1.5 * sd) & sd.notna() & base.notna()
    out = pd.DataFrame(0.0, index=r.index, columns=r.columns)
    out[trig] = 1.0
    return out
