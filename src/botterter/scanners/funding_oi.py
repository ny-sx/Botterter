"""Funding / open-interest scanners (family funding_oi)."""
from __future__ import annotations

import numpy as np
import pandas as pd

from .base import Candidate, Scanner, ScanContext, robust_z, sign_of

APR = 24 * 365
REFS = ("binanceusdm", "bybit")


def _hourly_rate(ctx_df: pd.DataFrame) -> pd.Series:
    return ctx_df["funding_rate"] / ctx_df["funding_interval_h"].replace(0, np.nan).fillna(8.0)


class FundingExtreme(Scanner):
    NAME = "funding_extreme"
    FAMILY = "funding_oi"
    DESCRIPTION = "HL funding extreme in absolute terms AND vs the symbol's own history"
    DIRECTIONAL = True

    @classmethod
    def direction_of(cls, metrics: dict) -> int:
        return sign_of(metrics.get("apr"))          # +1 = longs crowded (paying)

    def scan(self, ctx: ScanContext) -> list[Candidate]:
        c = self.cfg
        live = ctx.latest_ctx("hyperliquid")
        hist = ctx.funding_history("hyperliquid", c["history_days"])
        if live.empty or hist.empty:
            return []
        apr_now = _hourly_rate(live) * APR
        out = []
        for sym, apr in apr_now.dropna().items():
            if abs(apr) < c["min_abs_apr"]:
                continue
            h = hist.loc[hist["symbol"] == sym, "r_h"] * APR
            z = robust_z(apr, h)
            if not np.isfinite(z) or abs(z) < c["min_z"]:
                continue
            payer = "longs" if apr > 0 else "shorts"
            out.append(self.cand(sym, z, f"HL funding {apr:+.0%} APR (z={z:+.1f} vs {c['history_days']}d) — {payer} paying",
                                 apr=apr, z=z, hist_median_apr=float(h.median()),
                                 oi_usd=live.at[sym, "open_interest_usd"], premium=live.at[sym, "premium"]))
        return out


class FundingDivergence(Scanner):
    NAME = "funding_divergence"
    FAMILY = "funding_oi"
    DESCRIPTION = "HL vs Binance/Bybit funding (per-hour normalised) diverges unusually"
    DIRECTIONAL = True

    @classmethod
    def direction_of(cls, metrics: dict) -> int:
        return sign_of(metrics.get("spread_apr"))   # +1 = HL longs pay more than on the CEX

    def scan(self, ctx: ScanContext) -> list[Candidate]:
        c = self.cfg
        hl = ctx.latest_ctx("hyperliquid")
        hl_hist = ctx.funding_history("hyperliquid", 30)
        if hl.empty:
            return []
        hl_h = _hourly_rate(hl)
        best: dict[str, Candidate] = {}
        for ref in REFS:
            rl = ctx.latest_ctx(ref, max_age_minutes=20)
            if rl.empty:
                continue
            ref_h = _hourly_rate(rl)
            ref_hist = ctx.funding_history(ref, 30)
            for sym in hl_h.index.intersection(ref_h.index):
                spread = (hl_h[sym] - ref_h[sym]) * APR
                if not np.isfinite(spread) or abs(spread) < c["min_spread_apr"]:
                    continue
                z = robust_z(spread, self._spread_hist(hl_hist, ref_hist, sym))
                if not np.isfinite(z) or abs(z) < c["min_z"]:
                    continue
                if sym in best and abs(best[sym].score) >= abs(z):
                    continue
                rich = "HL" if spread > 0 else ref
                best[sym] = self.cand(sym, z, f"funding HL {hl_h[sym] * APR:+.0%} vs {ref} {ref_h[sym] * APR:+.0%} APR "
                                      f"(spread {spread:+.0%}, z={z:+.1f}); longs pay more on {rich}",
                                      ref=ref, spread_apr=spread, z=z, hl_apr=hl_h[sym] * APR, ref_apr=ref_h[sym] * APR)
        return list(best.values())

    @staticmethod
    def _spread_hist(hl_hist: pd.DataFrame, ref_hist: pd.DataFrame, sym: str) -> pd.Series:
        """Historical (HL - CEX) per-hour funding spread, APR, at each HL settlement.
        The CEX rate used is the last one settled at or before that HL hour."""
        a = hl_hist.loc[hl_hist["symbol"] == sym, ["ts", "r_h"]].sort_values("ts")
        b = ref_hist.loc[ref_hist["symbol"] == sym, ["ts", "r_h"]].sort_values("ts")
        if len(a) < 10 or len(b) < 3:
            return pd.Series(dtype=float)
        m = pd.merge_asof(a, b, on="ts", direction="backward", suffixes=("_hl", "_ref")).dropna()
        return (m["r_h_hl"] - m["r_h_ref"]) * APR


