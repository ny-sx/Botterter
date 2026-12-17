"""Execution lane, stage 1 (2026-12-17, human request: "the improvements top botters make, all that can be built"):
passive quoting measured on the real HL book and tape. MEASUREMENT ONLY: nothing here trades.

Why: the discovery loop looks for hourly-to-weekly signals whose evidence needs a year of data. Spread capture is
another kind of edge: thousands of fills a day give evidence in days, and its main risk (adverse selection: the fills
you get are the ones informed flow wanted) can be measured directly. Naive market making is known to lose (edge
report 2026-12-15 #10: public tests show -3 to -15 bps 60 s markouts), so this module measures WHERE and WHEN the
spread we would earn exceeds what the flow takes back, before anything is built to trade it.

Simulator (pessimistic on purpose):
- Book: the collector's L2 snapshots (every 5 s for the `l2_top_n` largest coins and, since 2026-12-17, young
  listings and the next `l2_extra_n` coins at 2 levels; other coins have only 5-min REST books and are skipped). A
  coin-day needs `min_snapshots` snapshots.
- Quotes: after each snapshot, a post-only bid and ask of one clip (`clip_usd` at the day's first mid, a fixed size in
  coins for the whole day) at the policy's level (0 = join the best price, 1 = one level behind it), live
  `latency_ms` after the snapshot. The order joins BEHIND the whole displayed size at its price. If the next snapshot
  still shows our price, the order keeps its place and the queue ahead becomes min(what remains, the displayed size):
  only cancellations the book proves can move us forward.
- Fill: only prints by the opposite aggressor count (a seller hitting our bid). Filled when a print goes THROUGH our
  price (the level was exhausted) or when prints AT our price exceed the queue ahead plus our size. Partial fills
  count as none; at most one fill per side per snapshot interval.
- Inventory: at most `max_clips` clips long or short (the side that would add to it is not quoted). A policy with
  `flatten_after_s` closes inventory older than that by a taker order at the touch (taker fee).
- Each UTC day starts flat; inventory left at the day's end is marked to the mid. Funding on the (<= 1 clip)
  inventory is ignored.
- Fees: HL base tier (maker 1.5 / taker 4.5 bps); no rebates (they need >= 0.5 % of exchange maker volume).
- Order actions (2026-12-17, human decision for the stage-2 plan): placing an order, moving it to a new price (one
  modify), cancelling it (inventory cap) and a taker flatten each count as one. HL's address budget grows by one
  request per $1 traded after an initial 10,000, so orders per $ traded above 1 would run out of requests at this clip
  (a bot would have to requote less or buy request weight). Counted at the 5 s snapshot grid: a bot that reacts to
  every book change sends more.
- Not modelled: our own impact, hidden liquidity, orders that joined between the snapshot and our arrival
  (optimistic), cancellations ahead of us that the next snapshot does not prove (pessimistic).

Evidence: a cell is (coin, policy), plus two pools per policy (all coins, new listings: the day starts within
`new_listing_days` of the listing). A cell is REGISTERED by the first run that measures it (backfilled days included);
only data days on or after that run's date are forward evidence. Forward daily P&L is tested with a self-scaled e-value
(estats.self_scaled_e, H0: mean <= 0); e-BH at `lead_alpha` over every cell with at least `lead_min_days` forward days
picks leads. A lead is a reason for a stage-2 design (a small, loss-capped live quoting bot: human decision), never a
trade. Policies are fixed in this file (config `quote_sim.policies` may replace the list); a new policy registers new
cells and never re-labels old days. Refreshed by the daily bulk update; `botterter quotesim` runs it on demand.
"""
from __future__ import annotations

import json
import math
import time
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

from ..config import PROJECT_ROOT, load_settings
from ..data.query import range_sql, research_cutoff_ms
from ..fsutil import replace_atomic
from .estats import e_bh, self_scaled_e

