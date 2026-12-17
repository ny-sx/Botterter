"""Binance USD-M bulk history from data.binance.vision, for the coins we also trade on Hyperliquid.

Why: Hyperliquid data in the lake starts in late 2026 (1m) and covers ~200 days (1h). Event studies of intraday
hypotheses (liquidation overshoot, OI shocks, BTC->alt lag, listing drift) need years. Binance publishes them free.

Datasets (one file per canonical coin and month: data/<dataset>/month=YYYY-MM/<COIN>.parquet):
- bn_klines   1m OHLCV + quote volume, trade count, taker-buy volume
- bn_metrics  5m open interest (base / USD), top-trader and global long/short ratios, taker buy/sell volume ratio
- bn_premium  1m premium index (perp vs index) OHLC
- bn_funding  settled funding rates (rate per interval, interval_h; monthly archives only, added 2026-12-09)
Coins use Hyperliquid names (kPEPE = Binance 1000PEPEUSDT). Every file is checked against Binance's SHA-256 before
it is stored. state/bulk_manifest.sqlite makes the download resumable and remembers what does not exist.
Complete months come from monthly archives; the current month (and metrics, which are daily-only) from daily files.
Explore/confirm: research sessions only see bulk rows older than `bulk_confirm_days` (BOTTERTER_BULK_CUTOFF_MS);
the newest year is reserved for confirming hypotheses (see wiki/methods/discovery.md).
"""
from __future__ import annotations

import asyncio
import hashlib
import io
import logging
import os
import sqlite3
import time
import zipfile
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from ..fsutil import replace_atomic
from ..adapters.symbols import candidate_bases
from ..config import PROJECT_ROOT

log = logging.getLogger(__name__)

BASE_URL = "https://data.binance.vision/data/futures/um"
USER_AGENT = "botterter-bulk/1.0"
MANIFEST = PROJECT_ROOT / "state" / "bulk_manifest.sqlite"

_KLINE_COLS = ["open_time", "open", "high", "low", "close", "volume", "close_time", "quote_volume", "count",
               "taker_buy_volume", "taker_buy_quote_volume", "ignore"]

SCHEMAS: dict[str, pa.Schema] = {
    "bn_klines": pa.schema([("ts", pa.int64()), ("symbol", pa.string()), ("open", pa.float64()),
                            ("high", pa.float64()), ("low", pa.float64()), ("close", pa.float64()),
                            ("volume", pa.float64()), ("quote_volume", pa.float64()), ("trades", pa.int64()),
                            ("taker_buy_volume", pa.float64()), ("taker_buy_quote_volume", pa.float64())]),
    "bn_premium": pa.schema([("ts", pa.int64()), ("symbol", pa.string()), ("open", pa.float64()),
                             ("high", pa.float64()), ("low", pa.float64()), ("close", pa.float64())]),
    "bn_metrics": pa.schema([("ts", pa.int64()), ("symbol", pa.string()), ("oi", pa.float64()),
                             ("oi_usd", pa.float64()), ("top_ls_accounts", pa.float64()),
                             ("top_ls_positions", pa.float64()), ("ls_accounts", pa.float64()),
                             ("taker_buy_sell_ratio", pa.float64())]),
    "bn_funding": pa.schema([("ts", pa.int64()), ("symbol", pa.string()), ("rate", pa.float64()),
                             ("interval_h", pa.float64())]),
}


@dataclass(frozen=True)
class Spec:
    path: str          # under {BASE_URL}/{monthly|daily}/
    file: str          # file name; {sym} and {period}
    monthly: bool      # monthly archives exist
    daily: bool = True # daily archives exist


SPECS = {
    "bn_klines": Spec("klines/{sym}/1m", "{sym}-1m-{period}.zip", True),
    "bn_premium": Spec("premiumIndexKlines/{sym}/1m", "{sym}-1m-{period}.zip", True),
    "bn_metrics": Spec("metrics/{sym}", "{sym}-metrics-{period}.zip", False),
    "bn_funding": Spec("fundingRate/{sym}", "{sym}-fundingRate-{period}.zip", True, daily=False),
}


def url_for(dataset: str, sym: str, period: str) -> str:
    s = SPECS[dataset]
    freq = "monthly" if len(period) == 7 else "daily"
    return f"{BASE_URL}/{freq}/{s.path.format(sym=sym)}/{s.file.format(sym=sym, period=period)}"


