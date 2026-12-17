"""Wallet scanners: Hyperliquid public trades carry both counterparties' addresses."""
from __future__ import annotations

import numpy as np

from .base import HOUR, Candidate, Scanner, ScanContext, noise_floor, sign_of
from ..data.query import range_sql


class WalletMarkout(Scanner):
    NAME = "wallet_markout"
    FAMILY = "wallet"
    DESCRIPTION = "taker addresses whose orders are consistently followed by favourable price moves"

    def scan(self, ctx: ScanContext) -> list[Candidate]:
        c = self.cfg
        end = ctx.now_ms
        start = end - int(c["lookback_hours"] * HOUR)
        h = int(c["horizon_minutes"]) * 60_000
        trades = range_sql(ctx.data_dir, "trades", start, end, "hyperliquid")
        candles = range_sql(ctx.data_dir, "candles", start, end + h + 120_000, "hyperliquid")
        if trades is None or candles is None:
            return []
        # Markout is measured from the close of the minute in which the order traded (so the order's own
        # price impact is excluded) to the close `h` later. Orders of one taker/symbol inside the same
        # h-long bucket share the same future move, so they are merged into one observation first —
        # otherwise overlapping samples inflate the t-stat.
        # Staged through temp tables: as one big CTE query DuckDB picks a ~300x slower plan.
        con = ctx.con
        con.execute(f"create or replace temp table _wm_cd as select symbol, ts, close from {candles} c0")
        con.execute(f"""
            create or replace temp table _wm_b as
            select case when side = 'B' then buyer else seller end as taker, symbol,
                   (ts // {h}) * {h} as bucket,
                   sum(case when side = 'B' then 1 else -1 end * px * sz) as signed_notional,
                   sum(px * sz) as notional,
                   cast((max(ts) // 60000) * 60000 as bigint) as ref_ts,
                   cast((max(ts) // 60000) * 60000 + {h} as bigint) as fut_ts
            from {trades} t group by 1, 2, 3""")
        df = con.execute(f"""
            with marked as (
                select b.taker, b.symbol, b.notional,
                       sign(b.signed_notional) * (f.close / r.close - 1) * 1e4 as mo_bps
                from _wm_b b
                join _wm_cd r on r.symbol = b.symbol and r.ts = b.ref_ts
                join _wm_cd f on f.symbol = b.symbol and f.ts = b.fut_ts
                where b.signed_notional <> 0)
            select taker, count(*) as n, sum(notional) as notional,
                   avg(mo_bps) as mo_mean, stddev_samp(mo_bps) as mo_sd,
                   sum(mo_bps * notional) / sum(notional) as mo_wavg,
                   mode(symbol) as top_symbol, count(distinct symbol) as n_symbols
            from marked group by taker
            having count(*) >= {int(c['min_trades'])} and sum(notional) >= {float(c['min_notional_usd'])}
        """).df()
        con.execute("drop table if exists _wm_cd; drop table if exists _wm_b")
        out = []
        for r in df.itertuples():
            if not r.mo_sd or not np.isfinite(r.mo_sd) or r.mo_sd <= noise_floor(r.mo_mean):
                continue                          # identical markouts: float-noise sd would give an absurd t
            t = r.mo_mean / (r.mo_sd / np.sqrt(r.n))
            if t < c["min_t"]:
                continue
            out.append(self.cand(
                f"wallet:{r.taker}", t,
                f"{r.taker[:10]}… {r.n} independent {c['horizon_minutes']}m windows, ${r.notional / 1e6:.2f}M taker, "
                f"post-impact markout {r.mo_mean:+.1f} bps avg (t={t:.1f}); mostly {r.top_symbol} ({r.n_symbols} coins)",
                address=r.taker, n_windows=int(r.n), notional_usd=r.notional, markout_bps=r.mo_mean,
                markout_wavg_bps=r.mo_wavg, t=t, top_symbol=r.top_symbol, n_symbols=int(r.n_symbols)))
        return out


ZERO_HASH = "0x" + "0" * 64


class TwapFlow(Scanner):
    """Hyperliquid TWAP orders execute as one taker slice every ~30 s. Slices are not user-signed transactions, so
    their fills carry the all-zero hash in the public trade feed (inferred from the data, 2026-12-11: ~10% of fills,
    one address trading one side for minutes to hours). A TWAP that is still running is predictable flow: the hit
    says "this coin has one-sided TWAP pressure right now", direction = the TWAP's side. The forward ledger tests
    follow (front-run the rest of the order) and fade (the pressure ends and the price reverts).
    Caveats: a TWAP can be cancelled at any time and its total size is not public; someone can start one to bait
    followers (the source idea's author lost to exactly that). Thin books move most, so the hit records the TWAP's
    share of the coin's volume."""
    NAME = "twap_flow"
    FAMILY = "wallet"
    DESCRIPTION = "running one-sided TWAP order flow (zero-hash taker slices) that is large vs the coin's volume"
    DIRECTIONAL = True

    @classmethod
    def direction_of(cls, metrics: dict) -> int:
        return sign_of(metrics.get("net_usd"))          # +1 = TWAP buying

    def scan(self, ctx: ScanContext) -> list[Candidate]:
        c = self.cfg
        end = ctx.now_ms
        start = end - int(float(c["window_minutes"]) * 60_000)
        trades = range_sql(ctx.data_dir, "trades", start, end, "hyperliquid")
        if trades is None:
            return []
        df = ctx.con.execute(f"""
            with t as (select symbol, ts, px * sz as usd, side,
                              case when side = 'B' then buyer else seller end as taker,
                              hash = '{ZERO_HASH}' as twap
                       from {trades} t0 where ts >= {start} and ts <= {end}),
            vol as (select symbol, sum(usd) as coin_usd from t group by 1),
            tw as (select symbol, taker,
                          sum(case when side = 'B' then usd else -usd end) as signed_usd, sum(usd) as usd,
                          count(distinct ts // 60000) as active_min, max(ts) as last_ts, count(*) as fills
                   from t where twap and taker is not null group by 1, 2)
            select tw.*, vol.coin_usd from tw join vol using (symbol)""").df()
        if df.empty:
            return []
        df = df[(df["active_min"] >= int(c["min_active_minutes"]))
                & (df["signed_usd"].abs() >= float(c["min_one_sided"]) * df["usd"])
                & (df["last_ts"] >= end - int(float(c["max_idle_minutes"]) * 60_000))]
        out = []
        for sym, g in df.groupby("symbol"):
            net = float(g["signed_usd"].sum())
            coin_usd = float(g["coin_usd"].iloc[0])
            share = abs(net) / coin_usd if coin_usd > 0 else 0.0
            if abs(net) < float(c["min_usd"]) or share < float(c["min_share"]):
                continue
            top = g.loc[g["usd"].idxmax()]
            side = "buy" if net > 0 else "sell"
            out.append(self.cand(
                sym, 100 * share,
                f"TWAP {side} ${abs(net) / 1e3:,.0f}k over {c['window_minutes']}m = {share:.0%} of {sym} volume "
                f"({len(g)} address{'es' if len(g) > 1 else ''}, top {str(top['taker'])[:10]}…, "
                f"{int(top['active_min'])} active min)",
                net_usd=net, share=share, coin_usd=coin_usd, n_addresses=int(len(g)),
                top_address=str(top["taker"]), top_active_min=int(top["active_min"])))
        return out


SCANNERS = [WalletMarkout, TwapFlow]
