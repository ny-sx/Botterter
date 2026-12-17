"""moomoo K-lines -> the eq_klines dataset.

Layout: data/eq_klines/ktype=<1d|60m|...>/year=<YYYY>/<code>.parquet (one writer, idempotent merge on ts).
Columns: ts (bar open, UTC ms), ts_close (bar final, UTC ms; see markets.py), date (local trading date), symbol
(moomoo code: JP.7203, US.AAPL), market, open, high, low, close, volume (shares), turnover (local currency),
adj_factor.

Prices are UNADJUSTED (real traded prices: lot sizes and minimum orders need them). adj_factor = a multiplicative
backward split / dividend factor built from moomoo's corporate-action events (equity/adjust.py, since 2026-12-16;
before, it was moomoo's HFQ close / raw close, which is additive for dividends and understated returns); price x
adj_factor is a total-return series. Backward adjustment keeps past values fixed when a new split or dividend happens.
Intraday bars take the factor of their trading date from the stored daily bars (NaN until the daily bar exists).
Bars without a positive close (moomoo sends all-zero extended-hours bars on some days) are not stored.

Intraday labels: moomoo keys intraday bars by their close ("end", config intraday_time_key). With "end",
ts_close = key and ts = key - bar length, clipped to the previous bar's close of the same day (JP lunch break,
the US 15:30-16:00 half bar); with "start", the reverse.
"""
from __future__ import annotations

import logging
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from ..fsutil import replace_atomic
from .markets import KTYPES, SESSIONS, at_local_time, is_extended, local_to_utc_ms, market_of

log = logging.getLogger(__name__)

DATASET = "eq_klines"
MIN = 60_000
SCHEMA = pa.schema([
    ("ts", pa.int64()), ("ts_close", pa.int64()), ("date", pa.string()), ("symbol", pa.string()),
    ("market", pa.string()), ("open", pa.float64()), ("high", pa.float64()), ("low", pa.float64()),
    ("close", pa.float64()), ("volume", pa.float64()), ("turnover", pa.float64()), ("adj_factor", pa.float64()),
])
COLS = [f.name for f in SCHEMA]


def normalize(raw: pd.DataFrame, code: str, ktype: str, label: str = "end",
              adj: pd.DataFrame | None = None, day_factor: dict[str, float] | None = None,
              keep_key: bool = False) -> pd.DataFrame:
    """raw: moomoo request_history_kline frame (time_key, open, high, low, close, volume, turnover).
    adj: the HFQ frame of the same daily request (daily bars); day_factor: date -> factor (intraday bars)."""
    if raw is None or raw.empty:
        return pd.DataFrame(columns=COLS)
    mk = market_of(code)
    s = SESSIONS[mk]
    bar_min = KTYPES[ktype][1]
    df = raw.copy()
    df["time_key"] = df["time_key"].astype(str)
    df = df.drop_duplicates("time_key", keep="last").sort_values("time_key").reset_index(drop=True)
    out = pd.DataFrame({"date": df["time_key"].str.slice(0, 10)})
    if bar_min == 0:
        out["ts"] = at_local_time(out["date"], s.open, s.tz).to_numpy()
        out["ts_close"] = at_local_time(out["date"], s.close, s.tz).to_numpy()
    else:
        key = local_to_utc_ms(df["time_key"], s.tz).to_numpy()
        length = bar_min * MIN
        same_day_prev = out["date"].eq(out["date"].shift(1)).to_numpy()
        same_day_next = out["date"].eq(out["date"].shift(-1)).to_numpy()
        if label == "end":
            close = key
            prev_close = np.r_[np.iinfo(np.int64).min, key[:-1]]
            open_ = np.where(same_day_prev, np.maximum(key - length, prev_close), key - length)
            tod = pd.to_datetime(df["time_key"]).dt.time
            early = 0 if is_extended(ktype) else int((tod <= s.open).sum())
            if early:
                log.warning("%s %s: %d bar(s) keyed at or before the %s open; check intraday_time_key", code, ktype,
                            early, s.open)
        else:
            open_ = key
            nxt = np.r_[key[1:], np.iinfo(np.int64).max]
            sess_close = at_local_time(out["date"], s.close, s.tz).to_numpy()
            close = np.minimum(key + length, sess_close)
            close = np.where(same_day_next, np.minimum(close, nxt), close)
        out["ts"] = open_.astype("int64")
        out["ts_close"] = np.asarray(close, dtype="int64")
    out["symbol"] = code
    out["market"] = mk
    for c in ("open", "high", "low", "close", "volume", "turnover"):
        out[c] = pd.to_numeric(df[c], errors="coerce").astype("float64") if c in df else np.nan
    if adj is not None and not adj.empty:
        a = adj.assign(time_key=adj["time_key"].astype(str)).drop_duplicates("time_key", keep="last")
        hfq = df[["time_key"]].merge(a[["time_key", "close"]], on="time_key", how="left")["close"].to_numpy()
        with np.errstate(divide="ignore", invalid="ignore"):
            out["adj_factor"] = np.where(out["close"] > 0, hfq / out["close"].to_numpy(), np.nan)
    elif day_factor:
        f = out["date"].map(day_factor).astype("float64")
        if is_extended(ktype):          # overnight bars on non-trading dates (Sunday evening): the last known factor
            f = f.ffill()
        out["adj_factor"] = f
    else:
        out["adj_factor"] = np.nan
    out["time_key"] = df["time_key"].to_numpy()
    out = out[out["close"] > 0]
    return out[COLS + (["time_key"] if keep_key else [])].reset_index(drop=True)


