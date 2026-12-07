"""Wallet scanners: Hyperliquid public trades carry both counterparties' addresses."""
from __future__ import annotations

import numpy as np

from .base import HOUR, Candidate, Scanner, ScanContext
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
            if not r.mo_sd or not np.isfinite(r.mo_sd) or r.mo_sd <= 0:
                continue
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


SCANNERS = [WalletMarkout]
