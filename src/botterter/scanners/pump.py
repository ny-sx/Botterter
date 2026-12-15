"""minute_pump: the confirmed P6 event (hypotheses/minute_pump_signature_short.py, confirm #2 PASSED on 2026-12-15)
detected live, for the fast lane (wiki/methods/fast_lane.md) and the forward ledger.

Event (same thresholds as the hypothesis file; re-implemented here, the agent-owned file is never imported):
  coin listed on Binance >= 90 days (data/listings.parquet `bn_onboard_ms`; coins without a date are skipped),
  mean daily Binance quote volume over the prior 30 full days < $20M (Binance 1h candles),
  a 5-minute move >= +8 % vs BTC (Binance 1m closes) on 5-minute quote volume >= 30x the prior-24 h 5-minute mean.
Every 5-minute window ending in the last `lookback_minutes` is checked (the Binance 1m poll lags up to 5 min and
the scan runs every 15), so a burst between two scans is not missed; the ledger / event refractory (7 d) keeps one
event per coin. direction = +1 (the pump); the hypothesis trades it short (side fade in events.bots).
Binance 1m comes from the collector for HL-universe coins only, which is what the fast lane can trade anyway.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from .base import DAY, Candidate, Scanner, ScanContext, sign_of

REF = "binanceusdm"


def listing_days(data_dir: Path, now_ms: int) -> dict[str, float]:
    """coin -> days since its Binance USD-M listing (NaN-free; coins without a date are absent)."""
    try:
        df = pd.read_parquet(Path(data_dir) / "listings.parquet", columns=["coin", "bn_onboard_ms"])
    except (FileNotFoundError, OSError, ValueError):
        return {}
    df = df.dropna()
    return {str(c): (now_ms - float(t)) / DAY for c, t in zip(df["coin"], df["bn_onboard_ms"])}


def pump_hits(close: pd.DataFrame, qvol: pd.DataFrame, btc: pd.Series, base30: pd.Series, age: dict[str, float],
              cfg: dict, since: pd.Timestamp) -> list[dict]:
    """Windows ending at or after `since` that meet the P6 rule. close / qvol: 1m panels (index UTC minute, columns
    coins), btc: BTC 1m close, base30: coin -> mean daily quote volume over the prior 30 days."""
    out = []
    rel = np.log(close.div(btc, axis=0))
    ex5 = np.exp(rel - rel.shift(5)) - 1
    v5 = qvol.rolling(5, min_periods=5).sum()
    day_min = 1440
    base5 = qvol.rolling(day_min, min_periods=int(day_min * 0.9)).sum().shift(5) / (day_min / 5)
    for c in close.columns:
        if c == "BTC" or age.get(c, 0.0) < cfg["min_listed_days"]:
            continue
        b30 = float(base30.get(c, np.nan))
        if not (b30 > 0 and b30 < cfg["max_mean_day_usd"]):
            continue
        hit = (ex5[c] >= cfg["min_move_vs_btc"]) & (v5[c] >= cfg["min_volume_ratio"] * base5[c]) & (base5[c] > 0)
        hit = hit[hit.index >= since]
        hit = hit[hit.fillna(False).astype(bool)]
        if hit.empty:
            continue
        t = hit.index[-1]
        out.append({"symbol": c, "ts": t, "move": float(ex5.at[t, c]), "ratio": float(v5.at[t, c] / base5.at[t, c]),
                    "v5_usd": float(v5.at[t, c]), "base30_usd": b30, "listed_days": float(age[c])})
    return out


class MinutePumpSignature(Scanner):
    NAME = "minute_pump"
    FAMILY = "other"
    DESCRIPTION = "P6: 5-min +8 % vs BTC on 30x volume in an old (>= 90 d) small (< $20M/day) coin (Binance 1m)"
    DIRECTIONAL = True

    @classmethod
    def direction_of(cls, metrics: dict) -> int:
        return sign_of(metrics.get("move"))           # +1 = the pump; the hypothesis shorts it (fade)

    def scan(self, ctx: ScanContext) -> list[Candidate]:
        c = self.cfg
        close, vol = ctx.close_1m(REF, 26)
        if close.empty or "BTC" not in close.columns:
            return []
        qvol = (vol * close).fillna(0.0)
        h = ctx.query("candles_1h", 24 * 32, exchange=REF, cols="symbol, ts, volume * close as usd")
        if h.empty:
            return []
        day0 = ctx.now_ms // DAY * DAY                    # prior 30 FULL days
        h = h[(h["ts"] < day0) & (h["ts"] >= day0 - 30 * DAY)]
        base30 = h.groupby("symbol")["usd"].sum() / 30.0
        age = listing_days(ctx.data_dir, ctx.now_ms)
        since = pd.Timestamp(ctx.now_ms - int(c["lookback_minutes"]) * 60_000, unit="ms", tz="UTC")
        out = []
        for r in pump_hits(close, qvol, close["BTC"], base30, age, c, since):
            out.append(self.cand(r["symbol"], r["ratio"], f"5-min {r['move']:+.1%} vs BTC on {r['ratio']:.0f}x volume "
                                 f"(${r['v5_usd'] / 1e6:.2f}M in 5 min; 30d mean ${r['base30_usd'] / 1e6:.1f}M/day; "
                                 f"listed {r['listed_days']:.0f} d) at {r['ts']:%H:%M} UTC",
                                 move=r["move"], volume_ratio=r["ratio"], v5_usd=r["v5_usd"],
                                 base30_usd=r["base30_usd"], listed_days=r["listed_days"],
                                 minutes_ago=(ctx.now_ms - r["ts"].value // 1_000_000) / 60_000))
        return out


SCANNERS = [MinutePumpSignature]
