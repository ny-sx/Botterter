r"""Liquidation overshoot (F1), entered the way the hourly runtime would: first HH:11 >= 15 min after the event.

Event (unchanged from `liq_overshoot`, 2026-12-07): |15m return| >= 3 % while Binance open interest (coins) falls
>= 3 % over the same 15 minutes = a liquidation / stop cascade. Fade: the forced, price-insensitive closing flow
overshoots, and liquidity providers who absorb it are paid by the reversal.

POST HOC, stated: re-exploring `liq_overshoot` on 2026-12-12 showed excess vs same-age coins +75 bps @4h (t 7.3)
against a BTC-hedged t_day of 2.3. That control rounds entry and exit down to the hour, so for an event at 14:38 it
starts at 14:00 and includes the cascade itself (market-wide liquidations move the control with the coin): the
excess is biased upwards for these events. This file asks two clean questions: (1) is anything left when entering
at the next HH:11 (what the hourly runtime can do; the control then starts after the event), and (2) at which
horizon. Pre-registered: fade @4h. Not expected to reach the queue (BTC-hedged t_day); it decides whether the
effect is worth the event-driven runtime and an alt-basket hedge. The cross-sectional test of the same mechanism is
`xs_forced_flow_reversal`.
"""
import numpy as np
import pandas as pd

NAME = "liq_overshoot_hourly"
FAMILY = "funding_oi"
ENTRY = "hourly"
HORIZONS = [60, 240, 720, 1440]
REFRACTORY_MINUTES = 120
WARMUP_DAYS = 2
CONFIRM = {"horizon": 240, "side": "fade"}
MECHANISM = {
    "counterparty": "liquidated longs / squeezed shorts and stop orders in a 15-minute cascade",
    "why_they_lose": "forced, price-insensitive closing pushes the coin past its peers; the pressure is temporary",
    "why_not_arbitraged": "catching a cascade is risky (it may be news) and margin is scarce at that moment; the "
                          "reversal is masked by the alt basket's own move vs BTC",
    "cost_budget_bps": "HL taker round trip ~20 bps (+ ~20 bps for an alt-basket hedge); needs > 50 bps gross @4h",
    "kill_rule": "hourly-entry excess vs market <= 0 at 4h, or forward mean net < 0 after 100 HL events",
}
MOVE = 0.03
OI_DROP = 0.03


def events(bars: pd.DataFrame) -> pd.DataFrame:
    ret15 = bars["close"] / bars["close"].shift(15) - 1
    oi_chg = bars["oi"] / bars["oi"].shift(15) - 1
    hit = (ret15.abs() >= MOVE) & (oi_chg <= -OI_DROP)
    return pd.DataFrame({"direction": np.sign(ret15[hit])}, index=bars.index[hit])
