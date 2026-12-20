"""Price / volume scanners: cross-venue basis, volume spikes, lead-lag, new listings."""
from __future__ import annotations

import numpy as np
import pandas as pd

from .base import DAY, Candidate, Scanner, ScanContext, robust_z, sign_of


class BasisDivergence(Scanner):
    NAME = "basis_divergence"
    FAMILY = "lead_lag"
    DESCRIPTION = "HL price dislocated from Binance beyond its usual basis"
    DIRECTIONAL = True

    @classmethod
    def direction_of(cls, metrics: dict) -> int:
        return sign_of(metrics.get("basis_bps"))     # +1 = HL rich; fade = convergence

    def scan(self, ctx: ScanContext) -> list[Candidate]:
        c = self.cfg
        hl, hl_vol = ctx.close_1m("hyperliquid", 72)
        bn, bn_vol = ctx.close_1m("binanceusdm", 72)
        if hl.empty or bn.empty:
            return []
        cols = hl.columns.intersection(bn.columns)
        basis = (hl[cols] / bn[cols].reindex(hl.index) - 1) * 1e4  # bps
        # 2026-12-20 auto-fix: a no-trade bar's close is the last trade's price, not today's, so a thin
        # (e.g. OI-capped) coin showed a fake basis against a moving Binance (PNUT, #2342). Use traded bars only.
        traded = (hl_vol.reindex(index=basis.index, columns=cols).fillna(0) > 0) \
            & (bn_vol.reindex(index=basis.index, columns=cols).fillna(0) > 0)
        basis = basis.where(traded)
        w = int(c["window_minutes"])
        out = []
        for sym in cols:
            s = basis[sym].dropna()
            if len(s) < w + 60:
                continue
            recent = s.iloc[-w:].mean()
            if abs(recent) < c["min_abs_bps"]:
                continue
            hist = s.iloc[:-w].rolling(w).mean().dropna().iloc[::w]  # non-overlapping window means
            z = robust_z(recent, hist)
            if not np.isfinite(z) or abs(z) < c["min_z"]:
                continue
            rich = "rich" if recent > 0 else "cheap"
            out.append(self.cand(sym, z, f"HL {rich} vs Binance by {recent:+.0f} bps ({w}m avg; usual {hist.median():+.0f}, z={z:+.1f})",
                                 basis_bps=recent, usual_bps=float(hist.median()), z=z))
        return out


class VolumeSpike(Scanner):
    NAME = "volume_spike"
    FAMILY = "listing_event"
    DESCRIPTION = "HL notional volume burst vs its own recent baseline"
    DIRECTIONAL = True

    @classmethod
    def direction_of(cls, metrics: dict) -> int:
        return sign_of(metrics.get("price_move"))

    def scan(self, ctx: ScanContext) -> list[Candidate]:
        c = self.cfg
        close, vol = ctx.close_1m("hyperliquid", 72)
        if close.empty:
            return []
        usd = (vol * close).fillna(0.0)
        w = int(c["window_minutes"])
        if len(usd) < w * 8:
            return []
        recent = usd.iloc[-w:].sum()
        base = usd.iloc[:-w].rolling(w).sum().iloc[::w].median()
        move = close.iloc[-1] / close.iloc[-w - 1] - 1
        out = []
        for sym in usd.columns:
            r, b = recent[sym], base.get(sym, np.nan)
            if not (b and np.isfinite(b)) or r < c["min_usd"]:
                continue
            ratio = r / b
            if ratio >= c["min_ratio"]:
                out.append(self.cand(sym, ratio, f"volume ×{ratio:.1f} vs baseline (${r / 1e6:.2f}M in {w}m), price {move[sym]:+.1%}",
                                     ratio=ratio, window_usd=r, baseline_usd=b, price_move=move[sym]))
        return out


