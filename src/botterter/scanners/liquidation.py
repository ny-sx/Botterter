"""Liquidation-surface scanners from the top-100 HL accounts' positions (H1 / H1b, added 2026-12-15).

Forced flow at known prices: HL liquidates at the mark price with market orders (above $100k in 20 % steps with a 30 s
cooldown, wiki/markets/hyperliquid.md). The `positions` dataset holds the liquidation price of every position of the
largest accounts every 15 min, so the flow that a move would force into the book is visible in advance.

Density D = liquidation notional within `band` of the mark ÷ the coin's median hourly traded notional (last 24 h).
The H1b memo first proposed L2 depth within 1 % as the denominator, but our L2 snapshots span a median 0.05 % of
price (20 levels at 5 significant figures), so depth over 1 % is not observable; hourly volume is used instead.
This was decided before any outcome was seen.

  liq_cluster          an untouched cluster near the mark: direction = the way a cascade would push the price
                       (+1 = shorts' liquidations above the mark). follow = into the cluster (H1b a).
  liq_cluster_cleared  a cluster that stood an hour ago, which the price reached and whose notional has since
                       fallen by `min_drop`: direction = the clearing move. fade = the H1b (b) reversal.
Both are directional; the forward ledger tests follow and fade at every horizon.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .base import HOUR, Candidate, Scanner, ScanContext, sign_of

ROUND_MS = 15 * 60_000


def _rounds(ctx: ScanContext, hours: float) -> pd.DataFrame:
    """Positions with a liquidation price, tagged by their 15-minute polling round (newest round last)."""
    def load():
        df = ctx.query("positions", hours, exchange="hyperliquid",
                       cols="ts, address, symbol, szi, liquidation_px",
                       sql_tail="where liquidation_px is not null and liquidation_px > 0 and szi <> 0")
        if not df.empty:
            df["round"] = df["ts"] // ROUND_MS
        return df
    return ctx.cached(("liq_positions", hours), load)


def complete_round(pos: pd.DataFrame, min_share: float = 0.8) -> int | None:
    """Newest polling round that holds at least `min_share` of the usual number of accounts (the newest round may
    still be in progress: its unpolled accounts would look like closed positions)."""
    if pos.empty:
        return None
    n = pos.groupby("round")["address"].nunique().sort_index()
    ok = n[n >= min_share * n.median()]
    return int(ok.index.max()) if not ok.empty else None


def _hourly_volume(ctx: ScanContext) -> pd.Series:
    def load():
        df = ctx.query("candles", 24, exchange="hyperliquid", cols="symbol, ts // 3600000 as h, "
                       "sum(volume * close) as usd", sql_tail="group by 1, 2")
        return df.groupby("symbol")["usd"].median() if not df.empty else pd.Series(dtype=float)
    return ctx.cached("liq_hourly_volume", load)


def side_notional(pos: pd.DataFrame, mark: float, band: float) -> tuple[float, float, int, int, float, float]:
    """(shorts' liquidation notional in (mark, mark·(1+band)], longs' in [mark·(1−band), mark), account counts,
    notional-weighted liquidation prices) for one coin's positions."""
    notional = pos["szi"].abs() * pos["liquidation_px"]
    up = (pos["szi"] < 0) & (pos["liquidation_px"] > mark) & (pos["liquidation_px"] <= mark * (1 + band))
    dn = (pos["szi"] > 0) & (pos["liquidation_px"] < mark) & (pos["liquidation_px"] >= mark * (1 - band))
    def wpx(m):
        return float((pos.loc[m, "liquidation_px"] * notional[m]).sum() / notional[m].sum()) if m.any() else np.nan
    return (float(notional[up].sum()), float(notional[dn].sum()), int(pos.loc[up, "address"].nunique()),
            int(pos.loc[dn, "address"].nunique()), wpx(up), wpx(dn))


