r"""Korean order flow leads the offshore price (K1, new data 2026-12-12: Upbit KRW history, the kimchi premium).

Event: a coin's Korean premium RELATIVE TO BTC's (`kimchi` = ln(Upbit coin / Upbit BTC) - ln(Binance coin / Binance
BTC)) reaches >= +2 % for the first time in 7 days (Korean buyers pay up for this coin specifically), or <= -2 %
for the first time in 7 days (Korean holders dump it). Direction = sign of the premium. Long (short) the coin vs
BTC from the next HH:11 (hourly entry: kimchi is an hourly value), hold 3 days (pre-registered).

Mechanism: the relative premium is normally within +-0.5 % (research/chk_kimchi_dist.py: median ~0, > 3 % in 0.4 % of
hours) because Korean arbitrageurs move coins between Upbit and offshore venues. A 2 % gap means Korean demand (or
supply) for the coin is outrunning that arbitrage. Closing it requires buying offshore, withdrawing on-chain and
selling on Upbit, which takes hours to days and is capped by the arbitrageurs' KRW capital (Korean capital controls:
KRW cannot be wired out freely, so the gap is closed by coin transfers, not by money). Until it closes, the
arbitrage leg is a steady offshore buyer (seller): offshore price follows the Korean flow.
Who loses: offshore sellers into the arbitrage bid (market makers who treat it as noise); on the downside, offshore
buyers into the arbitrage selling.

The factor sweep's kimchi_contrarian cell (1-day kimchi level, cross) shows high-premium coins slightly
OUTPERFORM (contrarian follow t -3.4 @1d, fade +18 bps net @3d, t 1.28): the side chosen here agrees with that
(stated honestly: the sweep was read before this file).

Caveats: (1) a premium also opens when Upbit suspends deposits / withdrawals for wallet maintenance: then no
arbitrage is possible and the premium says nothing about offshore flow (cannot be separated without notice data;
it adds noise, not bias in a known direction). (2) Only ~38 coins have Upbit KRW history in the explore window and
spikes are rare: ~137 events at 2 % (research/chk_kimchi_episodes.py, counts only): below the queue's 300, so this
file is EXPLORATORY; it cannot be confirmed as written and will not be edited to reach 300.
(3) kimchi is not available on HL forward data: even a strong result can only wait.
"""
import numpy as np
import pandas as pd

NAME = "kimchi_spike_follow"
FAMILY = "other"
HORIZONS = [240, 1440, 4320, 10080]
REFRACTORY_MINUTES = 7 * 1440
WARMUP_DAYS = 8
CONFIRM = {"horizon": 4320, "side": "follow"}
ENTRY = "hourly"
MECHANISM = {
    "counterparty": "offshore sellers (buyers) into the coin-transfer arbitrageurs who close a Korean-specific "
                    "premium (discount) by buying (selling) offshore",
    "why_they_lose": "the arbitrage flow is price-insensitive and lasts until the gap closes; makers read it as noise",
    "why_not_arbitraged": "KRW capital controls: only Korean residents with offshore accounts can close the gap, "
                          "with coin transfers (hours) and limited KRW capital",
    "cost_budget_bps": "HL round trip ~15-25 bps + 3 d funding; needs > 50 bps gross per event",
    "kill_rule": "forward mean <= 0 over 50 events once kimchi is available on forward data",
}
UNIVERSE = "hl"
THR = 0.02
LOOKBACK = 7 * 1440


def events(bars: pd.DataFrame) -> pd.DataFrame:
    k = bars["kimchi"]
    if k.notna().sum() == 0:
        return pd.DataFrame({"direction": []}, index=bars.index[:0])
    up = k >= THR
    dn = k <= -THR
    prev_up = up.astype(float).rolling(LOOKBACK, min_periods=1).max().shift(1).fillna(1.0)
    prev_dn = dn.astype(float).rolling(LOOKBACK, min_periods=1).max().shift(1).fillna(1.0)
    seen = k.notna().astype(float).rolling(LOOKBACK, min_periods=1).sum().shift(1).fillna(0) >= LOOKBACK * 0.5
    e_up = up & (prev_up == 0) & seen
    e_dn = dn & (prev_dn == 0) & seen
    d = pd.Series(0.0, index=bars.index)
    d[e_up] = 1.0
    d[e_dn] = -1.0
    hit = d != 0
    return pd.DataFrame({"direction": d[hit]}, index=bars.index[hit])
