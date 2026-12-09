"""Round-number stop cascades (Osler 2003, 2005). Event: the 1m close crosses a 1-2-5 round price level (..., 0.1,
0.2, 0.5, 1, 2, 5, 10, ...) for the first time in 7 days (up: the 7-day high stayed below the level; down: the
7-day low stayed above it). Follow the cross: long after an up-cross, short after a down-cross, for 15 m to 1 day.
Mechanism: retail stop-loss and stop-entry orders cluster just beyond round numbers (people place stops at "1.00",
not at 0.9837), while take-profit limits cluster at the round number itself. Once a round level that held for a
week gives way, the stops just beyond it fire as market orders and push the price further (a cascade), then
breakout traders pile in. The F2 test (stop_break_fade) used 24h highs/lows, which are not where retail stops are
placed; round numbers are.
Who loses: holders of stop orders at obvious round prices, filled at the worst moment by the cascade they create.
Fixed before exploring: 1-2-5 levels (the round numbers a human types), 7 days untouched, follow, one event per
coin and direction per day. Pre-registered follow @240 m (needs the event-driven runtime for the fast part).
"""
import numpy as np
import pandas as pd

NAME = "round_number_cross"
FAMILY = "other"
HORIZONS = [15, 60, 240, 1440]
REFRACTORY_MINUTES = 1440
WARMUP_DAYS = 8
CONFIRM = {"horizon": 240, "side": "follow"}
ENTRY = "next_bar"
MECHANISM = {
    "counterparty": "retail stop orders clustered just beyond round prices (stop-losses of longs below, of shorts above)",
    "why_they_lose": "their stops fire together as market orders once the level breaks, so they are filled at the worst prices of a cascade they cause",
    "why_not_arbitraged": "small per-event size, needs fast execution; HFT may front-run the first minutes but the cascade can last hours",
    "cost_budget_bps": "HL taker round trip 10-25 bps; needs > 30 bps gross at 4 h",
    "kill_rule": "forward ledger mean net <= 0 after 300 events",
}
W = 7 * 1440


def _bucket(p: pd.Series) -> pd.Series:
    lg = np.floor(np.log10(p))
    m = p / np.power(10.0, lg)
    return 3 * lg + np.where(m >= 5, 2, np.where(m >= 2, 1, 0))


def events(bars: pd.DataFrame) -> pd.DataFrame:
    c = bars["close"]
    b = _bucket(c)
    bp = b.shift(1)
    hi_b = _bucket(bars["high"].rolling(W, min_periods=W // 2).max().shift(1))
    lo_b = _bucket(bars["low"].rolling(W, min_periods=W // 2).min().shift(1))
    up = (b > bp) & (hi_b < b)
    dn = (b < bp) & (lo_b >= bp)
    d = pd.Series(np.where(up, 1, np.where(dn, -1, 0)), index=bars.index)
    d = d[d != 0]
    return pd.DataFrame({"direction": d.astype(int)})