DAY = 86_400_000
REPORT = PROJECT_ROOT / "reports" / "quote_sim.md"
STATE_DIR = PROJECT_ROOT / "state" / "quote_sim"
MARKOUTS_S = (5, 60, 300)
POOL_ALL, POOL_NEW = "*all", "*new"
BOOK_COLS = ["ts", "bid0_px", "bid0_sz", "ask0_px", "ask0_sz", "bid1_px", "bid1_sz", "ask1_px", "ask1_sz"]
FILL_COLS = ["ts", "side", "px", "qty", "fee", "kind"]


@dataclass(frozen=True)
class Policy:
    name: str
    level: int = 0                 # 0 = join the best price, 1 = one level behind it
    flatten_after_s: float = 0.0   # > 0: inventory older than this is closed by a taker order at the touch
    max_clips: int = 1             # inventory cap, in clips, per side


POLICIES = (Policy("touch"), Policy("touch_flat5m", flatten_after_s=300), Policy("level2", level=1))
DEFAULTS = {"clip_usd": 15.0, "maker_fee_bps": 1.5, "taker_fee_bps": 4.5, "latency_ms": 1000, "max_gap_s": 30,
            "min_snapshots": 2000, "backfill_days": 14, "lead_min_days": 14, "lead_alpha": 0.05,
            "new_listing_days": 7, "burn_in": 5}


def config(settings=None) -> dict:
    s = settings or load_settings()
    cfg = {**DEFAULTS, **(s.get("quote_sim", {}) or {})}
    pol = cfg.get("policies")
    cfg["policies"] = tuple(Policy(**p) for p in pol) if pol else POLICIES
    return cfg


# ---- simulator -----------------------------------------------------------------------------------------------------
def book_frame(l2: pd.DataFrame) -> pd.DataFrame:
    """One row per snapshot: best (0) and second (1) level prices and sizes per side; crossed or one-sided snapshots
    dropped."""
    if l2 is None or l2.empty:
        return pd.DataFrame(columns=BOOK_COLS)
    d = l2[l2["level"] <= 1]
    w = d.pivot_table(index="ts", columns=["side", "level"], values=["px", "sz"], aggfunc="last")
    out = pd.DataFrame(index=w.index)
    for side in ("bid", "ask"):
        for lv in (0, 1):
            for f in ("px", "sz"):
                key = (f, side, lv)
                out[f"{side}{lv}_{f}"] = w[key] if key in w.columns else np.nan
    out = out.reset_index()
    ok = (out["bid0_px"] > 0) & (out["ask0_px"] > out["bid0_px"])
    return out.loc[ok, BOOK_COLS].sort_values("ts").reset_index(drop=True)


def _requote(order: list | None, px: float, shown: float, qty: float) -> list | None:
    """Keep a resting order whose price still matches (queue ahead can only shrink to what is displayed), else post a
    new one behind the whole displayed size. order = [price, qty, queue ahead]."""
    if not (np.isfinite(px) and px > 0):
        return None
    shown = float(shown) if np.isfinite(shown) and shown > 0 else 0.0
    if order is not None and math.isclose(order[0], px, rel_tol=1e-9):
        order[2] = min(order[2], shown)
        return order
    return [float(px), qty, shown]


def _actions(prev: list | None, new: list | None) -> int:
    """Order actions one requote costs: place, modify (new price) or cancel = 1; keeping the resting order = 0."""
    if prev is None:
        return int(new is not None)
    return int(new is not prev)


def _fill_time(direction: int, order: list, ts: np.ndarray, px: np.ndarray, sz: np.ndarray,
               opposite: np.ndarray) -> tuple[int | None, float]:
    """(fill time or None, size printed AT our price by the opposite aggressor in the window)."""
    if not opposite.any():
        return None, 0.0
    p, qty, ahead = order
    tol = abs(p) * 1e-9
    ts, px, sz = ts[opposite], px[opposite], sz[opposite]
    through = (px < p - tol) if direction > 0 else (px > p + tol)
    at = np.abs(px - p) <= tol
    times = []
    if through.any():
        times.append(int(ts[np.argmax(through)]))
    used = 0.0
    if at.any():
        c = np.cumsum(sz[at])
        used = float(c[-1])
        idx = np.nonzero(c >= ahead + qty)[0]
        if len(idx):
            times.append(int(ts[at][idx[0]]))
    return (min(times) if times else None), used


