r"""Record short fuel: long a coin when its Binance open interest (in coins) makes a new 60-day high while funding
is clearly negative (<= -0.25 bp/h, i.e. -0.02 % per 8 h): the largest stock of leverage in two months, and the shorts
are the side paying for it. Event file, HL universe (OI history from 2024-12), entry hourly, long, 3 days.

Mechanism (new angle on C1 / C7). C7 (`neg_funding_supply_short`) asked whether the payers of deep negative funding are
informed sellers (no: following them lost). This file asks the squeeze question instead: a short squeeze needs fuel,
i.e. a large stock of short positions, and negative funding while OI sets a record says the marginal new positions
are shorts who pay to hold them. Every later up-move forces part of that record stock to cover (stops, margin calls,
the funding bleed), and covering is price-insensitive buying. Expected: the coin outperforms BTC over the next days.

Who loses: the crowded shorts who opened at the record OI and pay funding while they wait.
Why it is not arbitraged: going long against a record short book means standing in front of whatever the shorts know
(unlock, hedging of locked tokens); the squeeze is a skewed, path-dependent payoff that many funds avoid.

Thresholds chosen from the mechanism before looking: 60-day high of OI in coins (not USD, so price does not create
the record), funding <= -0.25 bp/h (twice the base rate in the negative direction), one event per coin per 7 days.
Honest caveat: OI starts 2024-12, so the explore window holds about 9 months of events after the 60-day warm-up.
"""
import numpy as np
import pandas as pd

NAME = "record_short_fuel"
FAMILY = "funding_oi"
ENTRY = "hourly"
HORIZONS = [1440, 4320, 10080]
REFRACTORY_MINUTES = 7 * 1440
WARMUP_DAYS = 2
CONFIRM = {"horizon": 4320, "side": "follow"}   # follow = long
MECHANISM = {
    "counterparty": "crowded shorts who open into a record open interest while paying negative funding",
    "why_they_lose": "a record short stock is squeeze fuel: up-moves force price-insensitive covering (stops, margin, "
                     "funding bleed)",
    "why_not_arbitraged": "standing against a record short book risks that the shorts are informed (unlock hedges); "
                          "skewed path-dependent payoff",
    "cost_budget_bps": "HL taker ~12-25 bps round trip; longs receive negative funding (helps); needs > 40 bps gross",
    "kill_rule": "confirm-year mean net <= 0 at 3 d, or forward mean net < 0 after 30 HL events",
}

DAY = 1440


def events(bars: pd.DataFrame) -> pd.DataFrame:
    empty = pd.DataFrame({"direction": pd.Series(dtype=int)})
    oi = bars["oi"]
    if oi.notna().sum() < 61 * DAY:
        return empty
    oi5 = oi.iloc[::5]                                             # metrics are 5-minute values, forward-filled
    prev_max = oi5.shift(1).rolling(60 * 288, min_periods=59 * 288).max()
    rec5 = (oi5 > prev_max).reindex(bars.index).ffill(limit=4).fillna(False).astype(bool)
    hit = rec5 & (bars["funding_rate_h"] <= -0.25e-4)
    hit = hit.fillna(False)
    if not hit.any():
        return empty
    return pd.DataFrame({"direction": 1}, index=bars.index[hit.to_numpy()])