# ---------------------------------------------------------------------------------------------------- parsing
def _csv_from_zip(blob: bytes) -> pd.DataFrame:
    z = zipfile.ZipFile(io.BytesIO(blob))
    name = next(n for n in z.namelist() if n.endswith(".csv"))
    raw = z.read(name)
    first = raw.split(b"\n", 1)[0]
    header = not first[:1].isdigit()           # older archives have no header row
    return pd.read_csv(io.BytesIO(raw), header=0 if header else None)


def _ms(x: pd.Series) -> pd.Series:
    """Epoch timestamps in ms (some newer archives use microseconds)."""
    x = pd.to_numeric(x, errors="coerce").astype("float64")
    return (x.where(x < 1e14, x / 1000.0)).round().astype("int64")


def parse(dataset: str, blob: bytes, coin: str) -> pd.DataFrame:
    df = _csv_from_zip(blob)
    if dataset in ("bn_klines", "bn_premium"):
        if not isinstance(df.columns[0], str) or df.columns[0] != "open_time":
            df.columns = _KLINE_COLS[: len(df.columns)]
        out = pd.DataFrame({"ts": _ms(df["open_time"]), "symbol": coin})
        for c in ("open", "high", "low", "close"):
            out[c] = pd.to_numeric(df[c], errors="coerce")
        if dataset == "bn_klines":
            out["volume"] = pd.to_numeric(df["volume"], errors="coerce")
            out["quote_volume"] = pd.to_numeric(df["quote_volume"], errors="coerce")
            out["trades"] = pd.to_numeric(df["count"], errors="coerce").fillna(0).astype("int64")
            out["taker_buy_volume"] = pd.to_numeric(df["taker_buy_volume"], errors="coerce")
            out["taker_buy_quote_volume"] = pd.to_numeric(df["taker_buy_quote_volume"], errors="coerce")
    elif dataset == "bn_funding":
        if not isinstance(df.columns[0], str) or df.columns[0] != "calc_time":
            df.columns = ["calc_time", "funding_interval_hours", "last_funding_rate"][: len(df.columns)]
        out = pd.DataFrame({"ts": _ms(df["calc_time"]), "symbol": coin,
                            "rate": pd.to_numeric(df["last_funding_rate"], errors="coerce"),
                            "interval_h": pd.to_numeric(df["funding_interval_hours"], errors="coerce")})
    else:
        ts = pd.to_datetime(df["create_time"], utc=True, format="%Y-%m-%d %H:%M:%S", errors="coerce")
        ok = ts.notna().to_numpy()
        # via a Timedelta: astype("int64") would depend on pandas' internal unit (s / us / ns)
        ms = (ts[ok] - pd.Timestamp("1970-01-01", tz="UTC")) // pd.Timedelta(milliseconds=1)
        out = pd.DataFrame({"ts": ms.astype("int64").to_numpy(), "symbol": coin})
        for dst, src in (("oi", "sum_open_interest"), ("oi_usd", "sum_open_interest_value"),
                         ("top_ls_accounts", "count_toptrader_long_short_ratio"),
                         ("top_ls_positions", "sum_toptrader_long_short_ratio"),
                         ("ls_accounts", "count_long_short_ratio"),
                         ("taker_buy_sell_ratio", "sum_taker_long_short_vol_ratio")):
            out[dst] = (pd.to_numeric(df.loc[ok, src], errors="coerce").to_numpy() if src in df.columns
                        else float("nan"))
    return out.dropna(subset=["ts"]).drop_duplicates("ts").sort_values("ts").reset_index(drop=True)


def month_file(data_dir: Path, dataset: str, month: str, coin: str) -> Path:
    return data_dir / dataset / f"month={month}" / f"{coin}.parquet"


def write_month(data_dir: Path, dataset: str, month: str, coin: str, df: pd.DataFrame, merge: bool) -> int:
    """Store one coin-month atomically. merge=True keeps rows already stored (daily files arriving one by one)."""
    p = month_file(data_dir, dataset, month, coin)
    p.parent.mkdir(parents=True, exist_ok=True)
    if merge and p.exists():
        old = pq.read_table(p).to_pandas()
        df = pd.concat([old, df]).drop_duplicates("ts", keep="last").sort_values("ts")
    table = pa.Table.from_pandas(df.reset_index(drop=True), schema=SCHEMAS[dataset], preserve_index=False)
    tmp = p.with_suffix(".parquet.tmp")
    pq.write_table(table, tmp, compression="zstd")
    replace_atomic(tmp, p)
    return table.num_rows


# ---------------------------------------------------------------------------------------------------- manifest
MANIFEST_SCHEMA = """
create table if not exists units (
    dataset text, coin text, month text, status text,   -- done | partial | absent
    rows integer, last_day text, updated real, primary key (dataset, coin, month));
create table if not exists symbols (coin text primary key, binance text, checked real);
"""


