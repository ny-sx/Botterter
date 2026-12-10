r"""Capitulation at the range low: a coin closes an hour at a NEW 90-day low, has fallen >= 10 points more than BTC
over 24 h, on 24 h quote volume >= 3x its prior 30-day daily mean (a selling climax). Buy it (BTC-hedged), hold 3 days.
Event file, extended universe (every Binance USDT perp incl. delisted ones), entry hourly.

Mechanism (new angle on F1/F5, coin-specific and slow). A break of the 90-day range low triggers a cluster of
price-insensitive sellers at once: stop-losses parked under the obvious multi-month support, margin calls on spot-margin
and perp longs, and holders who "give up" (disposition-effect capitulation once the loss looks permanent). The volume
climax is the footprint of that forced, one-off supply. Whoever buys it supplies liquidity at the worst moment and should
be paid a premium as the forced supply dries up over the next days.
Who loses: stop-loss and margin-called sellers and capitulating holders at the low.
How it differs from earlier tests: `liq_overshoot` (15-minute moves with OI drop), `squeeze_exhaustion` (4 h, both
directions) and `crash_overshoot_rebound` (market-wide BTC crash days) are fast or market-wide; this is a single coin
breaking a multi-month low on climax volume, held for days. `lottery_fade` was the up-side (pumps).
Universe "all" on purpose: a long after a collapse measured only on surviving coins is survivorship-optimistic, so the
delisted coins must be in the sample. The long side also fights the alt bleed vs BTC, so a positive result is
conservative in that respect.
Thresholds before looking (round numbers): 90-day low (prior 90 d of hourly closes, current hour excluded), 24 h excess
return <= -10 %, 24 h quote volume >= 3x the prior 30-day daily mean, coin listed >= 120 days (so the 90-day low is a
real range and not the listing dump); one event per coin per 3 days.
"""
import numpy as np
import pandas as pd

NAME = "capitulation_low_long"
FAMILY = "other"
UNIVERSE = "all"
ENTRY = "hourly"
HORIZONS = [1440, 4320, 10080]
REFRACTORY_MINUTES = 3 * 1440
WARMUP_DAYS = 92
CONFIRM = {"horizon": 4320, "side": "follow"}   # follow = long the capitulating coin
MECHANISM = {
    "counterparty": "stop-loss orders under the multi-month low, margin-called longs and capitulating holders who sell "
                    "a coin breaking its 90-day low on climax volume",
    "why_they_lose": "their selling is forced or emotional and concentrated in a few hours; the price concession is a "
                     "liquidity premium that reverts once the one-off supply is absorbed",
    "why_not_arbitraged": "catching a coin at a fresh multi-month low is career and drawdown risk; on small coins the "
                          "size is too small for funds, and providers are scarce exactly at the climax",
    "cost_budget_bps": "HL taker on thin coins ~25-40 bps round trip + 3 d funding (usually received after a dump); "
                       "needs gross > 80 bps at 3 d",
    "kill_rule": "confirm-year mean <= 0 at 3 d, or the forward ledger mean <= 0 after 50 HL events",
}
H = 60


def events(bars: pd.DataFrame) -> pd.DataFrame:
    empty = pd.DataFrame({"direction": pd.Series(dtype=int)})
    c = bars["close"].resample("1h").last()
    b = bars["btc_close"].resample("1h").last()
    qv = bars["quote_volume"].resample("1h").sum(min_count=1)
    if len(c) < 100 * 24:
        return empty
    low90 = c.rolling(90 * 24, min_periods=80 * 24).min().shift(1)
    exc24 = (c / c.shift(24) - 1) - (b / b.shift(24) - 1)
    v24 = qv.rolling(24, min_periods=20).sum()
    vbase = qv.rolling(30 * 24, min_periods=20 * 24).sum().shift(24) / 30
    age = bars["listed_days"].resample("1h").last() if "listed_days" in bars else pd.Series(np.nan, index=c.index)
    cond = (c < low90) & (exc24 <= -0.10) & (v24 >= 3 * vbase) & (age.fillna(0) >= 120)
    cond = cond.fillna(False)
    if not cond.any():
        return empty
    # decision at the close of the hour's last 1m bar
    dec = cond.index[cond.to_numpy()] + pd.Timedelta(minutes=H - 1)
    dec = dec[dec.isin(bars.index)]
    if len(dec) == 0:
        return empty
    return pd.DataFrame({"direction": 1}, index=dec)