def simulate(book: pd.DataFrame, trades: pd.DataFrame, policy: Policy, clip_usd: float = 15.0,
             maker_bps: float = 1.5, taker_bps: float = 4.5, latency_ms: int = 1000,
             max_gap_ms: int = 30_000) -> tuple[pd.DataFrame, dict]:
    """Quote one coin-day. book: book_frame(); trades: ts, side ('B' = buyer aggressor, 'A' = seller), px, sz.
    Returns (fills [ts, side +1 buy / -1 sell, px, qty, fee, kind maker|taker], end state)."""
    k_n = len(book)
    end = {"inv": 0.0, "cash": 0.0, "mid": float("nan"), "quoted_share": 0.0, "qty": 0.0, "actions": 0}
    if k_n == 0:
        return pd.DataFrame(columns=FILL_COLS), end
    bt = book["ts"].to_numpy(np.int64)
    lv = int(policy.level)
    bpx, bsz = book[f"bid{lv}_px"].to_numpy(float), book[f"bid{lv}_sz"].to_numpy(float)
    apx, asz = book[f"ask{lv}_px"].to_numpy(float), book[f"ask{lv}_sz"].to_numpy(float)
    b0, a0 = book["bid0_px"].to_numpy(float), book["ask0_px"].to_numpy(float)
    mid = (b0 + a0) / 2
    tr = trades.sort_values("ts", kind="stable") if len(trades) else trades
    tt = tr["ts"].to_numpy(np.int64) if len(tr) else np.zeros(0, np.int64)
    tp = tr["px"].to_numpy(float) if len(tr) else np.zeros(0)
    tsz = tr["sz"].to_numpy(float) if len(tr) else np.zeros(0)
    sell = (tr["side"].to_numpy() == "A") if len(tr) else np.zeros(0, bool)
    nxt = np.append(bt[1:], bt[-1] + max_gap_ms)
    i0 = np.searchsorted(tt, bt + latency_ms, "left")
    i1 = np.searchsorted(tt, np.minimum(nxt, bt + max_gap_ms) + latency_ms, "left")

    qty = clip_usd / mid[0]                      # one clip, fixed in coins for the day: inventory = whole clips
    eps = qty * 1e-6
    flat_ms = int(policy.flatten_after_s * 1000)
    inv = cash = 0.0
    since: int | None = None                     # when the current inventory was opened
    bid = ask = None
    quoted = actions = 0
    fills: list[tuple] = []
    for k in range(k_n):
        tk = int(bt[k])
        if flat_ms > 0 and abs(inv) > eps and since is not None and tk - since >= flat_ms:
            d = -1 if inv > 0 else 1
            px = float(b0[k] if inv > 0 else a0[k])
            q = abs(inv)
            fee = q * px * taker_bps / 1e4
            cash -= d * q * px + fee
            inv, since = 0.0, None
            fills.append((tk, d, px, q, fee, "taker"))
            actions += 1
        n = int(round(inv / qty))
        nb = _requote(bid, bpx[k], bsz[k], qty) if n < policy.max_clips else None
        na = _requote(ask, apx[k], asz[k], qty) if n > -policy.max_clips else None
        actions += _actions(bid, nb) + _actions(ask, na)
        bid, ask = nb, na
        quoted += bid is not None and ask is not None
        a, b = int(i0[k]), int(i1[k])
        if b <= a or (bid is None and ask is None):
            continue
        hits = []
        for d, order in ((1, bid), (-1, ask)):
            if order is None:
                continue
            opp = sell[a:b] if d > 0 else ~sell[a:b]
            ft, used = _fill_time(d, order, tt[a:b], tp[a:b], tsz[a:b], opp)
            if ft is None:
                order[2] = max(0.0, order[2] - used)
            else:
                hits.append((ft, d, order))
        for ft, d, order in sorted(hits, key=lambda h: h[0]):
            px, q = order[0], order[1]
            fee = q * px * maker_bps / 1e4
            before = inv
            cash -= d * q * px + fee
            inv += d * q
            if abs(inv) <= eps:
                inv, since = 0.0, None
            elif abs(before) <= eps or np.sign(before) != np.sign(inv):
                since = ft
            fills.append((ft, d, px, q, fee, "maker"))
            if d > 0:
                bid = None
            else:
                ask = None
    end.update(inv=inv, cash=cash, mid=float(mid[-1]), quoted_share=quoted / k_n, qty=qty, actions=actions)
    return pd.DataFrame(fills, columns=FILL_COLS), end


