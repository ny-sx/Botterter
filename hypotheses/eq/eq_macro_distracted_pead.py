r"""Post-earnings drift when the market itself is the news (E8 + Peng & Xiong 2006 category learning, Hirshleifer et
al. limited attention): on a day when SPY moves by 1 % or more, investors spend their attention on market-wide
information and process firm-specific earnings news less; the stock's abnormal reaction is incomplete and drifts
afterwards. Sister of eq_distracted_pead (busy reporting days) with a different, market-wide source of distraction.

Event: an earnings reaction day (md.earnings()) with |SPY return| >= 1 % on that day and an abnormal move vs SPY beyond
2 sigma (60-day std, known before the day). Follow the abnormal sign from the close of t+1 for 21 days, relative to
the equal-weighted universe. Thresholds fixed before this explore (1 % SPY ~ the top quarter of days; 2 sigma as in
the other PEAD files).

Equity event hypothesis (moomoo domain, KIND = "event").
"""
import numpy as np
import pandas as pd

NAME = "eq_macro_distracted_pead"
KIND = "event"
HORIZONS = [1, 5, 21]
EXECUTION = "close"
EXIT = None
CONFIRM = {"horizon_days": 21, "side": "follow"}
MECHANISM = {
    "counterparty": "investors who, on volatile market days, trade on market-level information and underweight the "
                    "firm's own earnings news",
    "why_they_lose": "attention is a budget: a large market move absorbs it, so the firm-specific part of the "
                     "release is priced only partly on the day and the rest later",
    "why_not_arbitraged": "volatile days are when arbitrage capital is scarce (risk limits, margin); per-event drift "
                          "is noisy over 21 days; shorts need borrow",
    "cost_budget_bps": "one round trip ~30 bps per event over 21 days, plus borrow ~13 bps per 21 d on shorts",
    "kill_rule": "stop if 12 months of paper events have net 21-day excess return <= 0",
}


def events(md) -> pd.DataFrame:
    r = md.returns()
    spy = r["US.SPY"]
    ab = r.sub(spy, axis=0)
    z = ab / ab.rolling(60, min_periods=30).std().shift(1)
    e = md.earnings().reindex(index=r.index, columns=r.columns).fillna(0) > 0
    loud = (spy.abs() >= 0.01).astype(float)
    out = pd.DataFrame(0.0, index=r.index, columns=r.columns)
    out[e & (z > 2)] = 1.0
    out[e & (z < -2)] = -1.0
    return out.mul(loud, axis=0)
