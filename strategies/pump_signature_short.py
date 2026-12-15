"""Short small coins after a coordinated pump (minute pump-and-dump signature), 3-day hold, BTC-hedged, on HL perps.

hypothesis: minute_pump_signature_short confirm #2 (fixed)
(2026-12-15. Explore 2023-12..2025-12, UNIVERSE all, hourly entry: short @3 d +322 / +483 bps net, t_day 3.72, e 215,
2/2 years, 66 % of coins positive, 779 events / 319 coins, same-age excess +328 bps (t 3.40). Confirmation #2 on the
hidden newest year: PASSED at the fixed bar, e 3.27e5, net +379.5 bps. Pre-registered (horizon, side) = 3 days,
short (follow `direction` = -1). Mechanism memo in hypotheses/minute_pump_signature_short.py.)

Who is on the other side: late chasers (followers, momentum bots, retail) who buy a coordinated burst in a thin coin
while the organisers distribute into them. The burst carries no news; once it is sold, demand falls back to its old
level and the price round-trips over days.

Event (the hypothesis' definition, translated to the hourly bars a strategy can see; no choice made from results):
- The hypothesis fires on a 5-minute move >= +8 % vs BTC with 5-minute Binance quote volume >= 30x its prior-24 h
  5-minute mean. Strategies get 1 h bars (HL 1 m candles are not stored for backtests before 2026-11), so here the
  hour must contain it: Binance hourly high >= 8 % above max(open, previous close), net of BTC's hourly rise, and the
  hour's Binance quote volume >= 2.5x the mean of the previous 24 hours (30 / 12: the least an hour that contains a
  30x five-minute bucket can have). This is wider than the minute event (an hour can reach +8 % without a single
  5-minute burst) and it is stated as the main translation risk.
- Binance 30-day mean daily quote volume before the event day in (0, $20M): the runtime gives 30 days of history, so
  the mean is over the 29 days before the last 24 h, with >= 20 days of bars required.
- Coin listed on Binance USD-M >= 90 days (listing calendar, data/listings.parquet; a listing date is public from
  the listing, so no look-ahead). Coins without a known listing date are skipped.
- One event per coin per 7 days (the hypothesis' refractory).
Position: from the close of the event hour, short the coin on HL with 0.2 of bot capital for 72 bars (3 days, the
pre-registered horizon; the engine's one-bar delay makes the entry ~1 h after the hour, close to the hypothesis'
first-HH:11 entry) and long BTC for the same notional (the hypothesis measures moves vs BTC). At most 1.0 short
gross: with more than 5 concurrent events each is scaled down. Coins without an HL price are not traded.
Data: event detection on Binance reference bars (REF_EXCHANGES), as in the hypothesis; trading and costs on HL.
PARAM_GRID is a single point: the hypothesis fixed every parameter.

Known weaknesses: second-wave squeezes (left tail; median > mean in the explore); thin HL books right after a pump
(the gate's point-in-time slippage charges the coin's tier); the HL backtest window (~7 months) holds few events, and
pump activity rose sharply in 2025 H2 (2/3 of the explored events), so the edge may depend on that regime.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from botterter.backtest.data import MarketData
from botterter.strategy import Strategy


def _onboard() -> dict[str, float]:
    try:
        from botterter.config import load_settings
        from botterter.data.listings import onboard_ms
        return onboard_ms(load_settings().data_dir)
    except Exception:          # listing calendar unreadable: no coin qualifies (fail closed)
        return {}


class PumpSignatureShort(Strategy):
    NAME = "pump_signature_short"
    FAMILY = "other"
    TIMEFRAME = "1h"
    REF_EXCHANGES = ["binanceusdm"]
    PARAM_GRID = {"hold_h": [72]}
    LOOKBACK_BARS = 24 * 30
    D = 24
    MOVE = 0.08             # hourly high vs max(open, previous close), net of BTC's hourly rise
    VOL_X = 2.5             # hour's quote volume vs the mean of the previous 24 hours (30x a 5-min bucket / 12)
    MAX_DAY_USD = 20e6      # Binance 30-day mean daily quote volume before the event day
    MIN_AGE_DAYS = 90
    REFRACTORY_H = 7 * 24
    W = 0.2                 # short weight per event (fraction of bot capital)
    MAX_SHORT = 1.0

    def weights(self, md: MarketData) -> pd.DataFrame:
        D = self.D
        hold = int(self.params["hold_h"])
        cols = md.close.columns
        bn = md.bars("binanceusdm")
        o, h, c, v = (bn[f].reindex(columns=cols) for f in ("open", "high", "close", "volume"))
        btc = bn["close"]["BTC"] if "BTC" in bn["close"].columns else pd.Series(np.nan, index=md.index)
        qv = v * c
        btc_up = (btc / btc.shift(1)).clip(lower=1.0)
        up = (h / np.maximum(o, c.shift(1))).div(btc_up, axis=0) - 1
        base24 = qv.rolling(D, min_periods=D).mean().shift(1)
        day30 = qv.shift(D).rolling(29 * D, min_periods=20 * D).mean() * D
        hit = (up >= self.MOVE) & (qv >= self.VOL_X * base24) & (base24 > 0) & (day30 > 0) & (day30 < self.MAX_DAY_USD)

        onboard = _onboard()
        ts_ms = np.asarray(md.index.asi8 // 1_000_000, dtype=np.int64)
        close_ms = ts_ms + 3_600_000                            # decision at the bar's close
        age_ok = np.zeros(hit.shape, dtype=bool)
        for j, sym in enumerate(cols):
            ob = onboard.get(sym)
            if ob is not None and np.isfinite(ob):
                age_ok[:, j] = (close_ms - ob) >= self.MIN_AGE_DAYS * 86_400_000
        hit_np = hit.fillna(False).to_numpy(dtype=bool) & age_ok

        n, m = hit_np.shape
        hl_ok = md.close.notna().to_numpy()
        remaining = np.zeros(m, dtype=np.int64)                 # bars left in the open position (incl. this one)
        last_event = np.full(m, -10**9, dtype=np.int64)
        short = np.zeros((n, m))
        for t in range(n):
            remaining = np.maximum(remaining - 1, 0)
            for j in np.flatnonzero(hit_np[t]):
                if t - last_event[j] >= self.REFRACTORY_H:
                    last_event[j] = t
                    remaining[j] = hold
            short[t] = np.where((remaining > 0) & hl_ok[t], -self.W, 0.0)
        gross = -short.sum(axis=1)
        scale = np.where(gross > self.MAX_SHORT, self.MAX_SHORT / np.where(gross > 0, gross, 1.0), 1.0)
        short = short * scale[:, None]
        out = pd.DataFrame(short, index=md.index, columns=cols)
        if "BTC" in cols:
            out["BTC"] = out["BTC"] + (-short.sum(axis=1)) * md.close["BTC"].notna().to_numpy()
        return out