class Manifest:
    def __init__(self, path: Path | None = None):
        self.path = Path(path or MANIFEST)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(self.path, timeout=60)
        self.db.executescript(MANIFEST_SCHEMA)

    def unit(self, dataset: str, coin: str, month: str) -> tuple | None:
        return self.db.execute("select status, rows, last_day from units where dataset=? and coin=? and month=?",
                               (dataset, coin, month)).fetchone()

    def set_unit(self, dataset: str, coin: str, month: str, status: str, rows: int, last_day: str | None) -> None:
        self.db.execute("insert or replace into units values (?,?,?,?,?,?,?)",
                        (dataset, coin, month, status, rows, last_day, time.time()))
        self.db.commit()

    def symbols(self) -> dict[str, str]:
        return {c: b for c, b in self.db.execute("select coin, binance from symbols where binance is not null")}

    def set_symbol(self, coin: str, binance: str | None) -> None:
        self.db.execute("insert or replace into symbols values (?,?,?)", (coin, binance, time.time()))
        self.db.commit()

    def summary(self) -> pd.DataFrame:
        return pd.read_sql_query("select dataset, status, count(*) as units, sum(rows) as rows, min(month) as first, "
                                 "max(month) as last from units group by 1, 2 order by 1, 2", self.db)


# ---------------------------------------------------------------------------------------------------- download
class NotFound(Exception):
    pass


class Fetcher:
    def __init__(self, concurrency: int = 8, retries: int = 4):
        self.sem = asyncio.Semaphore(concurrency)
        self.retries = retries
        self.session = None
        self.requests = 0

    async def __aenter__(self):
        import aiohttp

        self.session = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=120),
                                             headers={"User-Agent": USER_AGENT})
        return self

    async def __aexit__(self, *exc):
        await self.session.close()

    async def _get(self, url: str) -> bytes:
        for attempt in range(self.retries + 1):
            try:
                async with self.sem:
                    self.requests += 1
                    async with self.session.get(url) as r:
                        if r.status == 404:
                            raise NotFound(url)
                        if r.status == 200:
                            return await r.read()
                        err = f"HTTP {r.status}"
            except NotFound:
                raise
            except Exception as e:  # network errors: retry with backoff
                err = f"{type(e).__name__}: {e}"
            if attempt < self.retries:
                await asyncio.sleep(2 ** attempt)
        raise RuntimeError(f"{url}: {err}")

    async def verified(self, url: str) -> bytes:
        """The archive, checked against Binance's published SHA-256 (raises NotFound for 404)."""
        blob, ck = await asyncio.gather(self._get(url), self._get(url + ".CHECKSUM"))
        want = ck.decode("ascii", "replace").split()[0].lower()
        got = hashlib.sha256(blob).hexdigest()
        if got != want:
            raise RuntimeError(f"{url}: checksum mismatch")
        return blob


def months_between(first: date, last: date) -> list[str]:
    out, y, m = [], first.year, first.month
    while (y, m) <= (last.year, last.month):
        out.append(f"{y:04d}-{m:02d}")
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def days_of(month: str, until: date) -> list[str]:
    y, m = int(month[:4]), int(month[5:])
    d = date(y, m, 1)
    out = []
    while d.month == m and d <= until:
        out.append(d.isoformat())
        d += timedelta(days=1)
    return out


async def resolve_symbols(f: Fetcher, man: Manifest, coins: dict[str, tuple[int, float]]) -> dict[str, str]:
    """canonical coin -> Binance symbol. coins: coin -> (a ts with a known Binance 1h close in the lake, that close).
    The candidate whose daily 1m archive closes within 2 % of the lake's price at that hour wins."""
    known = man.symbols()
    checked = {c for (c,) in man.db.execute("select coin from symbols")}

    async def one(coin: str, ts: int, px: float):
        day = datetime.fromtimestamp(ts / 1000, tz=timezone.utc).date().isoformat()
        try:
            for base in candidate_bases(coin):
                sym = f"{base}USDT"
                try:
                    df = parse("bn_klines", await f.verified(url_for("bn_klines", sym, day)), coin)
                except NotFound:
                    continue
                row = df[(df["ts"] >= ts) & (df["ts"] < ts + 3_600_000)]
                if len(row) and px > 0 and abs(float(row["close"].iloc[-1]) / px - 1) < 0.02:
                    return coin, sym, True
            return coin, None, True
        except Exception as e:      # network trouble: decide on a later run instead of recording "no symbol"
            log.warning("bulk: cannot resolve %s now: %s", coin, e)
            return coin, None, False

    todo = [(c, ts, px) for c, (ts, px) in coins.items() if c not in checked]
    for coin, sym, ok in await asyncio.gather(*(one(*t) for t in todo)):
        if not ok:
            continue
        man.set_symbol(coin, sym)
        if sym:
            known[coin] = sym
    return {c: s for c, s in known.items() if c in coins}


