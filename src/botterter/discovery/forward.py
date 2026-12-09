"""Forward-track CONFIRMED screen hypotheses on live Hyperliquid data, inside the signal ledger.

A hypothesis confirmed on Binance history (screen.py) is only a lead for us: we trade on Hyperliquid, whose
liquidity, participants and costs differ. Every 15 minutes (`botterter scan`) its events() runs on recent HL 1m data
and new events are recorded in the ledger as scanner `hyp:<name>`, where they get the same markouts, e-values and
e-BH promotion as scanner hits. Only the exact file version that passed confirmation is tracked.

HL frame columns (same names as the Binance frames): open high low close volume trades from HL 1m candles;
quote_volume = volume x close; oi / oi_usd / premium from market_ctx (60 s, forward-filled); btc_close = HL BTC.
taker_buy_quote_volume, taker_buy_sell_ratio and top_ls_positions do not exist on HL and are NaN, so hypotheses
that need them do not fire here.
"""
from __future__ import annotations

import json
import logging
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

from ..config import PROJECT_ROOT
from ..data.query import range_sql
from .ledger import HOUR, MIN, SignalLedger

log = logging.getLogger(__name__)
DAY = 24 * HOUR


def hl_frames(data_dir: Path, start_ms: int, end_ms: int) -> dict[str, pd.DataFrame]:
    """Per coin: HL 1m bars on a complete minute grid with market_ctx columns (known at each bar's close)."""
    con = duckdb.connect()
    try:
        csrc = range_sql(data_dir, "candles", start_ms, end_ms, "hyperliquid")
        if csrc is None:
            return {}
        c = con.execute(f"select symbol, ts, open, high, low, close, volume, trades from {csrc} t "
                        f"order by symbol, ts").df()
        xsrc = range_sql(data_dir, "market_ctx", start_ms - HOUR, end_ms, "hyperliquid")
        x = (con.execute(f"select symbol, ts, open_interest as oi, open_interest_usd as oi_usd, premium, "
                         f"funding_rate / coalesce(nullif(funding_interval_h, 0), 1) as funding_rate_h "
                         f"from {xsrc} t order by symbol, ts").df() if xsrc is not None else pd.DataFrame())
    finally:
        con.close()
    if c.empty:
        return {}
    btc = c[c["symbol"] == "BTC"].set_index("ts")["close"]
    out = {}
    for sym, g in c.groupby("symbol", sort=False):
        grid = pd.DataFrame({"ts": np.arange(int(g["ts"].iloc[0]), int(g["ts"].iloc[-1]) + MIN, MIN, dtype=np.int64)})
        f = grid.merge(g.drop(columns="symbol"), on="ts", how="left")
        f["quote_volume"] = f["volume"] * f["close"]
        xs = x[x["symbol"] == sym].drop(columns="symbol") if not x.empty else pd.DataFrame()
        if len(xs):
            # a ctx snapshot stamped before the bar's CLOSE is known at the decision
            f["_close_ts"] = f["ts"] + MIN
            f = pd.merge_asof(f, xs.rename(columns={"ts": "_ctx_ts"}).sort_values("_ctx_ts"), left_on="_close_ts",
                              right_on="_ctx_ts", direction="backward", tolerance=10 * MIN)
            f = f.drop(columns=["_close_ts", "_ctx_ts"])
        else:
            f[["oi", "oi_usd", "premium", "funding_rate_h"]] = np.nan
        for col in ("taker_buy_quote_volume", "taker_buy_sell_ratio", "top_ls_positions"):
            f[col] = np.nan
        f["btc_close"] = f["ts"].map(btc).astype(float) if sym != "BTC" else f["close"]
        f.index = pd.to_datetime(f["ts"], unit="ms", utc=True)
        out[sym] = f
    return out


def update_confirmed(led: SignalLedger, data_dir: Path, now_ms: int, root: Path = PROJECT_ROOT,
                     hyp_ledger=None) -> int:
    """Record new HL events of every confirmed hypothesis. Returns events added."""
    from .screen import HypothesisLedger, clean_events, load_hypothesis

    hl = hyp_ledger or HypothesisLedger()
    confirmed = hl.confirmed(include_pilot=True)     # pilot-lane confirmations are forward-tracked too
    if not confirmed:
        return 0
    frames_cache: dict[int, dict[str, pd.DataFrame]] = {}
    added = 0
    for c in confirmed:
        name, version = c["name"], c["version"]
        path = root / "hypotheses" / f"{name}.py"
        try:
            hyp = load_hypothesis(path, root)
        except Exception as e:
            log.warning("confirmed hypothesis %s cannot be loaded: %s", name, e)
            continue
        if getattr(hyp.module, "KIND", "event") == "cross":
            continue      # a confirmed cross hypothesis goes on as a strategy (gate -> paper), not as ledger events
        if hyp.version != version:
            log.warning("hypothesis %s changed since its confirmation (%s != %s): not tracked", name, hyp.version,
                        version)
            continue
        key = f"hyp_wm:{name}:{version}"
        row = led.db.execute("select value from meta where key = ?", (key,)).fetchone()
        last = int(row[0]) if row else now_ms - HOUR
        warm = int(float(getattr(hyp.module, "WARMUP_DAYS", 2)) * DAY)
        start = last - warm
        if start not in frames_cache:
            frames_cache.clear()
            frames_cache[start] = hl_frames(data_dir, start, now_ms)
        frames = frames_cache[start]
        if not frames:
            continue
        hi = max(int(f["ts"].iloc[-1]) for f in frames.values()) + MIN       # newest bar close we have
        refractory = int(getattr(hyp.module, "REFRACTORY_MINUTES", 120))
        rows = []
        for sym, f in frames.items():
            try:
                ev = clean_events(hyp.module.events(f.copy()), f, refractory)
            except Exception as e:
                log.warning("hypothesis %s failed on %s: %s", name, sym, e)
                continue
            for t, d in zip(ev.index, ev["direction"]):
                ts = int(t.value // 1_000_000) + MIN                        # decision at the bar's close
                if last < ts <= hi:
                    rows.append((ts, f"hyp:{name}", hyp.module.FAMILY, sym, int(d), 0.0,
                                 f"{name} {'up' if d > 0 else 'down'} {sym}", json.dumps({"version": version}),
                                 version, "live", f"hyp:{name}:{version}:{sym}:{ts}:{int(d)}"))
        cur = led.db.executemany(
            "insert or ignore into events (ts, scanner, family, symbol, direction, score, headline, metrics_json, "
            "version, source, dedup_key) values (?,?,?,?,?,?,?,?,?,?,?)", rows)
        led.db.execute("insert or replace into meta values (?, ?)", (key, str(hi)))
        led.db.commit()
        added += max(cur.rowcount or 0, 0)
    return added