class LeadLag(Scanner):
    NAME = "lead_lag"
    FAMILY = "lead_lag"
    DESCRIPTION = "Binance 1m returns predict HL's next-minute return (HL lags)"

    def scan(self, ctx: ScanContext) -> list[Candidate]:
        c = self.cfg
        hl, hl_vol = ctx.close_1m("hyperliquid", c["lookback_hours"])
        bn, _ = ctx.close_1m("binanceusdm", c["lookback_hours"])
        if hl.empty or bn.empty:
            return []
        cols = hl.columns.intersection(bn.columns)
        idx = hl.index.intersection(bn.index)
        rh = hl.loc[idx, cols].pct_change(fill_method=None)
        rb = bn.loc[idx, cols].pct_change(fill_method=None)
        traded = hl_vol.reindex(index=idx, columns=cols).fillna(0) > 0  # stale (no-trade) bars fake a lag
        out = []
        for sym in cols:
            m = traded[sym] & traded[sym].shift(1, fill_value=False)
            y, x0, x1 = rh[sym][m], rb[sym][m], rb[sym].shift(1)[m]
            ok = y.notna() & x0.notna() & x1.notna()
            if ok.sum() < 300:
                continue
            lag = float(np.corrcoef(x1[ok], y[ok])[0, 1])
            same = float(np.corrcoef(x0[ok], y[ok])[0, 1])
            if not (np.isfinite(lag) and np.isfinite(same)) or same <= 0:
                continue
            if lag >= c["min_lag_corr"] and lag / same >= c["min_lag_ratio"]:
                out.append(self.cand(sym, lag * 10, f"HL lags Binance: corr(BN[t-1], HL[t])={lag:.2f} vs same-minute {same:.2f} "
                                     f"({int(ok.sum())} bars, {1 - traded[sym].mean():.0%} no-trade bars; may be stale "
                                     f"last-trade prices in thin minutes — verify with L2 mid before trusting)",
                                     lag_corr=lag, same_corr=same, n=int(ok.sum()), no_trade_frac=1 - float(traded[sym].mean())))
        return out


class NewListing(Scanner):
    NAME = "new_listing"
    FAMILY = "listing_event"
    DESCRIPTION = "coin recently listed on HL (first 1h bar within lookback)"
    DIRECTIONAL = True

    @classmethod
    def direction_of(cls, metrics: dict) -> int:
        return 1                                     # follow = long the new listing

    def scan(self, ctx: ScanContext) -> list[Candidate]:
        """Listing time = the first hourly `universe` snapshot (every HL asset, not only the collected ones) that
        contains the coin. Until 2026-12-11 it was the coin's first collected 1h bar, which also fired for old coins
        that merely entered the volume-filtered universe or were backfilled (68 false hits after a collector
        restart). Coins already present in the first snapshot day are never new."""
        c = self.cfg
        seen = ctx.query("universe", 24 * 215, exchange="hyperliquid",
                         cols="symbol, min(ts) as first_ts", sql_tail="group by symbol")
        if seen.empty:
            return []
        history_start = seen["first_ts"].min()
        usd = ctx.query("candles_1h", 24 * (c["lookback_days"] + 1), exchange="hyperliquid",
                        cols="symbol, sum(volume * close) as usd", sql_tail="group by symbol")
        usd = usd.set_index("symbol")["usd"] if not usd.empty else pd.Series(dtype=float)
        df = seen.assign(usd=seen["symbol"].map(usd).fillna(0.0))
        out = []
        for r in df.itertuples():
            age_days = (ctx.now_ms - r.first_ts) / DAY
            if age_days > c["lookback_days"] or r.first_ts <= history_start + DAY:
                continue
            out.append(self.cand(r.symbol, 1.0 / (age_days + 0.5), f"listed on HL {age_days:.1f} days ago, "
                                 f"${r.usd / 1e6:.1f}M traded since", age_days=age_days, usd_since_listing=r.usd))
        return out


SCANNERS = [BasisDivergence, VolumeSpike, LeadLag, NewListing]
