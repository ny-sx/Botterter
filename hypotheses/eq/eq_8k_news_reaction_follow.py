r"""Underreaction to identified non-earnings corporate news (8-K items 1.01 material agreement, 7.01 Reg FD /
investor presentations, 8.01 other events) filed away from earnings.

Event: a reaction day of an 8-K with item 1.01, 7.01 or 8.01, with no earnings reaction day within 3 trading days
either side (row t and the 3 rows before it; the 3 rows after are not known at t, so an upcoming release is
excluded only by `days_since_earnings` >= 3 and a predicted release window: no event 55-70 trading days after the
last release), and an abnormal move vs SPY beyond 2 sigma (60-day vol): +1 up, -1 down. Follow 21 days vs the
equal-weighted universe.

New angle vs eq_news_volume_drift (dropped 2026-12-16; any >3 sigma non-earnings move on >= 3x volume, regime flip):
here the news is identified by a filing (a contract, a guidance update at an investor day, a deal, a buyback or
financing announcement), the classic setting of slow diffusion of complex, non-scheduled news (Hong-Stein; Chan 2003:
news-driven moves drift, no-news moves reverse). Survivorship: the down side (shorting bad news) faces the survivor
tailwind, as every bad-news event did in this universe.
"""
import numpy as np
import pandas as pd

NAME = "eq_8k_news_reaction_follow"
KIND = "event"
HORIZONS = [1, 5, 21]
EXECUTION = "close"
EXIT = None
CONFIRM = {"horizon_days": 21, "side": "follow"}
MECHANISM = {
    "counterparty": "investors who underreact to unscheduled, complex corporate news (contracts, investor-day "
                    "guidance, deals) because it arrives outside the earnings calendar they watch",
    "why_they_lose": "the news changes future cash flows; prices incorporate it over weeks as analysts revise and "
                     "attention arrives",
    "why_not_arbitraged": "news is heterogeneous (hard to systematise without text), 21-day event noise, borrow on "
                          "the short side",
    "cost_budget_bps": "one round trip ~30 bps per event over 21 days, plus ~13 bps borrow on shorts",
    "kill_rule": "stop if 12 months of paper events have net 21-day excess return <= 0",
}


def events(md) -> pd.DataFrame:
    news = md.filing_events(items=["1.01", "7.01", "8.01"]) > 0
    r = md.returns()
    ab = r.sub(r["US.SPY"], axis=0)
    z = ab / ab.rolling(60, min_periods=30).std().shift(1)
    dse = md.days_since_earnings()
    quiet = (dse >= 3) & ~((dse >= 55) & (dse <= 70))
    trig = news.reindex_like(z).fillna(False) & quiet.reindex_like(z).fillna(False)
    out = pd.DataFrame(0.0, index=z.index, columns=z.columns)
    out[trig & (z > 2)] = 1.0
    out[trig & (z < -2)] = -1.0
    return out
