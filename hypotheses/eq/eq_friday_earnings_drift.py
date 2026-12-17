r"""Post-earnings drift after Friday reactions (E8, DellaVigna & Pollet 2009 "Investor inattention and Friday
earnings announcements"): news that reaches the market on a Friday meets investors whose attention is already on the
weekend; the immediate reaction is weaker and more of the repricing comes later. Earlier PEAD files on all reaction
days (eq_pead_reaction_follow) found no drift after costs; eq_distracted_pead (busy days) found gross +68.6 bps / 21 d
but t 0.94. This file tests a different, dated source of inattention: the weekday.

Event: an earnings reaction day (md.earnings()) that is a Friday (a Thursday after-close or Friday pre-open release),
whose abnormal move vs SPY exceeds 2 sigma (60-day std of the abnormal return, known before the day). Follow the
reaction sign from the close of t+1 (the next Monday) for 21 days, relative to the equal-weighted universe. The
threshold (2 sigma) and horizon (21 d) are the same as in the earlier PEAD files, fixed before this explore.

Equity event hypothesis (moomoo domain, KIND = "event").
"""
import numpy as np
import pandas as pd

NAME = "eq_friday_earnings_drift"
KIND = "event"
HORIZONS = [1, 5, 21]
EXECUTION = "close"
EXIT = None
CONFIRM = {"horizon_days": 21, "side": "follow"}
MECHANISM = {
    "counterparty": "investors who underreact to earnings news that arrives just before the weekend (limited "
                    "attention on Fridays) and trade on it only in the following weeks",
    "why_they_lose": "less attention on Friday -> the reaction-day price moves only part of the way; the remainder "
                     "drifts in as attention returns",
    "why_not_arbitraged": "per-event drift is small and noisy over 21 days; short side needs borrow; in large caps "
                          "the plain PEAD has been arbitraged, so only a residual in low-attention slots may remain",
    "cost_budget_bps": "one round trip ~30 bps per event over 21 days, plus borrow ~13 bps per 21 d on shorts",
    "kill_rule": "stop if 12 months of paper events have net 21-day excess return <= 0",
}


def events(md) -> pd.DataFrame:
    r = md.returns()
    ab = r.sub(r["US.SPY"], axis=0)
    z = ab / ab.rolling(60, min_periods=30).std().shift(1)
    e = md.earnings().reindex(index=r.index, columns=r.columns).fillna(0) > 0
    fri = pd.Series(r.index.dayofweek == 4, index=r.index)
    out = pd.DataFrame(0.0, index=r.index, columns=r.columns)
    out[e & (z > 2)] = 1.0
    out[e & (z < -2)] = -1.0
    return out.mul(fri.astype(float), axis=0)
