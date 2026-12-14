r"""Unfinished metaorder: persistent one-sided taker flow over 6 hours, follow for 1 day.

Event (HL universe): in at least 10 of the last 12 half-hour buckets the coin's taker-buy share of quote volume is
>= 2 points above its own 7-day share (or, mirrored, >= 2 points below), the 6 h quote volume is >= 1.5x the
7-day average 6 h volume, and the coin moved >= 2 % vs BTC over the 6 h in the flow's direction. Follow the flow.

Mechanism: a large participant splitting a parent order (treasury / fund accumulation, a project selling its
tokens, an OTC desk hedging) executes with an algorithm over many hours or days. A 6-hour run of same-side
buckets is much more persistent than noise (independent buckets would pass 10 of 12 with probability ~1e-4) and is
the footprint of such a parent order, which is usually not finished: metaorders last days and their impact keeps
accumulating (square-root impact, Bouchaud et al.). This differs from `taker_flow_persist` (C3, a 30-minute burst
on 2x volume, dead) and `absorption` (X1, flow AGAINST price): here the flow is persistent across hours and the
price confirms it, i.e. the passive side is not absorbing it.

Who loses: the metaorder trader pays the accumulated impact; passive liquidity providers and mean-reversion
traders who fade the 6 h move get run over by the rest of the parent order.
Thresholds from the mechanism before looking: 10 of 12 buckets, 2-point share deviation, 1.5x volume, 2 % move.
Explore 2026-12-14 (run 20261214-100108).
"""
import numpy as np
import pandas as pd

NAME = "metaorder_persistence"
FAMILY = "other"
UNIVERSE = "hl"
ENTRY = "hourly"
HORIZONS = [240, 720, 1440, 4320]
REFRACTORY_MINUTES = 1440
WARMUP_DAYS = 8
CONFIRM = {"horizon": 1440, "side": "follow"}
MECHANISM = {
    "counterparty": "the institution executing a multi-hour parent order (pays impact), and liquidity providers / "
                    "mean-reversion traders who fade a 6 h move that is still being pushed",
    "why_they_lose": "the parent order is not finished after 6 h; its remaining slices keep moving the price in the "
                     "same direction (impact accumulates with executed size)",
    "why_not_arbitraged": "a parent order's size and end are unknown; persistent flow is hard to tell from noise at "
                          "short windows, and the effect is small relative to HFT horizons",
    "cost_budget_bps": "HL taker round trip 10-25 bps; needs > 40 bps gross @1d",
    "kill_rule": "confirm-year mean <= 0; forward mean net < 0 after 100 HL events",
}
DAY = 1440


def events(bars: pd.DataFrame) -> pd.DataFrame:
    empty = pd.DataFrame({"direction": pd.Series(dtype=int)})
    qv = bars["quote_volume"].fillna(0.0)
    tb = bars["taker_buy_quote_volume"].fillna(0.0)
    qv30 = qv.rolling(30, min_periods=30).sum()
    s30 = tb.rolling(30, min_periods=30).sum() / qv30.where(qv30 > 0)
    qv7 = qv.rolling(7 * DAY, min_periods=7 * DAY).sum()
    share7 = tb.rolling(7 * DAY, min_periods=7 * DAY).sum() / qv7.where(qv7 > 0)
    dev = s30 - share7
    n_buy = sum((dev.shift(30 * k) >= 0.02).astype(int) for k in range(12))
    n_sell = sum((dev.shift(30 * k) <= -0.02).astype(int) for k in range(12))
    vol_ok = qv.rolling(360, min_periods=360).sum() >= 1.5 * qv7 / 28.0
    lc, lb = np.log(bars["close"]), np.log(bars["btc_close"])
    ex6 = (lc - lc.shift(360)) - (lb - lb.shift(360))
    buy = (n_buy >= 10) & vol_ok & (ex6 >= 0.02)
    sell = (n_sell >= 10) & vol_ok & (ex6 <= -0.02)
    d = pd.Series(0, index=bars.index)
    d[buy.fillna(False).to_numpy()] = 1
    d[sell.fillna(False).to_numpy()] = -1
    d = d[d != 0]
    if d.empty:
        return empty
    return pd.DataFrame({"direction": d.astype(int)})