async def sync_unit(f: Fetcher, man: Manifest, data_dir: Path, dataset: str, coin: str, sym: str, month: str,
                    yesterday: date) -> str:
    """Bring one coin-month up to date. Returns its status."""
    st = man.unit(dataset, coin, month)
    if st and st[0] in ("done", "absent"):
        return st[0]
    month_ended = days_of(month, date.max)[-1] <= yesterday.isoformat()
    if SPECS[dataset].monthly and month_ended and not st:
        try:
            df = parse(dataset, await f.verified(url_for(dataset, sym, month)), coin)
            rows = await asyncio.to_thread(write_month, data_dir, dataset, month, coin, df, False)
            man.set_unit(dataset, coin, month, "done", rows, days_of(month, date.max)[-1])
            return "done"
        except NotFound:
            pass   # not listed for the whole month (or the monthly archive is not published yet): try daily
    if not SPECS[dataset].daily:
        return "pending"   # monthly-only dataset (funding): the current month arrives once its archive is published
    last = st[2] if st else None
    days = [d for d in days_of(month, yesterday) if last is None or d > last]
    frames, got_any, last_ok = [], False, last
    for d in days:
        try:
            frames.append(parse(dataset, await f.verified(url_for(dataset, sym, d)), coin))
            got_any, last_ok = True, d
        except NotFound:
            if d >= (yesterday - timedelta(days=2)).isoformat():
                break      # the newest days may not be published yet; retry on the next run
    rows = st[1] if st else 0
    if frames:
        rows = await asyncio.to_thread(write_month, data_dir, dataset, month, coin, pd.concat(frames), True)
    if not got_any and not st and month_ended:
        man.set_unit(dataset, coin, month, "absent", 0, None)
        return "absent"
    complete = month_ended and last_ok is not None and last_ok >= days_of(month, date.max)[-1]
    status = "done" if complete or (month_ended and frames == [] and st is not None) else "partial"
    man.set_unit(dataset, coin, month, status, int(rows or 0), last_ok)
    return status


def lake_coins(data_dir: Path) -> dict[str, tuple[int, float, int, int]]:
    """Coins with Binance 1h history in the lake: coin -> (reference ts, close there, first ts, last ts). The
    reference hour is the latest one at least 2 days old, so Binance's daily archive for it is published."""
    import duckdb

    src = (data_dir / "candles_1h" / "exchange=binanceusdm").as_posix() + "/*/*.parquet"
    ref_before = int(time.time() * 1000) - 2 * 86_400_000
    con = duckdb.connect()
    try:
        rows = con.execute(f"""select symbol, max(ts) filter (where ts < {ref_before}),
                                      arg_max(close, ts) filter (where ts < {ref_before}), min(ts), max(ts)
                               from read_parquet('{src}', union_by_name=true) group by symbol
                               having count(*) filter (where ts < {ref_before}) > 0""").fetchall()
    finally:
        con.close()
    return {r[0]: (int(r[1]), float(r[2]), int(r[3]), int(r[4])) for r in rows}


async def sync(data_dir: Path, datasets: list[str], days: dict[str, int], coins: list[str] | None = None,
               concurrency: int = 8, progress=None) -> dict:
    """Download / update the bulk datasets. Idempotent: done units are skipped, partial ones are extended."""
    man = Manifest()
    lake = lake_coins(data_dir)
    if coins:
        lake = {c: v for c, v in lake.items() if c in coins}
    yesterday = datetime.now(timezone.utc).date() - timedelta(days=1)
    stats = {"done": 0, "partial": 0, "absent": 0, "failed": 0, "pending": 0}
    async with Fetcher(concurrency) as f:
        symbols = await resolve_symbols(f, man, {c: (v[0], v[1]) for c, v in lake.items()})
        jobs = []
        for ds in datasets:
            first = yesterday - timedelta(days=int(days[ds]))
            for coin, sym in sorted(symbols.items()):
                coin_first = datetime.fromtimestamp(lake[coin][2] / 1000, tz=timezone.utc).date()
                coin_last = datetime.fromtimestamp(lake[coin][3] / 1000, tz=timezone.utc).date()
                for month in months_between(max(first, coin_first.replace(day=1)), min(yesterday, coin_last)):
                    jobs.append((ds, coin, sym, month))
        total = len(jobs)

        async def run(job):
            ds, coin, sym, month = job
            try:
                st = await sync_unit(f, man, data_dir, ds, coin, sym, month, yesterday)
            except Exception as e:
                log.warning("bulk %s %s %s failed: %s", ds, coin, month, e)
                st = "failed"
            stats[st] += 1
            if progress:
                progress(sum(stats.values()), total, f.requests)

        # bounded fan-out: units of one coin-month are independent; requests are limited by the semaphore
        for i in range(0, len(jobs), 64):
            await asyncio.gather(*(run(j) for j in jobs[i:i + 64]))
        stats["requests"] = f.requests
    stats["coins"] = len(symbols)
    return stats