def _mid_at(bt: np.ndarray, mid: np.ndarray, t: np.ndarray) -> np.ndarray:
    """Mid of the latest snapshot at or before each t; NaN before the first and after the last snapshot."""
    idx = np.searchsorted(bt, t, "right") - 1
    out = np.where(idx >= 0, mid[np.clip(idx, 0, len(mid) - 1)], np.nan)
    return np.where(t <= bt[-1], out, np.nan)


def day_metrics(fills: pd.DataFrame, end: dict, book: pd.DataFrame) -> dict:
    """P&L of the day (cash + inventory at the last mid), and per maker fill: capture = side x (mid / px - 1) at the
    fill, markouts = the same against the mid 5 s / 60 s / 300 s later (capture minus markout = adverse selection)."""
    pnl = end["cash"] + end["inv"] * end["mid"] if np.isfinite(end["mid"]) else 0.0
    r = {"snapshots": len(book), "quoted_share": end["quoted_share"], "pnl_usd": float(pnl),
         "end_inv_usd": float(end["inv"] * end["mid"]) if np.isfinite(end["mid"]) else 0.0,
         "fees_usd": float(fills["fee"].sum()) if len(fills) else 0.0}
    if len(book):
        r["spread_bps"] = float(((book["ask0_px"] / book["bid0_px"] - 1) * 1e4).median())
    mk = fills[fills["kind"] == "maker"] if len(fills) else fills
    r.update(fills=int(len(mk)), taker_fills=int(len(fills) - len(mk)),
             volume_usd=float((mk["px"] * mk["qty"]).sum()) if len(mk) else 0.0,
             orders=int(end.get("actions", 0)),
             traded_usd=float((fills["px"] * fills["qty"]).sum()) if len(fills) else 0.0)
    r["pnl_bps"] = r["pnl_usd"] / r["volume_usd"] * 1e4 if r["volume_usd"] > 0 else float("nan")
    for key in ["capture_bps", *[f"mo{s}_bps" for s in MARKOUTS_S]]:
        r[key] = float("nan")
    if len(mk) and len(book):
        bt = book["ts"].to_numpy(np.int64)
        mid = ((book["bid0_px"] + book["ask0_px"]) / 2).to_numpy(float)
        ts, side, px = mk["ts"].to_numpy(np.int64), mk["side"].to_numpy(float), mk["px"].to_numpy(float)
        with np.errstate(invalid="ignore"):
            r["capture_bps"] = _nanmean(side * (_mid_at(bt, mid, ts) / px - 1) * 1e4)
            for s in MARKOUTS_S:
                r[f"mo{s}_bps"] = _nanmean(side * (_mid_at(bt, mid, ts + s * 1000) / px - 1) * 1e4)
    return r


def _nanmean(x: np.ndarray) -> float:
    x = x[np.isfinite(x)]
    return float(x.mean()) if len(x) else float("nan")


# ---- daily runner ------------------------------------------------------------------------------------------------
def _day_str(ms: int) -> str:
    return datetime.fromtimestamp(ms / 1000, tz=timezone.utc).strftime("%Y-%m-%d")


def _listing_times(con, data_dir: Path, now_ms: int, lookback_days: float) -> dict[str, int]:
    from .new_listings import listings

    lst = listings(con, data_dir, now_ms, lookback_days)
    return {r.symbol: int(r.first_ts) for r in lst.itertuples()}


