"""Dukascopy's free history: bid and ask candles -> data/fx_duka (the MT5 domain's long history).

XM's terminal serves only a limited history, so explore / confirm research needs another source, the role Binance's
bulk files play for HL. Dukascopy (a Swiss bank / ECN) publishes candles of FX, metals, index and commodity CFDs and
some stocks since ~2003. Its prices are not XM's: use it for signals and the shape of returns, and XM's own quotes
(fx_quotes) for costs.

File format (checked 2026-12-18 on EURUSD, USDJPY, XAUUSD, USA500IDXUSD): LZMA-compressed records of 24 bytes,
big-endian (uint32 seconds from the file's start, uint32 open, close, low, high, float32 volume); the URL month is
0-based; hour candles come in one file per month, minute candles in one per day; times are UTC. Prices are integers
divided by an instrument-specific scale (EURUSD 1e5, USDJPY / XAUUSD / indices 1e3, BTCUSD 1e1, natural gas 1e4):
config/fx.yaml `dukascopy.instruments` gives each one. Rows without volume (the feed's filler for closed hours) are
dropped. The server answers bursts with HTTP 503: requests are paced (`sleep_s`) and backed off, and a run that is
still refused stops and resumes next time (finished months are never fetched again).

Layout: data/fx_duka/tf=<H1|M1>/symbol=<instrument>/<YYYY-MM>.parquet with ts (UTC ms, bar open), bid_open ..
bid_close, ask_open .. ask_close, volume. The view `fx_duka` is cut like the Binance bulk data (research sessions see
it up to `bulk.confirm_days` before now: the newest year is for confirmations).
"""
from __future__ import annotations

import logging
import lzma
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from ..fsutil import replace_atomic

log = logging.getLogger(__name__)

BASE = "https://datafeed.dukascopy.com/datafeed"
_REC = np.dtype([("t", ">u4"), ("o", ">u4"), ("c", ">u4"), ("l", ">u4"), ("h", ">u4"), ("v", ">f4")])
COLUMNS = ["ts", "bid_open", "bid_high", "bid_low", "bid_close", "ask_open", "ask_high", "ask_low", "ask_close",
           "volume"]
SCHEMA = pa.schema([("ts", pa.int64())] + [(c, pa.float64()) for c in COLUMNS[1:]])
TFS = ("H1", "M1")


class DukaThrottled(RuntimeError):
    pass


def candle_url(inst: str, side: str, tf: str, day: date) -> str:
    if tf == "H1":
        return f"{BASE}/{inst}/{day.year}/{day.month - 1:02d}/{side}_candles_hour_1.bi5"
    return f"{BASE}/{inst}/{day.year}/{day.month - 1:02d}/{day.day:02d}/{side}_candles_min_1.bi5"


def decode(raw: bytes | None, start_ms: int, scale: float) -> pd.DataFrame:
    """One .bi5 candle file -> ts, open, high, low, close, volume (prices divided by `scale`)."""
    if not raw:
        return pd.DataFrame(columns=["ts", "open", "high", "low", "close", "volume"])
    a = np.frombuffer(lzma.decompress(raw), dtype=_REC)
    return pd.DataFrame({"ts": start_ms + a["t"].astype("int64") * 1000, "open": a["o"] / scale,
                         "high": a["h"] / scale, "low": a["l"] / scale, "close": a["c"] / scale,
                         "volume": a["v"].astype("float64")})


def merge_sides(bid: pd.DataFrame, ask: pd.DataFrame) -> pd.DataFrame:
    b = bid.rename(columns={c: f"bid_{c}" for c in ("open", "high", "low", "close")})
    a = ask.rename(columns={c: f"ask_{c}" for c in ("open", "high", "low", "close")}).rename(columns={"volume": "ask_v"})
    m = b.merge(a, on="ts", how="inner")
    m = m[(m["volume"] > 0) | (m["ask_v"] > 0)]
    return m[COLUMNS].sort_values("ts").reset_index(drop=True)


class Fetcher:
    def __init__(self, sleep_s: float = 2.0, retries: int = 5, backoff_s: float = 20.0, opener=None):
        self.sleep_s, self.retries, self.backoff_s = sleep_s, retries, backoff_s
        self._open = opener or (lambda req, timeout: urlopen(req, timeout=timeout))
        self._last = 0.0
        self.requests = 0

    def get(self, url: str) -> bytes | None:
        """bytes; None when the file does not exist (404: before the instrument's history, a closed day)."""
        for i in range(self.retries + 1):
            wait = self.sleep_s - (time.monotonic() - self._last)
            if wait > 0:
                time.sleep(wait)
            self._last = time.monotonic()
            self.requests += 1
            try:
                with self._open(Request(url, headers={"User-Agent": "Mozilla/5.0"}), 60) as r:
                    return r.read()
            except HTTPError as e:
                if e.code == 404:
                    return None
                err = f"HTTP {e.code}"
            except (URLError, OSError) as e:
                err = repr(e)
            if i < self.retries:
                time.sleep(self.backoff_s * (i + 1))
        raise DukaThrottled(f"{url}: still refused after {self.retries} retries ({err})")


