r"""Post-split drift (Ikenberry, Rankine & Stice 1996; recent retail-affordability flows): after a forward stock split
becomes effective (ex-date: the unadjusted price drops >= 30 % while the adjusted return is normal), small-lot
retail buyers can afford whole shares and add the name; managers split after good news they expect to last. Expect
the stock to beat the universe over the next month. The split is announced weeks before the ex-date: we trade only
after the ex-date (fully public). Few events in 250 names; survivorship: splitters are past winners, which in
today's list kept winning, so treat a positive result with suspicion.
"""
import numpy as np
import pandas as pd

NAME = "eq_split_drift"
KIND = "event"
HORIZONS = [5, 21]
EXECUTION = "close"
EXIT = None
CONFIRM = {"horizon_days": 21, "side": "follow"}
MECHANISM = {
    "counterparty": "investors who underreact to the management signal of a split; retail demand after the "
                    "price becomes affordable arrives over weeks",
    "why_they_lose": "slow diffusion of the split signal and gradual retail buying",
    "why_not_arbitraged": "rare event, small dollar flows; fractional shares weakened the affordability channel",
    "cost_budget_bps": "one round trip ~26 bps over 21 days",
    "kill_rule": "21 d net < 0 over 24 months of events, or confirm fails",
}


def events(md):
    raw = md.raw_close.pct_change(fill_method=None)
    adj = md.returns()
    fwd = (raw < -0.3) & (adj > -0.15)
    rev = (raw > 0.5) & (adj < 0.2)
    return fwd.astype(float) - rev.astype(float)