def symbol_file(data_dir: Path, ktype: str, year: str, code: str) -> Path:
    return data_dir / DATASET / f"ktype={ktype}" / f"year={year}" / f"{code}.parquet"


def write(data_dir: Path, ktype: str, df: pd.DataFrame) -> int:
    """Merge rows into the per-(symbol, year) files. Idempotent: a later row with the same ts replaces the old one."""
    if df.empty:
        return 0
    n = 0
    for (code, year), part in df.groupby([df["symbol"], df["date"].str.slice(0, 4)]):
        p = symbol_file(data_dir, ktype, year, code)
        p.parent.mkdir(parents=True, exist_ok=True)
        if p.exists():
            part = pd.concat([pq.read_table(p).to_pandas(), part], ignore_index=True)
        part = part.drop_duplicates("ts", keep="last").sort_values("ts").reset_index(drop=True)
        tmp = p.with_suffix(".parquet.tmp")
        pq.write_table(pa.Table.from_pandas(part[COLS], schema=SCHEMA, preserve_index=False), tmp,
                       compression="zstd")
        replace_atomic(tmp, p)
        n += len(part)
    return n


def _files(data_dir: Path, ktype: str, code: str) -> list[Path]:
    return sorted((data_dir / DATASET / f"ktype={ktype}").glob(f"year=*/{code}.parquet"))


def last_date(data_dir: Path, ktype: str, code: str) -> str | None:
    files = _files(data_dir, ktype, code)
    if not files:
        return None
    d = pq.read_table(files[-1], columns=["date"]).column("date").to_pylist()
    return max(d) if d else None


def daily_factors(data_dir: Path, code: str) -> dict[str, float]:
    files = _files(data_dir, "1d", code)
    if not files:
        return {}
    df = pd.concat([pq.read_table(p, columns=["date", "adj_factor"]).to_pandas() for p in files])
    df = df.dropna()
    return dict(zip(df["date"], df["adj_factor"].astype(float)))


def update_symbol(client, data_dir: Path, code: str, ktype: str, start: str, today: date, now_ms: int,
                  label: str = "end", overlap_days: int = 5, events=None) -> int:
    """Fetch new bars of one symbol (from the stored last date minus an overlap, else from `start`). Returns rows
    stored. Bars not final at now_ms (the running session's bar) are dropped; the overlap fetches them again later.
    Daily bars first: intraday bars take their adjustment factor from them. events: the code's corporate actions
    (adjust.events_of); None = not fetched yet: new daily rows carry on the last stored factor."""
    last = last_date(data_dir, ktype, code)
    begin = start
    if last:
        begin = max(start, (date.fromisoformat(last) - timedelta(days=overlap_days)).isoformat())
    end = today.isoformat()
    raw = client.history(code, ktype, begin, end, adjusted=False)
    if raw is None or raw.empty:
        return 0
    if KTYPES[ktype][1] == 0:
        df = normalize(raw, code, ktype, label)
        df = df[df["ts_close"] <= now_ms]
        prev = daily_factors(data_dir, code)
        if prev:                                    # placeholder until adjust.apply_daily (and when no events)
            last = prev[max(prev)]
            df = df.assign(adj_factor=df["date"].map(prev).fillna(last))
        write(data_dir, ktype, df)
        from . import adjust

        if adjust.apply_daily(data_dir, code, events) is None and not prev:
            log.warning("%s: no corporate-action events and no stored factor: adj_factor stays NaN", code)
        return len(df)
    df = normalize(raw, code, ktype, label, day_factor=daily_factors(data_dir, code))
    df = df[df["ts_close"] <= now_ms]
    write(data_dir, ktype, df)
    return len(df)