# ---------------------------------------------------------------------------------------------------- extended
# Extended universe (2026-12-09): 1m klines of EVERY Binance USD-M USDT perpetual, including settled / delisted
# ones that exchangeInfo still lists, for event studies (announcements, listings, delistings) that need more
# events than the ~95 coins we can trade on HL, and with less survivorship bias. Klines only. Canonical name =
# base asset without the 1000.. prefix; names that clash with an HL coin are skipped. The list is in
# data/bulk_extra.json; `discovery.screen.bulk_coins(data_dir, "hl")` excludes these coins.
EXTRA_FILE = "bulk_extra.json"
EXCHANGE_INFO = "https://fapi.binance.com/fapi/v1/exchangeInfo"


def extra_coins(data_dir: Path) -> dict[str, dict]:
    import json

    p = data_dir / EXTRA_FILE
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def _exchange_info(timeout: float = 30) -> list[dict]:
    import json
    import urllib.request

    req = urllib.request.Request(EXCHANGE_INFO, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8")).get("symbols", [])


def plan_extra(info: list[dict], taken_symbols: set[str], hl_names: set[str]) -> dict[str, dict]:
    """canonical coin -> {symbol, onboard_ms, delivery_ms, status} for USDT perpetuals not already in the HL set."""
    import re

    out: dict[str, dict] = {}
    for s in info:
        if s.get("contractType") != "PERPETUAL" or s.get("quoteAsset") != "USDT" or s["symbol"] in taken_symbols:
            continue
        coin = re.sub(r"^1000+", "", s.get("baseAsset") or "")
        if not coin or coin in hl_names or ("k" + coin) in hl_names or coin in out:
            continue
        deliv = float(s.get("deliveryDate") or 0)
        out[coin] = {"symbol": s["symbol"], "onboard_ms": float(s.get("onboardDate") or 0),
                     "delivery_ms": deliv if 0 < deliv < 4e12 else None, "status": s.get("status")}
    return out


async def sync_extra(data_dir: Path, days: int, concurrency: int = 8, progress=None,
                     info: list[dict] | None = None) -> dict:
    """Download / update bn_klines for the extended universe (idempotent, like sync)."""
    import json

    man = Manifest()
    hl = man.symbols()
    plan = plan_extra(info if info is not None else _exchange_info(), set(hl.values()), set(hl))
    old = extra_coins(data_dir)
    old.update(plan)
    (data_dir / EXTRA_FILE).write_text(json.dumps(old, indent=0, sort_keys=True), encoding="utf-8")
    yesterday = datetime.now(timezone.utc).date() - timedelta(days=1)
    first = yesterday - timedelta(days=int(days))
    stats = {"done": 0, "partial": 0, "absent": 0, "failed": 0, "pending": 0}
    jobs = []
    for coin, m in sorted(plan.items()):
        start = max(first, datetime.fromtimestamp(m["onboard_ms"] / 1000, tz=timezone.utc).date()
                    if m["onboard_ms"] else first)
        end = yesterday
        if m.get("delivery_ms"):
            end = min(end, datetime.fromtimestamp(m["delivery_ms"] / 1000, tz=timezone.utc).date())
        if start > end:
            continue
        for month in months_between(start.replace(day=1), end):
            jobs.append(("bn_klines", coin, m["symbol"], month))
    total = len(jobs)
    async with Fetcher(concurrency) as f:
        async def run(job):
            ds, coin, sym, month = job
            try:
                st = await sync_unit(f, man, data_dir, ds, coin, sym, month, yesterday)
            except Exception as e:
                log.warning("bulk extra %s %s failed: %s", coin, month, e)
                st = "failed"
            stats[st] += 1
            if progress:
                progress(sum(stats.values()), total, f.requests)

        for i in range(0, len(jobs), 64):
            await asyncio.gather(*(run(j) for j in jobs[i:i + 64]))
        stats["requests"] = f.requests
    stats["coins"] = len(plan)
    return stats
