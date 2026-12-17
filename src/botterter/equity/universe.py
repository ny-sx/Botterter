"""Equity universe: point-in-time snapshots (eq_universe) and the quota-aware selection of symbols with history.

eq_universe  data/eq_universe/date=<YYYY-MM-DD>.parquet: every listed stock / ETF of each market at the refresh
             (ts = refresh time, UTC ms): last price, last session's turnover and volume, market cap, lot size,
             suspension, and whether it was selected. Kept forever: later research can rebuild the universe as it
             was on a date instead of today's survivors.
eq_selected  data/eq_selected.json: code -> {market, added, reason, active}. Selection is sticky (a selected symbol
             keeps its history continuous and costs no new quota); new symbols are added by turnover, interleaving
             the markets, until max_symbols per market or the free quota (minus quota_reserve) is used.
"""
from __future__ import annotations

import json
import logging
from pathlib import Path

import pandas as pd
from ..fsutil import replace_atomic

log = logging.getLogger(__name__)

SNAP_DIR = "eq_universe"
SELECTED_FILE = "eq_selected.json"
SNAP_COLS = ["ts", "date", "market", "symbol", "name", "stock_type", "exchange_type", "last_price", "turnover",
             "volume", "market_cap", "lot_size", "suspended", "selected"]


def load_selected(data_dir: Path) -> dict[str, dict]:
    p = data_dir / SELECTED_FILE
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def save_selected(data_dir: Path, sel: dict[str, dict]) -> None:
    p = data_dir / SELECTED_FILE
    tmp = p.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(sel, indent=1, ensure_ascii=False, sort_keys=True), encoding="utf-8")
    replace_atomic(tmp, p)


def listed(client, market: str, ucfg: dict) -> pd.DataFrame:
    """Listed, not delisted stocks (+ ETFs) of one market, filtered to the configured exchanges."""
    types = ["STOCK"] + (["ETF"] if ucfg.get("include_etf", True) else [])
    parts = [client.basicinfo(market, t) for t in types]
    df = pd.concat([p for p in parts if p is not None and not p.empty], ignore_index=True) if parts else pd.DataFrame()
    if df.empty:
        return df
    if "delisting" in df:
        df = df[~df["delisting"].fillna(False).astype(bool)]
    ex = (ucfg.get("exchanges") or {}).get(market)
    if ex and "exchange_type" in df:                    # core symbols pass whatever their venue (SPY: NYSE Arca)
        df = df[df["exchange_type"].isin(ex) | df["code"].isin(ucfg.get("core") or [])]
    return df.drop_duplicates("code").reset_index(drop=True)


def snapshot_frame(info: pd.DataFrame, snap: pd.DataFrame, market: str, now_ms: int, day: str) -> pd.DataFrame:
    s = snap.set_index("code") if not snap.empty else pd.DataFrame()

    def col(name, default=float("nan")):
        return info["code"].map(s[name]) if name in s else default

    return pd.DataFrame({
        "ts": now_ms, "date": day, "market": market, "symbol": info["code"],
        "name": info.get("name", ""), "stock_type": info.get("stock_type", ""),
        "exchange_type": info.get("exchange_type", ""),
        "last_price": pd.to_numeric(col("last_price"), errors="coerce"),
        "turnover": pd.to_numeric(col("turnover"), errors="coerce"),
        "volume": pd.to_numeric(col("volume"), errors="coerce"),
        "market_cap": pd.to_numeric(col("total_market_val"), errors="coerce"),
        "lot_size": pd.to_numeric(col("lot_size", info.get("lot_size")), errors="coerce"),
        "suspended": col("suspension", False),
        "selected": False,
    })


def select(frame: pd.DataFrame, prev: dict[str, dict], ucfg: dict, remain_quota: int | None,
           day: str) -> dict[str, dict]:
    """New selection. frame: snapshot rows of all markets. prev: the previous eq_selected."""
    max_n = ucfg.get("max_symbols") or {}
    min_to = ucfg.get("min_turnover") or {}
    core = list(ucfg.get("core") or [])
    present = set(frame["symbol"])
    sel = {}
    for code, v in prev.items():                       # sticky; delisted / vanished ones become inactive
        sel[code] = {**v, "active": code in present}
    free = None if remain_quota is None else max(0, int(remain_quota) - int(ucfg.get("quota_reserve", 10)))

    def count(mk):
        return sum(1 for v in sel.values() if v["market"] == mk and v.get("active", True))

    def add(code, mk, reason):
        nonlocal free
        if code in sel:
            return False
        if free is not None and free <= 0:
            return False
        sel[code] = {"market": mk, "added": day, "reason": reason, "active": True}
        if free is not None:
            free -= 1
        return True

    for code in core:                                   # core first, regardless of turnover
        if code in present:
            add(code, code.split(".", 1)[0], "core")
    ranked = {}
    for mk, g in frame.groupby("market"):
        g = g[(g["turnover"].fillna(0) >= float(min_to.get(mk, 0))) & ~g["suspended"].fillna(False).astype(bool)]
        ranked[mk] = list(g.sort_values("turnover", ascending=False)["symbol"])
    pos = dict.fromkeys(ranked, 0)
    while free is None or free > 0:                     # interleave markets by turnover rank
        progressed = False
        for mk in sorted(ranked):
            if count(mk) >= int(max_n.get(mk, 100)):
                continue
            lst = ranked[mk]
            while pos[mk] < len(lst):
                code = lst[pos[mk]]
                pos[mk] += 1
                if add(code, mk, "turnover"):
                    progressed = True
                    break
        if not progressed:
            break
    return sel


def refresh(client, data_dir: Path, mcfg: dict, now_ms: int, day: str) -> tuple[pd.DataFrame, dict[str, dict]]:
    ucfg = mcfg.get("universe") or {}
    frames, skipped = [], []
    for mk in mcfg.get("markets", ["JP", "US"]):
        try:                                            # a market without API quote rights must not stop the others
            info = listed(client, mk, ucfg)
            if info.empty:
                log.warning("universe %s: no listed symbols returned (quote rights for this market?)", mk)
                continue
            snap = client.snapshots(list(info["code"]))
        except Exception as e:  # noqa: BLE001
            log.warning("universe %s skipped: %s", mk, e)
            skipped.append(f"{mk}: {e}")
            continue
        frames.append(snapshot_frame(info, snap, mk, now_ms, day))
    if not frames:
        raise RuntimeError("no market returned a universe: " + "; ".join(skipped))
    frame = pd.concat(frames, ignore_index=True)
    try:
        _, remain = client.quota()
    except Exception as e:  # noqa: BLE001 - quota unknown: add nothing new beyond core
        log.warning("history quota unknown (%s): adding no new symbols", e)
        remain = 0
    sel = select(frame, load_selected(data_dir), ucfg, remain, day)
    frame["selected"] = frame["symbol"].isin([c for c, v in sel.items() if v.get("active", True)])
    d = data_dir / SNAP_DIR
    d.mkdir(parents=True, exist_ok=True)
    frame[SNAP_COLS].to_parquet(d / f"date={day}.parquet", index=False)
    save_selected(data_dir, sel)
    return frame, sel
