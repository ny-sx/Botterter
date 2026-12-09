"""Stalled big move (B4 lottery demand / F1 squeeze, with exhaustion confirmed). The previous run found that fading
coins up >= 15 % vs BTC in 24 h wins on a typical event (hit 56 %, median +80 bps @12h) but a few squeezes that are
STILL RUNNING carry huge losses. Mechanism: the reversal comes when the marginal chaser is exhausted; a move that
keeps printing new highs still has buyers (or shorts being liquidated). So fade only moves that have stalled: the
24h move vs BTC is >= 15 % (either direction) and no new 24h extreme was printed in the last 4 hours. Who loses:
late chasers who bought the top / sold the bottom after the move stopped. A new condition from the mechanism
(exhaustion), fixed before looking, not a threshold tweak of lottery_fade. Expected: fade over 4-24 h.
Survivorship: fading dumps = buying collapses, optimistic (delisted coins missing)."""
import numpy as np
import pandas as pd

NAME = "stalled_pump_fade"
FAMILY = "other"
HORIZONS = [240, 720, 1440]
REFRACTORY_MINUTES = 1440
WARMUP_DAYS = 2
CONFIRM = None

W = 1440
STALL = 240
JUMP = 0.15


def events(bars: pd.DataFrame) -> pd.DataFrame:
    c = bars["close"]
    r = (c / c.shift(W)) - (bars["btc_close"] / bars["btc_close"].shift(W))
    hi24, lo24 = bars["high"].rolling(W, min_periods=W).max(), bars["low"].rolling(W, min_periods=W).min()
    hi4, lo4 = bars["high"].rolling(STALL, min_periods=STALL).max(), bars["low"].rolling(STALL, min_periods=STALL).min()
    up = (r >= JUMP) & (hi4 < hi24)
    dn = (r <= -JUMP) & (lo4 > lo24)
    d = pd.Series(np.where(up, 1, np.where(dn, -1, 0)), index=bars.index)
    d = d[d != 0]
    return pd.DataFrame({"direction": d})
