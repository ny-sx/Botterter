r"""New debt drift (E11 mirror; Spiess & Affleck-Graves 1999, Bradshaw, Richardson & Sloan 2006: firms that raise external
debt lag afterwards). An 8-K with item 2.03 (creation of a direct financial obligation) outside an earnings reaction day
marks -1; expect the stock to lag the universe for 21 days.

Who pays: holders who read new borrowing as growth, while managers borrow when credit is cheap relative to prospects.
Item 2.03 mixes bond sales with credit-line renewals, which dilutes the signal. The equity-issuance version
(eq_8k_equity_issuance_short) was reversed by survivorship; debt issuers are mostly mature firms, where that bias is
smaller. Fixed before any return was read (run eq-20261222-010107).
"""
import numpy as np
import pandas as pd

NAME = "eq_8k_new_debt_short"
KIND = "event"
HORIZONS = [1, 5, 21]
EXECUTION = "close"
EXIT = None
CONFIRM = {"horizon_days": 21, "side": "follow"}
MECHANISM = {
    "counterparty": "holders who take new borrowing as a sign of growth",
    "why_they_lose": "managers raise debt when it is cheap relative to prospects; the later returns on that money disappoint",
    "why_not_arbitraged": "slow, small effect against large single-name noise; needs shorting",
    "cost_budget_bps": "one round trip ~30 bps per event plus ~12 bps borrow over 21 days",
    "kill_rule": "stop if 12 months of paper events have net 21-day follow return <= 0",
}


def events(md) -> pd.DataFrame:
    f = md.filing_events("2.03").reindex(index=md.index, columns=md.symbols).fillna(0) > 0
    e = md.earnings().fillna(0) > 0
    return -(f & ~e).astype(float)
