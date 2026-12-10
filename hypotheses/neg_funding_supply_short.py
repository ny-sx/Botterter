r"""Deep negative funding marks a hidden supply overhang: when a coin's Binance funding settles at <= -1 bp per hour
(-0.08 % per 8 h, about 8x the normal +0.01 % in the opposite sign) for the first time in 7 days, SHORT it vs BTC
(follow the side that pays), hold 3 days. Event file, HL coins, entry hourly.

Mechanism (new angle on C1, "funding payers"; NOT carry). Persistent negative funding means perps trade below spot and
the arbitrage that would close it (buy perp, short spot) is unavailable: the spot cannot be borrowed cheaply. The
shorts who accept paying ~2.4 % a day are therefore not retail contrarians but price-insensitive hedgers of spot they
cannot yet sell: locked / vesting tokens, airdrop and points farmers, treasury and market-maker loan inventory. Their
hedge announces supply that reaches the spot market as it unlocks over the next days. Who loses: perp longs and spot
dip buyers who read negative funding as "crowded shorts, squeeze coming" and the carry collectors who are long to earn
the funding (the failed `funding_carry` strategy, OOS -64 %: extreme-funding coins trended against carry collectors).
Post hoc element, stated: that strategy's failure on HL is what suggested following the payer; this file tests it on
Binance history for the negative side only, where the mechanism (no spot borrow) is asymmetric.
Thresholds before looking: -1 bp/h (round, ~8x normal), first time in 7 days, 3-day hold (the funding cost of
following is charged by the screen beyond 1 day).
"""
import numpy as np
import pandas as pd

NAME = "neg_funding_supply_short"
FAMILY = "funding_oi"
UNIVERSE = "hl"
ENTRY = "hourly"
HORIZONS = [1440, 4320, 10080]
REFRACTORY_MINUTES = 7 * 1440
WARMUP_DAYS = 2
CONFIRM = {"horizon": 4320, "side": "follow"}   # follow = trade `direction` = short the coin whose shorts pay
MECHANISM = {
    "counterparty": "perp longs and dip buyers fading 'crowded shorts', and carry collectors long for the funding",
    "why_they_lose": "the shorts paying deep funding are hedgers of locked / farmed spot that cannot be borrowed; "
                     "their hedge front-runs supply that hits spot as it unlocks, so the price drifts down by more "
                     "than the funding the longs collect",
    "why_not_arbitraged": "no spot borrow (the reason funding is negative at all); shorting into negative funding "
                          "costs ~2 % a day and squeezes are violent, so funds avoid it",
    "cost_budget_bps": "HL taker ~20 bps round trip + paying ~1-2 bp/h funding for 3 d (~70-150 bps); needs > 150 bps",
    "kill_rule": "confirm-year mean net <= 0, or forward HL events (shorts paying >= 1 bp/h) lose over 20 events",
}


def events(bars: pd.DataFrame) -> pd.DataFrame:
    empty = pd.DataFrame({"direction": pd.Series(dtype=int)})
    f = bars["funding_rate_h"]
    cond = (f <= -0.0001).fillna(False)
    hit = cond & ~cond.shift(1, fill_value=False)
    if not hit.any():
        return empty
    return pd.DataFrame({"direction": -1}, index=bars.index[hit.to_numpy()])