def _resampled(hist: pd.DataFrame, field: str, rule: str = "5min") -> pd.DataFrame:
    w = hist.pivot_table(index="ts", columns="symbol", values=field, aggfunc="last")
    w.index = pd.to_datetime(w.index, unit="ms", utc=True)
    return w.resample(rule).last().ffill()


class OISurge(Scanner):
    NAME = "oi_surge"
    FAMILY = "funding_oi"
    DESCRIPTION = "HL open interest changes abnormally fast (with price context)"
    DIRECTIONAL = True

    @classmethod
    def direction_of(cls, metrics: dict) -> int:
        return sign_of(metrics.get("price_change"))  # follow = momentum, fade = reversal

    def scan(self, ctx: ScanContext) -> list[Candidate]:
        c = self.cfg
        hist = ctx.ctx_history("hyperliquid", 72)
        if hist.empty:
            return []
        oi = _resampled(hist, "open_interest_usd")
        px = _resampled(hist, "mark")
        n = int(c["window_hours"] * 12)  # 5-minute steps
        if len(oi) <= n + 10:
            return []
        chg = oi / oi.shift(n) - 1
        pchg = px / px.shift(n) - 1
        out = []
        for sym in oi.columns:
            s = chg[sym].dropna()
            if len(s) < 12 or oi[sym].iloc[-1] < c["min_oi_usd"]:
                continue
            x = s.iloc[-1]
            if abs(x) < c["min_abs_change"]:
                continue
            z = robust_z(x, s.iloc[:-1])
            if not np.isfinite(z) or abs(z) < c["min_z"]:
                continue
            p = pchg[sym].iloc[-1]
            regime = {(True, True): "new longs (OI↑ price↑)", (True, False): "new shorts (OI↑ price↓)",
                      (False, True): "short covering (OI↓ price↑)", (False, False): "long liquidation (OI↓ price↓)"}[(x > 0, p > 0)]
            out.append(self.cand(sym, z, f"OI {x:+.1%} in {c['window_hours']}h, price {p:+.1%} — {regime} (z={z:+.1f})",
                                 oi_change=x, price_change=p, z=z, oi_usd=oi[sym].iloc[-1], history_points=len(s)))
        return out


class LiquidationProxy(Scanner):
    NAME = "liquidation_proxy"
    FAMILY = "listing_event"
    DESCRIPTION = "sharp price move with simultaneous OI drop = forced liquidations (often overshoot)"
    DIRECTIONAL = True

    @classmethod
    def direction_of(cls, metrics: dict) -> int:
        return sign_of(metrics.get("price_move"))    # fade = the overshoot-reversion hypothesis

    def scan(self, ctx: ScanContext) -> list[Candidate]:
        c = self.cfg
        hist = ctx.ctx_history("hyperliquid", 2)
        if hist.empty:
            return []
        oi = _resampled(hist, "open_interest", "1min")
        px = _resampled(hist, "mark", "1min")
        n = int(c["window_minutes"])
        if len(px) <= n:
            return []
        move = px.iloc[-1] / px.iloc[-1 - n] - 1
        oid = oi.iloc[-1] / oi.iloc[-1 - n] - 1
        out = []
        for sym in px.columns:
            m, d = move.get(sym), oid.get(sym)
            if not (np.isfinite(m) and np.isfinite(d)):
                continue
            if abs(m) >= c["min_abs_move"] and d <= -c["min_oi_drop"]:
                score = abs(m) / c["min_abs_move"] * (-d) / c["min_oi_drop"]
                side = "long" if m < 0 else "short"
                out.append(self.cand(sym, score, f"{side} liquidation cascade? price {m:+.1%}, OI {d:+.1%} in {n}m",
                                     price_move=m, oi_change=d))
        return out


SCANNERS = [FundingExtreme, FundingDivergence, OISurge, LiquidationProxy]
