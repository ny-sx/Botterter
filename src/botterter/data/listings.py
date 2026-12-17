"""Listing calendar (added 2026-12-09): when each coin was listed on Binance USD-M and first seen on Hyperliquid.

data/listings.parquet, one row per canonical coin:
- bn_symbol, bn_onboard_ms   Binance USD-M perpetual listing time (exchangeInfo `onboardDate`), bn_status,
  bn_delivery_ms (settlement time of a delisted / delisting contract, else NaN)
- hl_first_seen_ms           first Hyperliquid 1h bar in the lake; hl_history_start_ms is when that history begins,
                             so a coin first seen at the history start was listed at or before it (unknown exactly)
Refreshed by `botterter bulk` (public exchangeInfo, no key). Coins delisted from Binance before the bulk history
was downloaded have no price data here (survivorship): listing studies are fine, delisting studies are not.
"""
from __future__ import annotations

import json
import logging
import urllib.request
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
from ..fsutil import replace_atomic

log = logging.getLogger(__name__)
EXCHANGE_INFO = "https://fapi.binance.com/fapi/v1/exchangeInfo"


def listings_path(data_dir: Path) -> Path:
    return data_dir / "listings.parquet"


def fetch_binance(timeout: float = 30) -> list[dict]:
    req = urllib.request.Request(EXCHANGE_INFO, headers={"User-Agent": "botterter-listings/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8")).get("symbols", [])


def hl_first_seen(data_dir: Path) -> tuple[dict[str, int], int | None]:
    src = (data_dir / "candles_1h" / "exchange=hyperliquid").as_posix() + "/*/*.parquet"
    if not list((data_dir / "candles_1h" / "exchange=hyperliquid").glob("*/*.parquet")):
        return {}, None
    con = duckdb.connect()
    try:
        rows = con.execute(f"select symbol, min(ts) from read_parquet('{src}', union_by_name=true) group by 1").fetchall()
    finally:
        con.close()
    first = {s: int(t) for s, t in rows}
    return first, (min(first.values()) if first else None)


def build(data_dir: Path, symbols: dict[str, str], bn_info: list[dict] | None = None) -> pd.DataFrame:
    """symbols: canonical coin -> Binance symbol (bulk manifest)."""
    info = {s["symbol"]: s for s in (bn_info if bn_info is not None else fetch_binance())
            if s.get("contractType") == "PERPETUAL"}
    hl, hl_start = hl_first_seen(data_dir)
    rows = []
    for coin in sorted(set(symbols) | set(hl)):
        sym = symbols.get(coin)
        s = info.get(sym or "", {})
        deliv = s.get("deliveryDate")
        rows.append({"coin": coin, "bn_symbol": sym, "bn_onboard_ms": float(s["onboardDate"]) if s.get("onboardDate") else np.nan,
                     "bn_status": s.get("status"),
                     "bn_delivery_ms": float(deliv) if deliv and float(deliv) < 4e12 else np.nan,   # 2100-01-01 = none
                     "hl_first_seen_ms": float(hl[coin]) if coin in hl else np.nan,
                     "hl_history_start_ms": float(hl_start) if hl_start else np.nan})
    return pd.DataFrame(rows)


def refresh(data_dir: Path, symbols: dict[str, str]) -> int:
    df = build(data_dir, symbols)
    p = listings_path(data_dir)
    tmp = p.with_suffix(".parquet.tmp")
    df.to_parquet(tmp, index=False)
    replace_atomic(tmp, p)
    return len(df)


def load(data_dir: Path) -> pd.DataFrame:
    p = listings_path(data_dir)
    return pd.read_parquet(p) if p.exists() else pd.DataFrame(columns=["coin", "bn_onboard_ms", "hl_first_seen_ms"])


def onboard_ms(data_dir: Path) -> dict[str, float]:
    """Binance USD-M listing time per coin: the listing calendar (HL coins), else the extended universe's
    onboardDate (data/bulk_extra.json; since 2026-12-09, before that listed_days was NaN for those ~550 coins)."""
    from .bulk import extra_coins

    out = {k: float(v["onboard_ms"]) for k, v in extra_coins(data_dir).items()
           if isinstance(v, dict) and v.get("onboard_ms") is not None and pd.notna(v.get("onboard_ms"))}
    df = load(data_dir)
    out.update({r.coin: float(r.bn_onboard_ms) for r in df.itertuples() if pd.notna(r.bn_onboard_ms)})
    return out
