"""Attention burst (A1 at hourly scale, via trade COUNT). A 1-hour move >= 3 % vs BTC on a trade count >= 3x its
7-day hourly average means many new participants just noticed the coin; attention spreads over the next hours
(social feeds, screeners, slower traders) and keeps pushing price the same way. Who loses: liquidity providers and
early faders who treat the burst as noise. Post-hoc origin, stated honestly: retail_frenzy_fade rev 1 (same 2026-12-09
run) showed its FOLLOW side positive (+118 bps @12h, t 1.3); this file drops the trade-size condition to test the
attention reading on its own. The confirmation year is the protection against this being a snooped pattern.
Related but different: B1 volume_spike (1h volume 5x, fade) and the 2026-12-06 HL check (volume spikes, no
follow-through on 200 days of HL 1h bars). Expected: follow over 4-12 h."""
import numpy as np
import pandas as pd

NAME = "trade_burst_follow"
FAMILY = "other"
HORIZONS = [240, 720, 1440]
REFRACTORY_MINUTES = 720
WARMUP_DAYS = 8
CONFIRM = None

H, D7 = 60, 7 * 1440
MOVE = 0.03


def events(bars: pd.DataFrame) -> pd.DataFrame:
    n1 = bars["trades"].rolling(H, min_periods=H).sum()
    n7 = bars["trades"].rolling(D7, min_periods=D7 // 2).sum()
    r = (bars["close"] / bars["close"].shift(H)) - (bars["btc_close"] / bars["btc_close"].shift(H))
    hit = (n1 >= 3 * n7 / (D7 / H)) & (r.abs() >= MOVE)
    return pd.DataFrame({"direction": np.sign(r[hit])}, index=bars.index[hit])
