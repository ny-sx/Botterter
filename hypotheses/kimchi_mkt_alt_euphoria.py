r"""Korean retail euphoria marks local alt tops (K2, market timing as a day-clustered event; new data 2026-12-12).

Event: the market-wide Korean premium (`kimchi_mkt` = ln(Upbit BTC in KRW / USDKRW) - ln(Binance BTC)) reaches
>= 5 % for the first time in 30 days (explore-window quantiles: median 1.9 %, 95th 6.6 %; counted without outcomes in
research/chk_kimchi_episodes.py). Every Upbit-listed alt then fires on the same day: short the alt vs BTC from the
next HH:11, hold 7 days (pre-registered). `t_day` clusters by day, so its sample is the number of episodes.

Mechanism: a high market premium means Korean retail is buying crypto faster than KRW can be arbitraged out (capital
controls). Korean retail is alt-heavy (Upbit volume is dominated by alts), so in these episodes the Korean bid is
concentrated in alts; when the burst of new KRW slows, that bid disappears and alts give back their gains vs BTC.
Who loses: Korean retail buying alts at the euphoric peak, and offshore traders who chase the move it causes.

Caveats: (1) few episodes (expected ~10-20 in 2 explore years); weak test; (2) a premium can also open from KRW
weakness or exchange-specific frictions (FX is the Fed noon rate, lagged one day); (3) beta: if alts already ran
up into the episode the short is also an alt-season timing bet: read the pooled net and t_day, the same-age excess
is ~0 by construction for a market-wide event; (4) not available on HL forward data.
"""
import numpy as np
import pandas as pd

NAME = "kimchi_mkt_alt_euphoria"
FAMILY = "other"
HORIZONS = [1440, 4320, 10080]
REFRACTORY_MINUTES = 30 * 1440
WARMUP_DAYS = 31
CONFIRM = {"horizon": 10080, "side": "follow"}   # follow = short the alt (direction -1)
ENTRY = "hourly"
MECHANISM = {
    "counterparty": "Korean retail buying alts at a euphoric peak (market premium >= 5 %), and offshore chasers",
    "why_they_lose": "the Korean bid is a burst of new KRW that cannot persist; alts it lifted give back vs BTC",
    "why_not_arbitraged": "capital controls keep the premium open; timing a burst's end is risky and rare",
    "cost_budget_bps": "HL round trip ~20 bps + 7 d funding; needs > 80 bps gross per 7 d",
    "kill_rule": "pooled net <= 0 over the next 5 episodes",
}
UNIVERSE = "hl"
THR = 0.05
LOOKBACK = 30 * 1440


def events(bars: pd.DataFrame) -> pd.DataFrame:
    k = bars["kimchi_mkt"]
    if k.notna().sum() == 0:
        return pd.DataFrame({"direction": []}, index=bars.index[:0])
    hot = k >= THR
    prev = hot.astype(float).rolling(LOOKBACK, min_periods=1).max().shift(1).fillna(1.0)
    seen = k.notna().astype(float).rolling(LOOKBACK, min_periods=1).sum().shift(1).fillna(0) >= LOOKBACK * 0.5
    hit = hot & (prev == 0) & seen
    return pd.DataFrame({"direction": -1.0}, index=bars.index[hit])
