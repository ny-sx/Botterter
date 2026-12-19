"""New-listing monitor (2026-12-15, edge report idea 5 "nobody is here yet"): what the first days of an HL listing
look like to a trader, recorded before any hypothesis is written.

Only 5 HL listings fall inside our early data, so listing-drift hypotheses cannot be tested yet. This report
accumulates the conditions instead, per listing and per day since listing, for the first `days` days:
  spread (L2 snapshots), |mark − oracle| (median, p95, share of time and longest run above the cost),
  hourly funding (max |rate|), traded volume and OI.
It shows no forward returns on purpose: the conditions decide whether an execution idea (limit orders inside the
spread, divergence convergence) is worth a pre-registered event bot; outcomes stay with the forward ledger.

Listing time = first hourly `universe` snapshot that contains the coin (as the new_listing scanner) and does not
mark it delisted (2026-12-20 auto-fix: HIP-3 halted slots). The collector
keeps new listings in its universe for `universe.new_listing_days` whatever their volume (collectors/universe.py).
Refreshed by the daily bulk update; `botterter newlistings` runs it on demand.

Venues: the main HL perp dex ("hyperliquid", market_ctx every 60 s, 1m candles) and HIP-3 builder dexes ("hip3",
collectors/hip3.py: market_ctx every 5 min, no candles, so volume = the 24 h volume reported at the day's end).
"""
from __future__ import annotations

import time
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

from ..config import PROJECT_ROOT, load_settings
from ..data.query import range_sql

DAY = 86_400_000
REPORT = PROJECT_ROOT / "reports" / "new_listings.md"
VENUES = (("hyperliquid", "Main HL perp dex", "2026-12-11"), ("hip3", "HIP-3 builder dexes", "2026-12-15"))


def listings(con, data_dir: Path, now_ms: int, lookback_days: float, exchange: str = "hyperliquid") -> pd.DataFrame:
    src = range_sql(data_dir, "universe", now_ms - int(lookback_days * DAY) - 400 * DAY, now_ms, exchange)
    if src is None:
        return pd.DataFrame(columns=["symbol", "first_ts"])
    # 2026-12-20 auto-fix: listing time = first snapshot where the coin is NOT delisted. HIP-3 deployers register
    # assets as delisted (halted) slots before or instead of trading them (io:RBLX, xyz:OPENAI, xyz:U on 12-16..19:
    # isDelisted, no book, mark = oracle, zero OI / volume), and those slots filled the report with all-zero rows.
    seen = con.execute(f"select symbol, min(ts) as seen_ts, "
                       f"min(case when not coalesce(is_delisted, false) then ts end) as first_ts "
                       f"from {src} t group by 1").df()
    if seen.empty:
        return seen[["symbol", "first_ts"]]
    start = seen["seen_ts"].min()
    seen = seen[seen["first_ts"].notna()].astype({"first_ts": "int64"})
    return seen[(seen["first_ts"] > start + DAY) & (seen["first_ts"] >= now_ms - lookback_days * DAY)] \
        [["symbol", "first_ts"]].sort_values("first_ts").reset_index(drop=True)


def _longest_run(mask: pd.Series) -> int:
    best = cur = 0
    for v in mask.to_numpy():
        cur = cur + 1 if v else 0
        best = max(best, cur)
    return best


def listing_days(con, data_dir: Path, sym: str, first_ts: int, days: int, cost_bps: float,
                 now_ms: int, exchange: str = "hyperliquid") -> list[dict]:
    end = min(first_ts + days * DAY, now_ms)
    q = sym.replace("'", "''")
    rows = []

    def load(dataset, cols, extra=""):
        src = range_sql(data_dir, dataset, first_ts, end, exchange)
        if src is None:
            return pd.DataFrame()
        return con.execute(f"select {cols} from {src} t where symbol = '{q}' and ts between {first_ts} and {end} "
                           f"{extra}").df()

    ctx = load("market_ctx", "ts, mark, \"index\" as idx, funding_rate, open_interest_usd, day_volume_usd",
               "order by ts")
    step_min = float(np.median(np.diff(ctx["ts"]))) / 60_000 if len(ctx) > 2 else 1.0   # sampling interval
    l2 = load("l2", "ts, side, px", "and level = 0")
    bars = load("candles", "ts, volume * close as usd")
    for k in range(days):
        a, b = first_ts + k * DAY, first_ts + (k + 1) * DAY
        if a >= end:
            break
        r = {"venue": exchange, "symbol": sym, "day": k + 1, "partial": b > end}
        c = ctx[(ctx["ts"] >= a) & (ctx["ts"] < b)] if not ctx.empty else ctx
        if not c.empty:
            c = c[(c["mark"] > 0) & (c["idx"] > 0)]
            d = (np.log(c["mark"] / c["idx"]) * 1e4).abs()
            r.update({"ctx_samples": len(c), "div_med_bps": float(d.median()), "div_p95_bps": float(d.quantile(.95)),
                      "div_share_above_cost": float((d > cost_bps).mean()),
                      "div_longest_run_min": _longest_run(d > cost_bps) * step_min,
                      "funding_max_abs_bp_h": float(c["funding_rate"].abs().max() * 1e4),
                      "oi_usd_end": float(c["open_interest_usd"].iloc[-1])})
        if not l2.empty:
            s = l2[(l2["ts"] >= a) & (l2["ts"] < b)].pivot_table(index="ts", columns="side", values="px")
            if {"bid", "ask"} <= set(s.columns):
                s = s.dropna()
                sp = (s["ask"] / s["bid"] - 1) * 1e4
                r.update({"l2_snapshots": len(s), "spread_med_bps": float(sp.median()),
                          "spread_p90_bps": float(sp.quantile(.9))})
        if not bars.empty:
            r["volume_usd"] = float(bars.loc[(bars["ts"] >= a) & (bars["ts"] < b), "usd"].sum())
        elif not c.empty and c["day_volume_usd"].notna().any():
            r["volume_usd"] = float(c["day_volume_usd"].dropna().iloc[-1])   # 24 h volume at the day's end
        rows.append(r)
    return rows