def measure_day(con, data_dir: Path, day_ms: int, cfg: dict, first_ts: dict[str, int]) -> list[dict]:
    """Every coin with dense L2 on the UTC day starting at day_ms, every policy."""
    src = range_sql(data_dir, "l2", day_ms, day_ms + DAY - 1, "hyperliquid", dedup=False)
    if src is None:
        return []
    l2 = con.execute(f"select ts, symbol, side, level, px, sz from {src} t where level <= 1").df()
    if l2.empty:
        return []
    snaps = l2.groupby("symbol")["ts"].nunique()
    coins = sorted(snaps[snaps >= int(cfg["min_snapshots"])].index)
    if not coins:
        return []
    lag = int(cfg["latency_ms"]) + int(cfg["max_gap_s"]) * 1000
    # the lake's generic dedup ranks every trade of the day; filter to our coins first, then drop repeated tids
    tsrc = range_sql(data_dir, "trades", day_ms, day_ms + DAY - 1 + lag, "hyperliquid", dedup=False)
    names = ", ".join("'" + c.replace("'", "''") + "'" for c in coins)
    trades = (con.execute(f"select ts, symbol, side, px, sz, tid from {tsrc} t where symbol in ({names})").df()
              .drop_duplicates(["symbol", "tid"]) if tsrc is not None
              else pd.DataFrame(columns=["ts", "symbol", "side", "px", "sz"]))
    by_coin = dict(tuple(trades.groupby("symbol"))) if len(trades) else {}
    rows = []
    date = _day_str(day_ms)
    for c in coins:
        book = book_frame(l2[l2["symbol"] == c])
        if len(book) < int(cfg["min_snapshots"]):
            continue
        tr = by_coin.get(c, pd.DataFrame(columns=["ts", "symbol", "side", "px", "sz"]))
        listed = first_ts.get(c)
        new = listed is not None and day_ms - listed < float(cfg["new_listing_days"]) * DAY
        for p in cfg["policies"]:
            fills, end = simulate(book, tr, p, float(cfg["clip_usd"]), float(cfg["maker_fee_bps"]),
                                  float(cfg["taker_fee_bps"]), int(cfg["latency_ms"]), int(cfg["max_gap_s"]) * 1000)
            rows.append({"date": date, "coin": c, "policy": p.name, "new_listing": bool(new),
                         **day_metrics(fills, end, book)})
    return rows


def _load_state(state_dir: Path) -> tuple[pd.DataFrame, dict]:
    days = state_dir / "days.parquet"
    reg = state_dir / "registry.json"
    df = pd.read_parquet(days) if days.exists() else pd.DataFrame()
    try:
        r = json.loads(reg.read_text(encoding="utf-8")) if reg.exists() else {}
    except (OSError, ValueError):
        r = {}
    r.setdefault("cells", {})
    r.setdefault("days_done", [])
    return df, r


def _save_state(state_dir: Path, df: pd.DataFrame, reg: dict) -> None:
    state_dir.mkdir(parents=True, exist_ok=True)
    tmp = state_dir / "days.parquet.tmp"
    df.to_parquet(tmp, index=False)
    replace_atomic(tmp, state_dir / "days.parquet")
    tmp = state_dir / "registry.json.tmp"
    tmp.write_text(json.dumps(reg, indent=1, sort_keys=True), encoding="utf-8")
    replace_atomic(tmp, state_dir / "registry.json")


def cell_days(df: pd.DataFrame) -> pd.DataFrame:
    """Daily P&L per cell: (coin, policy) rows plus the pools (*all: every measured coin, *new: new listings)."""
    cols = ["date", "cell", "policy", "pnl_usd", "volume_usd", "fills", "orders", "traded_usd", "coins"]
    if df.empty:
        return pd.DataFrame(columns=cols)
    df = df.assign(**{c: np.nan for c in ("orders", "traded_usd") if c not in df})    # rows from before 2026-12-17
    base = df.assign(cell=df["coin"], coins=1)[cols]
    agg = {"pnl_usd": "sum", "volume_usd": "sum", "fills": "sum", "orders": "sum", "traded_usd": "sum",
           "coins": "sum"}
    pools = [df.assign(coins=1).groupby(["date", "policy"], as_index=False).agg(agg).assign(cell=POOL_ALL)]
    new = df[df["new_listing"]]
    if len(new):
        pools.append(new.assign(coins=1).groupby(["date", "policy"], as_index=False).agg(agg).assign(cell=POOL_NEW))
    return pd.concat([base, *pools], ignore_index=True).sort_values(["cell", "policy", "date"]).reset_index(drop=True)


