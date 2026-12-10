r"""Market-wide crash overshoot: when BTC has fallen >= 5 % in 24 h, buy the alts that fell >= 8 % MORE than BTC
(hedged with BTC), hold 1 day. Event file, HL coins, entry hourly.

Mechanism (new angle on F1). In a market-wide deleveraging the liquidation engines and cross-margined accounts sell
every alt at once, price-insensitively; thin alt books absorb this with far larger moves than their beta implies
(2024-08-05, 2025-04-07, 2025-10-10 style days). Market makers widen or withdraw exactly then, so the coins that fell
most relative to BTC carry a liquidity-provision premium that is paid back when books refill over the next day.
Who loses: forced sellers (liquidated longs, cross-margin accounts whose collateral fell) and stop-loss orders.
Differs from `liq_overshoot` (coin-specific 15-minute moves with OI drop, 1 coin at a time) and
`btc_shock_resilience` (the coins that held up, follow): this is the losers' side of a BTC shock at a 1-day horizon,
where the hourly runtime can act.

Thresholds before looking: BTC 24 h <= -5 % (about the worst 3 % of days), coin 24 h return <= BTC's minus 8 points.
Direction long (fade the excess drop); one event per coin per 3 days.
"""
import numpy as np
import pandas as pd

NAME = "crash_overshoot_rebound"
FAMILY = "other"
UNIVERSE = "hl"
ENTRY = "hourly"
HORIZONS = [240, 1440, 4320]
REFRACTORY_MINUTES = 3 * 1440
WARMUP_DAYS = 2
CONFIRM = {"horizon": 1440, "side": "follow"}   # follow = trade `direction` = long the overshooting alt
MECHANISM = {
    "counterparty": "liquidated longs, cross-margin accounts and stop orders selling alts price-insensitively in a "
                    "market-wide deleveraging",
    "why_they_lose": "forced, simultaneous selling into books whose market makers have withdrawn; the price concession "
                     "is a liquidity premium that reverts as books refill",
    "why_not_arbitraged": "providers are themselves capital- and risk-constrained exactly in a crash; rare days, "
                          "catching knives is career risk for funds",
    "cost_budget_bps": "HL taker ~15-30 bps round trip (wider spreads on crash days) + 1 d funding; needs > 60 bps",
    "kill_rule": "confirm-year mean <= 0, or the 1 d rebound not beating costs on the next 5 crash days forward",
}
DAY = 1440


def events(bars: pd.DataFrame) -> pd.DataFrame:
    empty = pd.DataFrame({"direction": pd.Series(dtype=int)})
    c = bars["close"]
    b = bars["btc_close"]
    r = c / c.shift(DAY) - 1
    rb = b / b.shift(DAY) - 1
    cond = (rb <= -0.05) & (r <= rb - 0.08)
    hit = cond & ~cond.shift(1, fill_value=False)
    hit = hit.fillna(False)
    if not hit.any():
        return empty
    return pd.DataFrame({"direction": 1}, index=bars.index[hit.to_numpy()])
