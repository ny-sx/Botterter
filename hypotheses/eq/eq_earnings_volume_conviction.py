r"""Volume-confirmed earnings reactions drift (earnings announcement volume, EAV).

Event: an earnings reaction day with an abnormal move vs SPY beyond 2 sigma (60-day vol) AND dollar volume >= 3x
its 60-day median (measured to t-1): +1 up, -1 down. Follow 21 days vs the equal-weighted universe.

Who pays: on a high-volume reaction day many investors' positions changed hands; the move reflects informed
repositioning (institutions building positions over several weeks: they split large orders, so their demand
continues after day 1). Low-volume reactions are quote-driven and need no follow-through. Literature: abnormal
earnings-day volume predicts drift beyond the surprise (Garfinkel-Sokobin 2006; Frazzini-Lamont high-volume
premium). In this universe, unconditional reaction-day drift was ~0 gross (eq_pead_reaction_follow, +1.3 bps / 21 d);
attention lenses raised gross on 2 of 5 tries. This lens is volume, not attention: it is about institutional
order splitting. The threshold 3x was chosen before looking (the median earnings day already trades ~2x).
"""
import numpy as np
import pandas as pd

NAME = "eq_earnings_volume_conviction"
KIND = "event"
HORIZONS = [1, 5, 21]
EXECUTION = "close"
EXIT = None
CONFIRM = {"horizon_days": 21, "side": "follow"}
MECHANISM = {
    "counterparty": "investors on the other side of institutions that re-position after earnings and split their "
                    "orders over weeks (liquidity providers and slower holders)",
    "why_they_lose": "a high-volume reaction reveals large informed demand that is not finished on day 1; its "
                     "remaining orders push the price further",
    "why_not_arbitraged": "21-day event noise, crowded short-term momentum desks, borrow on shorts",
    "cost_budget_bps": "one round trip ~30 bps per event over 21 days, plus ~13 bps borrow on shorts",
    "kill_rule": "stop if 12 months of paper events have net 21-day excess return <= 0",
}


def events(md) -> pd.DataFrame:
    r = md.returns()
    ab = r.sub(r["US.SPY"], axis=0)
    z = ab / ab.rolling(60, min_periods=30).std().shift(1)
    dv = md.dollar_volume
    shock = dv / dv.rolling(60, min_periods=30).median().shift(1)
    e = (md.earnings() > 0).reindex_like(z).fillna(False)
    out = pd.DataFrame(0.0, index=z.index, columns=z.columns)
    out[e & (shock >= 3) & (z > 2)] = 1.0
    out[e & (shock >= 3) & (z < -2)] = -1.0
    return out
