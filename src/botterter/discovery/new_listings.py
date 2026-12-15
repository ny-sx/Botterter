"""New-listing monitor (2026-12-15, edge report idea 5 "nobody is here yet"): what the first days of an HL listing
look like to a trader, recorded before any hypothesis is written.

Only 5 HL listings fall inside our early data, so listing-drift hypotheses cannot be tested yet. This report
accumulates the conditions instead, per listing and per day since listing, for the first `days` days:
  spread (L2 snapshots), |mark − oracle| (median, p95, share of minutes and longest run above the cost),
  hourly funding (max |rate|), traded volume and OI.
It shows no forward returns on purpose: the conditions decide whether an execution idea (limit orders inside the
spread, divergence convergence) is worth a pre-registered event bot; outcomes stay with the forward ledger.

Listing time = first hourly `universe` snapshot that contains the coin (as the new_listing scanner). The collector
keeps new listings in its universe for `universe.new_listing_days` whatever their volume (collectors/universe.py).
Refreshed by the daily bulk update; `botterter newlistings` runs it on demand.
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


def listings(con, data_dir: Path, now_ms: int, lookback_days: float) -> pd.DataFrame:
    src = range_sql(data_dir, "universe", now_ms - int(lookback_days * DAY) - 400 * DAY, now_ms, "hyperliquid")
    if src is None:
        return pd.DataFrame(columns=["symbol", "first_ts"])
    seen = con.execute(f"select symbol, min(ts) as first_ts from {src} t group by 1").df()
    if seen.empty:
        return seen
    start = seen["first_ts"].min()
    return seen[(seen["first_ts"] > start + DAY) & (seen["first_ts"] >= now_ms - lookback_days * DAY)] \
        .sort_values("first_ts").reset_index(drop=True)


def _longest_run(mask: pd.Series) -> int:
    best = cur = 0
    for v in mask.to_numpy():
        cur = cur + 1 if v else 0
        best = max(best, cur)
    return best


def listing_days(con, data_dir: Path, sym: str, first_ts: int, days: int, cost_bps: float,
                 now_ms: int) -> list[dict]:
    end = min(first_ts + days * DAY, now_ms)
    q = sym.replace("'", "''")
    rows = []

    def load(dataset, cols, extra=""):
        src = range_sql(data_dir, dataset, first_ts, end, "hyperliquid")
        if src is None:
            return pd.DataFrame()
        return con.execute(f"select {cols} from {src} t where symbol = '{q}' and ts between {first_ts} and {end} "
                           f"{extra}").df()

    ctx = load("market_ctx", "ts, mark, \"index\" as idx, funding_rate, open_interest_usd", "order by ts")
    l2 = load("l2", "ts, side, px", "and level = 0")
    bars = load("candles", "ts, volume * close as usd")
    for k in range(days):
        a, b = first_ts + k * DAY, first_ts + (k + 1) * DAY
        if a >= end:
            break
        r = {"symbol": sym, "day": k + 1, "partial": b > end}
        c = ctx[(ctx["ts"] >= a) & (ctx["ts"] < b)] if not ctx.empty else ctx
        if not c.empty:
            c = c[(c["mark"] > 0) & (c["idx"] > 0)]
            d = (np.log(c["mark"] / c["idx"]) * 1e4).abs()
            r.update({"ctx_minutes": len(c), "div_med_bps": float(d.median()), "div_p95_bps": float(d.quantile(.95)),
                      "div_share_above_cost": float((d > cost_bps).mean()),
                      "div_longest_run_min": _longest_run(d > cost_bps),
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
        rows.append(r)
    return rows


def run(days: int = 7, lookback_days: float = 120, cost_bps: float = 15.0, now_ms: int | None = None,
        data_dir: Path | None = None, out: Path | None = REPORT) -> pd.DataFrame:
    now = int(now_ms or time.time() * 1000)
    data_dir = data_dir or load_settings().data_dir
    con = duckdb.connect()
    try:
        lst = listings(con, data_dir, now, lookback_days)
        rows = []
        for r in lst.itertuples():
            rows += listing_days(con, data_dir, r.symbol, int(r.first_ts), days, cost_bps, now)
    finally:
        con.close()
    df = pd.DataFrame(rows)
    if out is not None:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(render(df, lst, days, cost_bps, now), encoding="utf-8")
    return df


def render(df: pd.DataFrame, lst: pd.DataFrame, days: int, cost_bps: float, now_ms: int) -> str:
    head = [
        "# New HL listings — first days (`botterter newlistings`)", "",
        f"_Generated {pd.Timestamp(now_ms, unit='ms', tz='UTC'):%Y-%m-%d %H:%M} UTC. Listings first seen in the "
        f"hourly `universe` snapshot; first {days} days each. Conditions only, no forward returns (outcomes are the "
        f"forward ledger's job). Cost line = {cost_bps:.0f} bps (taker round trip)._", "",
        "Columns: spread = L2 level-0 ask/bid − 1 (median / p90); div = |ln(mark / oracle)| (median / p95, share of "
        "minutes above the cost, longest run above it in minutes); funding = max |hourly rate| (bp/h); volume = "
        "traded USD. Empty cells = not collected that day (before 2026-12-15 a listing below the volume floor was "
        "not collected).", ""]
    if lst.empty or df.empty:
        return "\n".join(head + ["No HL listing in the window yet (universe history starts 2026-12-11)."]) + "\n"

    def f(v, s=".1f"):
        return "" if v is None or (isinstance(v, float) and not np.isfinite(v)) else format(v, s)

    def musd(v):
        return "" if not np.isfinite(v) else f"{v / 1e6:.1f}M"

    lines = ["| coin | listed (UTC) | day | spread med / p90 | div med / p95 | div > cost | longest run | "
             "funding max | volume | OI end |", "|---|---|---|---|---|---|---|---|---|---|"]
    first = dict(zip(lst["symbol"], lst["first_ts"]))
    for r in df.to_dict("records"):
        g = lambda k: r.get(k, np.nan)          # noqa: E731
        lines.append(
            f"| {r['symbol']} | {pd.Timestamp(first[r['symbol']], unit='ms', tz='UTC'):%Y-%m-%d %H:%M} | "
            f"{r['day']}{'*' if r['partial'] else ''} | {f(g('spread_med_bps'))} / {f(g('spread_p90_bps'))} | "
            f"{f(g('div_med_bps'))} / {f(g('div_p95_bps'))} | {f(g('div_share_above_cost'), '.0%')} | "
            f"{f(g('div_longest_run_min'), '.0f')} | {f(g('funding_max_abs_bp_h'), '.2f')} | "
            f"{musd(g('volume_usd'))} | {musd(g('oi_usd_end'))} |")
    return "\n".join(head + lines + ["", "`*` = day still in progress."]) + "\n"
