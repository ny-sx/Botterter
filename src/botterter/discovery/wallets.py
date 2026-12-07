"""Wallet-follow forward test: do addresses flagged by `wallet_markout` keep winning AFTER they were flagged?

The wallet scanner selects takers on the last 24 h of their trades (in-sample). This module turns each flagged
address's LATER taker trades into ledger events of the virtual scanner `wallet_follow`: a copier who saw the trade
enters in the same direction (entry = first quote at or after trade + the ledger's delay) and holds for each
horizon. Selection (past window) and test (future trades) never overlap, which is exactly the "pick wallets on one
window, test on the next" hypothesis, run continuously on live data.

One observation per (address, coin, hour): the first trade of that hour decides the direction (later trades in the
hour are not known at decision time). An address is followed for `wallet_follow_days` after each flag.
"""
from __future__ import annotations

import json
import logging
from pathlib import Path

import duckdb

from ..data.query import range_sql
from .ledger import HOUR, SignalLedger

log = logging.getLogger(__name__)

SCANNER = "wallet_follow"
FLAG_SCANNER = "wallet_markout"


def update_wallet_follow(led: SignalLedger, data_dir: Path, now_ms: int) -> int:
    """Append copy-trade events for flagged addresses' trades since the last call. Returns events added."""
    cfg = led.cfg
    follow_ms = int(float(cfg.get("wallet_follow_days", 3)) * 24 * HOUR)
    lag = int(float(cfg.get("wallet_trade_lag_seconds", 120)) * 1000)
    cap = int(cfg.get("wallet_max_events_per_update", 3000))
    flags: dict[str, list[int]] = {}
    for sym, ts in led.db.execute("select symbol, ts from events where scanner = ? and ts > ?",
                                  (FLAG_SCANNER, now_ms - follow_ms - 7 * 24 * HOUR)):
        flags.setdefault(sym.split(":", 1)[-1].lower(), []).append(int(ts))
    row = led.db.execute("select value from meta where key = 'wallet_follow_wm'").fetchone()
    hi = now_ms - lag
    if row is not None:
        lo = int(row[0])
    else:   # first run: start at the oldest flag still inside its follow window
        live = [t for ts in flags.values() for t in ts if t + follow_ms > now_ms]
        lo = min(live) if live else hi
    if hi <= lo or not flags:
        led.db.execute("insert or replace into meta values ('wallet_follow_wm', ?)", (str(max(lo, hi)),))
        led.db.commit()
        return 0
    src = range_sql(data_dir, "trades", lo + 1, hi, "hyperliquid", dedup=False)
    if src is None:
        led.db.execute("insert or replace into meta values ('wallet_follow_wm', ?)", (str(hi),))
        led.db.commit()
        return 0
    addrs = ", ".join("'" + a.replace("'", "''") + "'" for a in flags)
    con = duckdb.connect()
    try:
        df = con.execute(f"""
            select taker, symbol, ts, side, usd from (
                select lower(case when side = 'B' then buyer else seller end) as taker, symbol, ts, side,
                       px * sz as usd, row_number() over (partition by lower(case when side = 'B' then buyer
                       else seller end), symbol, ts // {HOUR} order by ts, tid) as rn
                from {src} t where lower(case when side = 'B' then buyer else seller end) in ({addrs}))
            where rn = 1 order by ts""").df()
    finally:
        con.close()
    rows = []
    for r in df.itertuples():
        ts = int(r.ts)
        if not any(f <= ts <= f + follow_ms for f in flags.get(r.taker, [])):
            continue          # trade before the flag (in-sample) or after the follow window
        key = f"{r.taker}:{r.symbol}:{ts // HOUR}"
        direction = 1 if r.side == "B" else -1
        rows.append((ts, SCANNER, "wallet", r.symbol, direction, 0.0,
                     f"copy {r.taker[:10]}… {'buy' if direction > 0 else 'sell'} {r.symbol}",
                     json.dumps({"address": r.taker, "usd": round(float(r.usd), 2)}), None, "live", key))
        if len(rows) >= cap:
            hi = ts           # resume after the last event we kept
            log.warning("wallet_follow: capped at %d events in one update", cap)
            break
    cur = led.db.executemany(
        "insert or ignore into events (ts, scanner, family, symbol, direction, score, headline, metrics_json, version, "
        "source, dedup_key) values (?,?,?,?,?,?,?,?,?,?,?)", rows)
    led.db.execute("insert or replace into meta values ('wallet_follow_wm', ?)", (str(hi),))
    led.db.commit()
    return cur.rowcount if cur.rowcount is not None and cur.rowcount >= 0 else len(rows)