def _per_usd(orders: float, traded_usd: float) -> float:
    """Order actions per $ traded (> 1: HL's address request budget runs out); inf = orders without a fill."""
    if traded_usd > 0:
        return float(orders / traded_usd)
    return float("inf") if orders > 0 else float("nan")


def evidence(df: pd.DataFrame, reg: dict, cfg: dict) -> pd.DataFrame:
    """Per cell: forward days (data days on or after its registration), mean P&L, self-scaled e-value; e-BH leads."""
    cd = cell_days(df)
    rows = []
    for (cell, pol), g in cd.groupby(["cell", "policy"], sort=True):
        since = reg["cells"].get(f"{cell}|{pol}")
        fwd = g[g["date"] >= since] if since else g.iloc[0:0]
        vol = float(fwd["volume_usd"].sum())
        rows.append({"cell": cell, "policy": pol, "registered": since, "days": len(g), "forward_days": len(fwd),
                     "fwd_pnl_day": float(fwd["pnl_usd"].mean()) if len(fwd) else float("nan"),
                     "fwd_pnl_bps": float(fwd["pnl_usd"].sum()) / vol * 1e4 if vol > 0 else float("nan"),
                     "e": self_scaled_e(fwd["pnl_usd"].tolist(), burn_in=int(cfg["burn_in"])) if len(fwd) else 1.0,
                     "orders_per_usd": _per_usd(g["orders"].sum(), g["traded_usd"].sum())})
    ev = pd.DataFrame(rows)
    if ev.empty:
        return ev
    ev["lead"] = False
    ok = ev["forward_days"] >= int(cfg["lead_min_days"])
    if ok.any():
        ev.loc[ok, "lead"] = e_bh(ev.loc[ok, "e"].tolist(), float(cfg["lead_alpha"]))
    return ev