def _month_start(d: date) -> date:
    return d.replace(day=1)


def _next_month(d: date) -> date:
    return (d.replace(day=28) + timedelta(days=4)).replace(day=1)


def _ms(d: date) -> int:
    return int(datetime(d.year, d.month, d.day, tzinfo=timezone.utc).timestamp() * 1000)


def file_path(data_dir: Path, tf: str, inst: str, month: date) -> Path:
    return data_dir / "fx_duka" / f"tf={tf}" / f"symbol={inst}" / f"{month:%Y-%m}.parquet"


def _write(df: pd.DataFrame, p: Path) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".parquet.tmp")
    pq.write_table(pa.Table.from_pandas(df[COLUMNS], schema=SCHEMA, preserve_index=False), tmp, compression="zstd")
    replace_atomic(tmp, p)


def month_frame(f: Fetcher, inst: str, scale: float, tf: str, month: date, last_day: date,
                first_day: date | None = None) -> pd.DataFrame:
    if tf == "H1":
        start = _ms(month)
        return merge_sides(decode(f.get(candle_url(inst, "BID", tf, month)), start, scale),
                           decode(f.get(candle_url(inst, "ASK", tf, month)), start, scale))
    parts, d = [], first_day or month
    while d <= last_day and d.month == month.month:
        start = _ms(d)
        parts.append(merge_sides(decode(f.get(candle_url(inst, "BID", tf, d)), start, scale),
                                 decode(f.get(candle_url(inst, "ASK", tf, d)), start, scale)))
        d += timedelta(days=1)
    parts = [p for p in parts if len(p)]
    return pd.concat(parts, ignore_index=True) if parts else pd.DataFrame(columns=COLUMNS)


def update(data_dir: Path, cfg: dict, tf: str = "H1", instruments: list[str] | None = None, start: str | None = None,
           budget_min: float = 120.0, fetcher: Fetcher | None = None, today: date | None = None) -> dict:
    """Fetch every finished month (H1) or day (M1, the current month's file is extended) not stored yet.

    Resumable: a month file is written only when complete, so a stopped run (budget, 503s) loses at most the month it
    was in. Returns counts."""
    if tf not in TFS:
        raise ValueError(f"tf must be one of {TFS}")
    dc = cfg["dukascopy"]
    inst_scale: dict[str, float] = dc["instruments"]
    names = instruments or (list(inst_scale) if tf == "H1" else list(dc["m1"]))
    unknown = [n for n in names if n not in inst_scale]
    if unknown:
        raise ValueError(f"no price scale for {unknown}: add them to config/fx.yaml dukascopy.instruments")
    f = fetcher or Fetcher(sleep_s=float(dc["sleep_s"]))
    today = today or datetime.now(timezone.utc).date()
    yesterday = today - timedelta(days=1)
    first = date.fromisoformat(start or (dc["start"] if tf == "H1" else dc["m1_start"]))
    deadline = time.monotonic() + budget_min * 60
    res = {"files": 0, "rows": 0, "skipped": 0, "stopped": None}
    try:
        for inst in names:
            m = _month_start(first)
            while m <= yesterday:
                nxt = _next_month(m)
                complete = nxt <= today                # the whole month has passed (UTC)
                p = file_path(data_dir, tf, inst, m)
                if tf == "H1" and not complete:
                    break                              # the month file appears only after the month
                if p.exists() and complete and not _is_partial(p):
                    res["skipped"] += 1
                    m = nxt
                    continue
                if time.monotonic() > deadline:
                    res["stopped"] = "budget"
                    return res
                old, from_day = None, None
                if tf == "M1" and p.exists():          # extend a partial month from its last stored day
                    old = pq.read_table(p).to_pandas()
                    if len(old):
                        from_day = datetime.fromtimestamp(int(old["ts"].max()) / 1000, tz=timezone.utc).date()
                df = month_frame(f, inst, float(inst_scale[inst]), tf, m, min(yesterday, nxt - timedelta(days=1)),
                                 first_day=from_day)
                if old is not None and len(old):
                    df = pd.concat([old[old["ts"] < _ms(from_day)], df], ignore_index=True)
                _write(df, p)
                if tf == "M1" and not complete:
                    _mark_partial(p, True)
                elif _is_partial(p):
                    _mark_partial(p, False)
                res["files"] += 1
                res["rows"] += len(df)
                log.info("dukascopy %s %s %s: %d rows", tf, inst, f"{m:%Y-%m}", len(df))
                m = nxt
    except DukaThrottled as e:
        res["stopped"] = str(e)
        log.warning("dukascopy: %s (resumes next run)", e)
    return res


def _is_partial(p: Path) -> bool:
    return p.with_suffix(".partial").exists()


def _mark_partial(p: Path, on: bool) -> None:
    flag = p.with_suffix(".partial")
    if on:
        flag.write_text("month not finished when written\n", encoding="utf-8")
    elif flag.exists():
        flag.unlink()
