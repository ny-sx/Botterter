r"""Buyback blackout window (Cziraki, Lyandres & Michaely 2021; Bonaime et al.): most companies do not repurchase
during the weeks before an earnings release (blackout) and resume right after it. Firms with large buyback programs
add a steady, price-insensitive bid in the days after the release. Event: on the day after an earnings reaction
day (days_since_earnings == 1), for a stock whose TTM buybacks are >= 2 % of its market cap: +1, long from the close
of t+1 for 5 days, relative to the universe. Survivorship note: payers / buyback firms lagged the universe in the
2026-12-16 screens (eq_net_payout_ls, eq_div_quarter_premium), so a positive result here would be timing, not level.

Equity event hypothesis (moomoo domain, KIND = "event").
"""
import numpy as np
import pandas as pd

from botterter.equity import features as F

NAME = "eq_buyback_window_open"
KIND = "event"
HORIZONS = [1, 5, 21]
EXECUTION = "close"
EXIT = None
CONFIRM = {"horizon_days": 5, "side": "follow"}
MECHANISM = {
    "counterparty": 'sellers who meet the resumed corporate repurchase bid (10b5-1 / VWAP programs) after the blackout',
    "why_they_lose": 'the repurchase flow is price-insensitive and calendar-driven; its restart is predictable from the release date',
    "why_not_arbitraged": 'the bid is spread over weeks, each firm\'s pace is unknown, and the per-event effect is small relative to earnings noise',
    "cost_budget_bps": 'one round trip ~28 bps per event over 5 days, long only',
    "kill_rule": 'stop if 12 months of paper events have net 5-day excess return <= 0',
}


def events(md) -> pd.DataFrame:
    bb = md.fund("buybacks").abs()
    y = bb / md.market_cap().where(lambda x: x > 0)
    dse = md.days_since_earnings()
    ev = ((dse == 1) & (y >= 0.02)).astype(float)
    ev.loc[:, [c for c in ev.columns if c in F.ETFS]] = 0.0
    return ev