def run(now_ms: int | None = None, data_dir: Path | None = None, state_dir: Path = STATE_DIR,
        out: Path | None = REPORT, settings=None, backfill_days: int | None = None) -> dict:
    """Measure every complete UTC day not measured yet (at most `backfill_days` back), register new cells, update
    the evidence, write the report and state/quote_sim/summary.json."""
    s = settings or load_settings()
    cfg = config(s)
    now = int(now_ms or time.time() * 1000)
    data_dir = data_dir or s.data_dir
    today = now // DAY * DAY
    run_date = _day_str(today)
    df, reg = _load_state(state_dir)
    done = set(reg["days_done"])
    back = int(backfill_days if backfill_days is not None else cfg["backfill_days"])
    todo = [d for d in range(today - back * DAY, today, DAY) if _day_str(d) not in done]
    cut = research_cutoff_ms()
    if cut is not None:            # inside a research session the lake ends early: never mark unseen days as done
        todo = [d for d in todo if d + DAY <= cut]
    new_rows: list[dict] = []
    con = duckdb.connect()
    try:
        first = _listing_times(con, data_dir, now, back + float(cfg["new_listing_days"]) + 1)
        for d in todo:
            rows = measure_day(con, data_dir, d, cfg, first)
            new_rows += rows
            reg["days_done"].append(_day_str(d))
    finally:
        con.close()
    if new_rows:
        add = pd.DataFrame(new_rows)
        df = pd.concat([df[~df["date"].isin(add["date"].unique())] if len(df) else df, add], ignore_index=True)
    for cell, pol in cell_days(df)[["cell", "policy"]].drop_duplicates().itertuples(index=False):
        reg["cells"].setdefault(f"{cell}|{pol}", run_date)          # first run that measured it
    reg["days_done"] = sorted(set(reg["days_done"]))[-400:]
    reg["policies"] = [asdict(p) for p in cfg["policies"]]
    _save_state(state_dir, df, reg)
    ev = evidence(df, reg, cfg)
    summary = {"updated": now, "days_measured": len(todo), "rows_added": len(new_rows),
               "coin_days": int(len(df) // max(1, len(cfg["policies"]))) if len(df) else 0,
               "cells": int(len(ev)), "forward_cells": int((ev["forward_days"] > 0).sum()) if len(ev) else 0,
               "leads": ev[ev["lead"]].to_dict("records") if len(ev) else []}
    tmp = state_dir / "summary.json.tmp"
    tmp.write_text(json.dumps(summary, indent=1, default=str), encoding="utf-8")
    replace_atomic(tmp, state_dir / "summary.json")
    if out is not None:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(render(df, ev, cfg, now), encoding="utf-8")
    return summary


# ---- report ------------------------------------------------------------------------------------------------------
def _f(v, fmt=".1f") -> str:
    return "" if v is None or (isinstance(v, float) and not np.isfinite(v)) else format(v, fmt)


def _fo(v) -> str:
    """Orders per $ traded; 'no fill' when orders went out and nothing traded."""
    return "no fill" if isinstance(v, float) and math.isinf(v) else _f(v, ".2f")


def _wmean(g: pd.DataFrame, col: str) -> float:
    """Fill-weighted mean of a per-day per-fill average."""
    m = g[col].notna() & (g["fills"] > 0)
    w = g.loc[m, "fills"]
    return float((g.loc[m, col] * w).sum() / w.sum()) if w.sum() > 0 else float("nan")


def _summary_rows(df: pd.DataFrame) -> pd.DataFrame:
    rows = []
    df = df.assign(**{c: np.nan for c in ("orders", "traded_usd") if c not in df})    # rows from before 2026-12-17
    for (coin, pol), g in df.groupby(["coin", "policy"]):
        vol = g["volume_usd"].sum()
        rows.append({"coin": coin, "policy": pol, "days": len(g), "spread": g["spread_bps"].median(),
                     "fills_day": g["fills"].mean(), "vol_day": g["volume_usd"].mean(),
                     "capture": _wmean(g, "capture_bps"), **{f"mo{s}": _wmean(g, f"mo{s}_bps") for s in MARKOUTS_S},
                     "pnl_day": g["pnl_usd"].mean(), "pnl_bps": g["pnl_usd"].sum() / vol * 1e4 if vol > 0 else np.nan,
                     "quoted": g["quoted_share"].mean(), "orders_day": g["orders"].mean(),
                     "orders_per_usd": _per_usd(g["orders"].sum(), g["traded_usd"].sum())})
    return pd.DataFrame(rows)


def render(df: pd.DataFrame, ev: pd.DataFrame, cfg: dict, now_ms: int) -> str:
    pol = "; ".join(f"`{p.name}` (level {p.level}" + (f", taker flatten after {p.flatten_after_s:.0f} s" if
                                                       p.flatten_after_s else "") + f", cap {p.max_clips} clip)"
                    for p in cfg["policies"])
    lines = [
        "# Quote simulator — execution lane stage 1 (`botterter quotesim`)", "",
        f"_Generated {pd.Timestamp(now_ms, unit='ms', tz='UTC'):%Y-%m-%d %H:%M} UTC. Measurement only: passive quotes "
        f"of ${float(cfg['clip_usd']):.0f} against the real HL book (5 s L2) and tape, pessimistic queue, maker "
        f"{float(cfg['maker_fee_bps']):.1f} / taker {float(cfg['taker_fee_bps']):.1f} bps, latency "
        f"{int(cfg['latency_ms'])} ms. Method: `src/botterter/discovery/quote_sim.py`, "
        f"`wiki/methods/execution_lane.md`._", "",
        f"Policies: {pol}.", "",
        "Columns: capture = side x (mid / fill − 1) at the fill (half the spread when quoting the touch); mo5 / mo60 / "
        "mo300 = the same against the mid 5 s / 60 s / 5 min later (capture − mo = adverse selection); P&L = cash + "
        "inventory at the day's last mid, after fees; bps = P&L / maker volume. Forward = data days on or after the "
        "cell's registration (the run that first measured it). orders / $ = order actions (place, move = one modify, "
        "cancel, taker flatten) per $ traded: HL's address budget grows by one request per $1 traded after an "
        "initial 10,000, so above 1 a stage-2 bot at this clip runs out of requests unless it requotes less or buys "
        "request weight (counted on the 5 s grid).", ""]
    leads = ev[ev["lead"]] if len(ev) else ev
    lines += ["## Leads (forward e-BH at "
              f"{float(cfg['lead_alpha']):.0%}, >= {int(cfg['lead_min_days'])} forward days)", ""]
    if len(leads):
        lines += ["| cell | policy | forward days | P&L / day | bps | e | orders / $ |", "|---|---|---|---|---|---|---|"]
        lines += [f"| {r.cell} | {r.policy} | {r.forward_days} | {_f(r.fwd_pnl_day, '.2f')} | {_f(r.fwd_pnl_bps)} | "
                  f"{r.e:.3g} | {_fo(r.orders_per_usd)} |" for r in leads.itertuples()]
        lines += ["", "A lead is a reason for a stage-2 design (a small, loss-capped live quoting bot), decided by a "
                      "human. It is not a trade and not a gate pass."]
    else:
        lines.append("None.")
    lines.append("")
    if df.empty:
        return "\n".join(lines + ["No coin-day measured yet (needs 5 s L2: the `l2_top_n` + `l2_extra_n` largest "
                                  "coins and young listings)."]) + "\n"
    pools = ev[ev["cell"].isin([POOL_ALL, POOL_NEW])] if len(ev) else ev
    lines += ["## Pools (daily P&L summed over coins)", "",
              "| pool | policy | days | forward days | forward P&L / day | forward bps | e | orders / $ |",
              "|---|---|---|---|---|---|---|---|"]
    lines += [f"| {r.cell} | {r.policy} | {r.days} | {r.forward_days} | {_f(r.fwd_pnl_day, '.2f')} | "
              f"{_f(r.fwd_pnl_bps)} | {r.e:.3g} | {_fo(r.orders_per_usd)} |" for r in pools.itertuples()]
    sm = _summary_rows(df)
    lines += ["", "## Every coin, all measured days (explore: backfilled days included)", "",
              "| coin | policy | days | spread | fills / day | volume / day | capture | mo5 | mo60 | mo300 | "
              "P&L / day | bps | quoted | orders / day | orders / $ |",
              "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in sm.sort_values(["policy", "pnl_bps"], ascending=[True, False], na_position="last").itertuples():
        lines.append(f"| {r.coin} | {r.policy} | {r.days} | {_f(r.spread)} | {_f(r.fills_day, '.0f')} | "
                     f"{_f(r.vol_day, ',.0f')} | {_f(r.capture)} | {_f(r.mo5)} | {_f(r.mo60)} | {_f(r.mo300)} | "
                     f"{_f(r.pnl_day, '.2f')} | {_f(r.pnl_bps)} | {_f(r.quoted, '.0%')} | "
                     f"{_f(r.orders_day, ',.0f')} | {_fo(r.orders_per_usd)} |")
    newl = df[df["new_listing"]]
    if len(newl):
        lines += ["", "## New listings (days within "
                  f"{float(cfg['new_listing_days']):.0f} of the listing)", "",
                  "| coin | policy | days | spread | fills / day | capture | mo60 | P&L / day | bps |",
                  "|---|---|---|---|---|---|---|---|---|"]
        for r in _summary_rows(newl).itertuples():
            lines.append(f"| {r.coin} | {r.policy} | {r.days} | {_f(r.spread)} | {_f(r.fills_day, '.0f')} | "
                         f"{_f(r.capture)} | {_f(r.mo60)} | {_f(r.pnl_day, '.2f')} | {_f(r.pnl_bps)} |")
    lines += ["", "Caveats: one clip and one fill per side per 5 s interval understate capacity; the queue model "
                  "ignores orders that joined between the snapshot and our arrival; a coin without 5 s L2 is not "
                  "measured. Read capture − mo60 before P&L: a positive P&L on a few fills with a large adverse "
                  "selection is luck."]
    return "\n".join(lines) + "\n"
