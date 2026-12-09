"""Binance pair / margin removal as a demotion signal (new map row next to L3). Binance regularly removes spot
trading pairs (e.g. XYZ/BTC, XYZ/FDUSD) and margin pairs of a coin ("Notice of Removal of Spot / Margin Trading
Pairs", rule-based kind binance_delist_other) while the coin itself stays listed. Removals are driven by low
liquidity and are often the first visible step before a monitoring tag or a full delisting. Margin removal also
forces isolated-margin borrowers to close (short covering, a brief bid) and removes a shorting route.
Who loses: holders who do not read pair-removal notices (most of them) and keep holding a coin Binance is quietly
demoting, while attentive holders and market makers reduce exposure over the next days.
Expected: short from the first HH:11 after the notice, hold 1-7 days, BTC-hedged. Kind used: binance_delist_other
only (titles checked: almost all are "Notice of Removal of Spot/Margin Trading Pairs"). Must beat same-age alts."""
import numpy as np
import pandas as pd

NAME = "pair_removal_fade"
FAMILY = "listing_event"
UNIVERSE = "all"
ENTRY = "hourly"
HORIZONS = [1440, 4320, 10080]
REFRACTORY_MINUTES = 7 * 1440
WARMUP_DAYS = 1
CONFIRM = None
MECHANISM = {
    "counterparty": "inattentive holders of a coin Binance is demoting (pair / margin removal)",
    "why_they_lose": "the notice is low-salience; attentive holders and MMs cut exposure first, liquidity thins",
    "why_not_arbitraged": "the signal is weak per event and lives in illiquid coins; capacity is tiny",
    "cost_budget_bps": "25 bps round trip + funding; needs > 75 bps gross excess @3d",
    "kill_rule": "forward ledger: mean net < 0 after 30 events",
}


def events(bars: pd.DataFrame) -> pd.DataFrame:
    k = bars["ann_kind"].dropna()
    hit = k.index[["binance_delist_other" in str(v).split(",") for v in k]]
    return pd.DataFrame({"direction": -1}, index=hit)