def run(days: int = 7, lookback_days: float = 120, cost_bps: float = 15.0, now_ms: int | None = None,
        data_dir: Path | None = None, out: Path | None = REPORT) -> pd.DataFrame:
    now = int(now_ms or time.time() * 1000)
    data_dir = data_dir or load_settings().data_dir
    con = duckdb.connect()
    parts, rows = [], []
    try:
        for ex, _, _ in VENUES:
            lv = listings(con, data_dir, now, lookback_days, ex)
            parts.append(lv.assign(venue=ex))
            for r in lv.itertuples():
                rows += listing_days(con, data_dir, r.symbol, int(r.first_ts), days, cost_bps, now, ex)
    finally:
        con.close()
    lst = pd.concat(parts, ignore_index=True)
    df = pd.DataFrame(rows)
    if out is not None:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(render(df, lst, days, cost_bps, now), encoding="utf-8")
    return df


def _f(v, s=".1f"):
    return "" if v is None or (isinstance(v, float) and not np.isfinite(v)) else format(v, s)


def _musd(v):
    return "" if v is None or not np.isfinite(v) else f"{v / 1e6:.1f}M"


def render(df: pd.DataFrame, lst: pd.DataFrame, days: int, cost_bps: float, now_ms: int) -> str:
    lines = [
        "# New HL listings — first days (`botterter newlistings`)", "",
        f"_Generated {pd.Timestamp(now_ms, unit='ms', tz='UTC'):%Y-%m-%d %H:%M} UTC. Listings first seen in the "
        f"hourly `universe` snapshot; first {days} days each. Conditions only, no forward returns (outcomes are the "
        f"forward ledger's job). Cost line = {cost_bps:.0f} bps (taker round trip)._", "",
        "Columns: spread = L2 level-0 ask/bid − 1 (median / p90); div = |ln(mark / oracle)| (median / p95, share of "
        "samples above the cost, longest run above it in minutes); funding = max |hourly rate| (bp/h); volume = "
        "traded USD. Empty cells = not collected that day (before 2026-12-15 a listing below the volume floor was "
        "not collected). HIP-3 (builder dexes, record only since 2026-12-15) samples every 5 min; its oracle is "
        "the builder's (`data/hip3_dexs.json`). Listed = first snapshot where the coin is not delisted: assets seen "
        "only as delisted (HIP-3 halted slots: no book, mark = oracle, no volume) are left out.", ""]
    first = {(v, s): t for v, s, t in zip(lst.get("venue", []), lst.get("symbol", []), lst.get("first_ts", []))}
    for venue, title, since in VENUES:
        sub = df[df["venue"] == venue] if not df.empty else df
        lines += [f"## {title}", ""]
        if sub.empty:
            lines += [f"No listing in the window yet (universe history starts {since}).", ""]
            continue
        lines += ["| coin | listed (UTC) | day | spread med / p90 | div med / p95 | div > cost | longest run | "
                  "funding max | volume | OI end |", "|---|---|---|---|---|---|---|---|---|---|"]
        for r in sub.to_dict("records"):
            g = lambda k: r.get(k, np.nan)          # noqa: E731
            listed = pd.Timestamp(first[(venue, r["symbol"])], unit="ms", tz="UTC")
            lines.append(
                f"| {r['symbol']} | {listed:%Y-%m-%d %H:%M} | {r['day']}{'*' if r['partial'] else ''} | "
                f"{_f(g('spread_med_bps'))} / {_f(g('spread_p90_bps'))} | "
                f"{_f(g('div_med_bps'))} / {_f(g('div_p95_bps'))} | {_f(g('div_share_above_cost'), '.0%')} | "
                f"{_f(g('div_longest_run_min'), '.0f')} | {_f(g('funding_max_abs_bp_h'), '.2f')} | "
                f"{_musd(g('volume_usd'))} | {_musd(g('oi_usd_end'))} |")
        lines.append("")
    return "\n".join(lines + ["`*` = day still in progress."]) + "\n"
