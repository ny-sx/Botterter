r"""Post-earnings drift for stocks nobody was watching (E8 + Hou, Peng & Xiong 2009: underreaction is stronger when
investor attention to the firm is low, measured by trading volume). Low pre-release attention = the stock's mean
dollar volume over the 20 trading days before the reaction day is below 80 % of its own 250-day median (measured up to
21 days earlier). A quiet stock's release is read by fewer investors; the reaction is incomplete.

Event: an earnings reaction day (md.earnings()) of such a quiet stock with an abnormal move vs SPY beyond 2 sigma
(60-day std, known before the day). Follow the abnormal sign from the close of t+1 for 21 days, relative to the
equal-weighted universe. Thresholds (80 %, 2 sigma) fixed before this explore.

Equity event hypothesis (moomoo domain, KIND = "event").
"""
import numpy as np
import pandas as pd

NAME = "eq_low_attention_pead"
KIND = "event"
HORIZONS = [1, 5, 21]
EXECUTION = "close"
EXIT = None
CONFIRM = {"horizon_days": 21, "side": "follow"}
MECHANISM = {
    "counterparty": "investors who had stopped following a quiet stock and underreact to its earnings news",
    "why_they_lose": "low attention before the release (low volume) means fewer informed traders process the news on "
                     "the day; the price catches up as attention returns",
    "why_not_arbitraged": "per-event drift over 21 days is noisy; quiet periods in large caps are short; shorts need "
                          "borrow",
    "cost_budget_bps": "one round trip ~30 bps per event over 21 days, plus borrow ~13 bps per 21 d on shorts",
    "kill_rule": "stop if 12 months of paper events have net 21-day excess return <= 0",
}


def events(md) -> pd.DataFrame:
    r = md.returns()
    ab = r.sub(r["US.SPY"], axis=0)
    z = ab / ab.rolling(60, min_periods=30).std().shift(1)
    e = md.earnings().reindex(index=r.index, columns=r.columns).fillna(0) > 0
    dv = md.dollar_volume
    pre = dv.rolling(20, min_periods=15).mean().shift(1)
    base = dv.rolling(250, min_periods=120).median().shift(21)
    quiet = (pre / base) < 0.8
    out = pd.DataFrame(0.0, index=r.index, columns=r.columns)
    out[e & quiet & (z > 2)] = 1.0
    out[e & quiet & (z < -2)] = -1.0
    return out