class LiqCluster(Scanner):
    NAME = "liq_cluster"
    FAMILY = "wallet"
    DESCRIPTION = "top-100 accounts' liquidation notional near the mark is large vs the coin's hourly volume"
    DIRECTIONAL = True

    @classmethod
    def direction_of(cls, metrics: dict) -> int:
        return sign_of(metrics.get("side"))           # +1 = shorts' liquidations above (a cascade pushes up)

    def scan(self, ctx: ScanContext) -> list[Candidate]:
        c = self.cfg
        pos = _rounds(ctx, 1.5)
        live = ctx.latest_ctx("hyperliquid")
        if pos.empty or live.empty:
            return []
        last = complete_round(pos)
        if last is None or (ctx.now_ms // ROUND_MS) - last > 3:        # stale: positions collector not running
            return []
        pos = pos[pos["round"] == last]
        hv = _hourly_volume(ctx)
        out = []
        for sym, g in pos.groupby("symbol"):
            if sym not in live.index or not (hv.get(sym, 0) > 0):
                continue
            mark = float(live.at[sym, "mark"])
            up, dn, n_up, n_dn, px_up, px_dn = side_notional(g, mark, float(c["band"]))
            side, notional, n, px = (1, up, n_up, px_up) if up >= dn else (-1, dn, n_dn, px_dn)
            d = notional / float(hv[sym])
            if notional < c["min_usd"] or d < c["min_density"]:
                continue
            where = "above" if side > 0 else "below"
            who = "shorts" if side > 0 else "longs"
            out.append(self.cand(sym, d, f"${notional / 1e6:.1f}M of top-account {who}' liquidations within "
                                 f"{c['band']:.0%} {where} the mark ({n} accounts, {d:.2f}x hourly volume)",
                                 side=side, liq_usd=notional, density=d, n_accounts=n, liq_px=px, mark=mark,
                                 dist_bps=(px / mark - 1) * 1e4, hour_volume_usd=float(hv[sym]),
                                 other_side_usd=dn if side > 0 else up))
        return out


class LiqClusterCleared(Scanner):
    NAME = "liq_cluster_cleared"
    FAMILY = "wallet"
    DESCRIPTION = "a liquidation cluster of the top-100 accounts was reached and has mostly gone (cleared)"
    DIRECTIONAL = True

    @classmethod
    def direction_of(cls, metrics: dict) -> int:
        return sign_of(metrics.get("side"))           # the clearing move: +1 = shorts squeezed up

    def scan(self, ctx: ScanContext) -> list[Candidate]:
        c = self.cfg
        lb = int(c["lookback_rounds"])
        pos = _rounds(ctx, (lb + 2) * 0.25)
        close, _ = ctx.close_1m("hyperliquid", 2)
        if pos.empty or close.empty:
            return []
        last = complete_round(pos)
        if last is None or (ctx.now_ms // ROUND_MS) - last > 3:
            return []
        now = pos[pos["round"] == last]
        # only accounts polled in both rounds: an account that left the top-100 list (or closed everything) is
        # unknown, not cleared
        prev = pos[(pos["round"] == last - lb) & pos["address"].isin(set(now["address"]))]
        if prev.empty:
            return []
        t_prev = pd.to_datetime((last - lb) * ROUND_MS, unit="ms", utc=True)
        hv = _hourly_volume(ctx)
        out = []
        for sym, g in prev.groupby("symbol"):
            if sym not in close.columns or not (hv.get(sym, 0) > 0):
                continue
            path = close[sym].loc[t_prev:].dropna()
            before = close[sym].loc[:t_prev].dropna()
            if path.empty or before.empty:
                continue
            mark0 = float(before.iloc[-1])
            up, dn, n_up, n_dn, px_up, px_dn = side_notional(g, mark0, float(c["band"]))
            for side, notional, px in ((1, up, px_up), (-1, dn, px_dn)):
                if notional < c["min_usd"] or notional / float(hv[sym]) < c["min_density"]:
                    continue
                reached = path.max() >= px if side > 0 else path.min() <= px
                if not reached:
                    continue
                lo, hi = (mark0, mark0 * (1 + c["band"])) if side > 0 else (mark0 * (1 - c["band"]), mark0)
                gn = now[now["symbol"] == sym]
                m = ((gn["szi"] < 0) if side > 0 else (gn["szi"] > 0)) & gn["liquidation_px"].between(lo, hi)
                left = float((gn.loc[m, "szi"].abs() * gn.loc[m, "liquidation_px"]).sum())
                drop = 1 - left / notional
                if drop < c["min_drop"]:
                    continue
                move = float(path.iloc[-1] / mark0 - 1)
                who = "shorts" if side > 0 else "longs"
                out.append(self.cand(sym, drop * notional / float(hv[sym]),
                                     f"top-account {who}' liquidation cluster ${notional / 1e6:.1f}M at "
                                     f"{(px / mark0 - 1):+.2%} was reached; {drop:.0%} of it gone, price {move:+.2%} "
                                     f"since", side=side, liq_usd=notional, drop=drop, liq_px=px, mark_before=mark0,
                                     move=move, density=notional / float(hv[sym])))
        return out


SCANNERS = [LiqCluster, LiqClusterCleared]
