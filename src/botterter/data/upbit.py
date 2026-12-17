"""Upbit KRW hourly history and the kimchi premium (added 2026-12-12).

Why: Korean retail is a counterparty you can see in prices. When it chases a coin, the coin's KRW price on Upbit
runs above its dollar price elsewhere (capital controls slow the arbitrage). This is data the lake did not have.

Datasets:
- up_klines  data/up_klines/month=YYYY-MM/<COIN>.parquet: Upbit KRW-<ticker> 1h candles, ts = candle OPEN time (UTC
             ms), close in KRW per ONE canonical unit (kPEPE = 1000 PEPE: Upbit's price x 1000), value_krw = traded
             KRW in the hour. Hours without a trade have no row. Coins = the HL coins with Binance bulk history that
             Upbit lists in KRW today (delisted Upbit markets are missing). Since 2023-12 (the bulk start).
- usdkrw     data/usdkrw.parquet: the Fed's noon New York USD/KRW rate (FRED DEXKOUS), one row per business day,
             ts = that day 00:00 UTC. Published with a lag of about a week.
- data/upbit_markets.json: canonical coin -> {ticker, mult, median_gap}; a ticker whose price is not within 10 % of
  the Binance price (median over its overlap) is a different token with the same name and is skipped.

Derived (kimchi_frame), per hour h, known at h + 1 h (the Upbit candle's close):
- kimchi      ln(Upbit coin / Upbit BTC) - ln(Binance coin / Binance BTC): the coin's premium in Korea relative to
              BTC's. Needs no exchange rate, so it is free of the KRW/USD capital-control premium.
- kimchi_mkt  ln(Upbit BTC in KRW / USDKRW) - ln(Binance BTC): the market-wide Korean premium. USDKRW = the rate of
              the latest business day D with D + 1 day <= the hour's close (a day's noon rate is never used early).
Binance prices are the close of the minute bar ending at h + 1 h. Research sessions see up_klines like the Binance
bulk datasets (up to `bulk.confirm_days` before now).
(since 2026-12-17, human decision "a": where Korean retail trades, by volume rather than price)
- up_value_usd     the hour's Upbit KRW traded value in USD-equivalent, converted at Binance BTC / Upbit BTC of that
                   hour (no FX lag; it removes the market-wide premium too). 0 for hours without an Upbit trade
                   inside the coin's Upbit history, NaN outside it.
- korea_share      up_value_usd / (up_value_usd + the hour's Binance USD-M quote volume): the Korean share of the
                   coin's traded value (Binance perp as the global reference; NaN without Binance volume).
- korea_share_24h  the same over the trailing 24 hours (sums of both sides; needs >= 12 hours).
"""
from __future__ import annotations

import io
import json
import logging
import math
import re
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
from ..fsutil import replace_atomic

log = logging.getLogger(__name__)

API = "https://api.upbit.com/v1"
FRED_URL = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=DEXKOUS&cosd={start}"
USER_AGENT = "botterter-bulk/1.0"
HOUR = 3_600_000
MIN = 60_000
DAY = 86_400_000
MARKETS_FILE = "upbit_markets.json"
FX_FILE = "usdkrw.parquet"
START = "2023-12-01"
MAX_GAP = 0.10                  # |median ln gap| above this = a different token under the same ticker
SCHEMA = pa.schema([("ts", pa.int64()), ("symbol", pa.string()), ("close", pa.float64()), ("value_krw", pa.float64())])


def _get_json(url: str, retries: int = 4):
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            if e.code == 429 and attempt < retries:
                time.sleep(1.0 + attempt)
                continue
            if attempt >= retries:
                raise
        except Exception:
            if attempt >= retries:
                raise
        time.sleep(2 ** attempt)


def _mult(binance_symbol: str) -> int:
    m = re.match(r"^(1000+)", binance_symbol)
    return int(m.group(1)) if m else 1


def plan_markets(krw_tickers: set[str], symbols: dict[str, str]) -> dict[str, dict]:
    """canonical coin -> {ticker, mult} for the HL coins whose base asset Upbit lists in KRW.
    symbols: canonical coin -> Binance symbol (bulk manifest)."""
    out = {}
    for coin, sym in symbols.items():
        base = sym[:-4] if sym.endswith("USDT") else sym
        mult = _mult(base)
        plain = base[len(str(mult)):] if mult > 1 else base
        for t in (plain, coin.lstrip("k")):
            if t in krw_tickers:
                out[coin] = {"ticker": t, "mult": mult}
                break
    if "BTC" in symbols and "BTC" in krw_tickers:
        out["BTC"] = {"ticker": "BTC", "mult": 1}
    return out


def month_file(data_dir: Path, month: str, coin: str) -> Path:
    return data_dir / "up_klines" / f"month={month}" / f"{coin}.parquet"


def _write(data_dir: Path, coin: str, df: pd.DataFrame) -> int:
    """Merge rows into the coin's month files (idempotent)."""
    if df.empty:
        return 0
    n = 0
    months = pd.to_datetime(df["ts"], unit="ms", utc=True).dt.strftime("%Y-%m")
    for m, part in df.groupby(months):
        p = month_file(data_dir, m, coin)
        p.parent.mkdir(parents=True, exist_ok=True)
        if p.exists():
            part = pd.concat([pq.read_table(p).to_pandas(), part]).drop_duplicates("ts", keep="last")
        part = part.sort_values("ts").reset_index(drop=True)
        tmp = p.with_suffix(".parquet.tmp")
        pq.write_table(pa.Table.from_pandas(part, schema=SCHEMA, preserve_index=False), tmp, compression="zstd")
        replace_atomic(tmp, p)
        n += len(part)
    return n


def last_ts(data_dir: Path, coin: str) -> int | None:
    files = sorted((data_dir / "up_klines").glob(f"month=*/{coin}.parquet"))
    if not files:
        return None
    t = pq.read_table(files[-1], columns=["ts"]).column("ts").to_numpy()
    return int(t.max()) if len(t) else None


def fetch_candles(ticker: str, since_ms: int, until_ms: int, pause: float = 0.15) -> pd.DataFrame:
    """1h candles of KRW-<ticker> with open time in [since_ms, until_ms), newest first from the API, paged back."""
    rows, to = [], until_ms
    while to > since_ms:
        iso = datetime.fromtimestamp(to / 1000, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        page = _get_json(f"{API}/candles/minutes/60?market=KRW-{ticker}&count=200&to={iso}") or []
        time.sleep(pause)
        if not page:
            break
        for c in page:
            t = int(pd.Timestamp(c["candle_date_time_utc"], tz="UTC").value // 1_000_000)
            if since_ms <= t < until_ms:
                rows.append((t, float(c["trade_price"]), float(c["candle_acc_trade_price"])))
        oldest = int(pd.Timestamp(page[-1]["candle_date_time_utc"], tz="UTC").value // 1_000_000)
        if oldest >= to:
            break
        to = oldest
        if len(page) < 200:
            break
    return pd.DataFrame(rows, columns=["ts", "close", "value_krw"]).drop_duplicates("ts")


def refresh_fx(data_dir: Path) -> int:
    req = urllib.request.Request(FRED_URL.format(start=START), headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=60) as r:
        df = pd.read_csv(io.BytesIO(r.read()))
    df.columns = ["date", "rate"]
    df["rate"] = pd.to_numeric(df["rate"], errors="coerce")
    df = df.dropna()
    df["ts"] = (pd.to_datetime(df["date"], utc=True) - pd.Timestamp("1970-01-01", tz="UTC")) // pd.Timedelta(milliseconds=1)
    out = df[["ts", "rate"]].astype({"ts": "int64"}).sort_values("ts").reset_index(drop=True)
    out.to_parquet(data_dir / FX_FILE, index=False)
    return len(out)


def load_fx(data_dir: Path) -> pd.DataFrame:
    p = data_dir / FX_FILE
    return pd.read_parquet(p) if p.exists() else pd.DataFrame(columns=["ts", "rate"])


def markets(data_dir: Path) -> dict[str, dict]:
    p = data_dir / MARKETS_FILE
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def _median_gap(data_dir: Path, coin: str, mult: int) -> float:
    """Median ln(Upbit KRW x mult / (Binance USDT x Upbit BTC/Binance BTC)) over the stored overlap: ~0 for the same
    token (the kimchi premium is a few %), large for a different token that shares the ticker."""
    import duckdb

    con = duckdb.connect()
    try:
        up = (data_dir / "up_klines").as_posix()
        bn = (data_dir / "bn_klines").as_posix()
        r = con.execute(f"""
            with u as (select ts, close from read_parquet('{up}/month=*/{coin}.parquet')),
                 ub as (select ts, close from read_parquet('{up}/month=*/BTC.parquet')),
                 b as (select ts - {59 * MIN} as ts, close from read_parquet('{bn}/month=*/{coin}.parquet')
                       where ts % {HOUR} = {59 * MIN}),
                 bb as (select ts - {59 * MIN} as ts, close from read_parquet('{bn}/month=*/BTC.parquet')
                        where ts % {HOUR} = {59 * MIN})
            select median(ln(u.close * {mult} / ub.close) - ln(b.close / bb.close))
            from u join ub using (ts) join b using (ts) join bb using (ts)""").fetchone()
        return float(r[0]) if r and r[0] is not None else float("nan")
    except Exception:
        return float("nan")
    finally:
        con.close()


def sync(data_dir: Path, symbols: dict[str, str], progress=None) -> dict:
    """Download / extend up_klines for every HL coin Upbit lists in KRW, refresh USDKRW, validate tickers."""
    krw = {m["market"][4:] for m in _get_json(f"{API}/market/all?isDetails=false") if m["market"].startswith("KRW-")}
    plan = plan_markets(krw, symbols)
    start = int(pd.Timestamp(START, tz="UTC").value // 1_000_000)
    now = (int(time.time() * 1000) // HOUR) * HOUR            # only complete hours
    stats = {"coins": 0, "rows": 0, "failed": 0, "skipped_mismatch": 0}
    old = markets(data_dir)
    order = ["BTC"] + sorted(c for c in plan if c != "BTC")  # BTC first: the ticker check needs it
    for i, coin in enumerate(order):
        if coin not in plan:
            continue
        m = plan[coin]
        try:
            lt = last_ts(data_dir, coin)
            df = fetch_candles(m["ticker"], (lt + HOUR) if lt is not None else start, now)
            df["close"] = df["close"] * m["mult"]
            df["symbol"] = coin
            stats["rows"] += _write(data_dir, coin, df[["ts", "symbol", "close", "value_krw"]])
            gap = old.get(coin, {}).get("median_gap")
            if gap is None or not math.isfinite(gap):
                gap = 0.0 if coin == "BTC" else _median_gap(data_dir, coin, 1)
            ok = math.isfinite(gap) and abs(gap) <= MAX_GAP
            old[coin] = {**m, "median_gap": gap, "ok": bool(ok)}
            stats["coins"] += 1
            stats["skipped_mismatch"] += int(not ok)
        except Exception as e:
            log.warning("upbit %s failed: %s", coin, e)
            stats["failed"] += 1
        if progress:
            progress(i + 1, len(order))
    (data_dir / MARKETS_FILE).write_text(json.dumps(old, indent=0, sort_keys=True), encoding="utf-8")
    try:
        stats["fx_days"] = refresh_fx(data_dir)
    except Exception as e:
        log.warning("usdkrw refresh failed: %s", e)
        stats["fx_days"] = 0
    return stats


# ---------------------------------------------------------------------------------------------------- derived
UPBIT_COLS = ("kimchi", "kimchi_mkt", "up_value_usd", "korea_share", "korea_share_24h")


def _up_hours(con, data_dir: Path, coin: str, lo: int, hi: int) -> pd.DataFrame:
    files = sorted((data_dir / "up_klines").glob(f"month=*/{coin}.parquet"))
    if not files:
        return pd.DataFrame(columns=["ts", "close", "value_krw"])
    fl = ", ".join(f"'{p.as_posix()}'" for p in files)
    return con.execute(f"select ts, close, value_krw from read_parquet([{fl}]) where ts between {int(lo)} and "
                       f"{int(hi)} order by ts").df()


def _up_span(con, data_dir: Path, coin: str) -> tuple[int, int] | None:
    """First and last stored Upbit hour of the coin (an hour inside the span without a row had no trade)."""
    files = sorted((data_dir / "up_klines").glob(f"month=*/{coin}.parquet"))
    if not files:
        return None
    fl = ", ".join(f"'{p.as_posix()}'" for p in files)
    r = con.execute(f"select min(ts), max(ts) from read_parquet([{fl}])").fetchone()
    return (int(r[0]), int(r[1])) if r and r[0] is not None else None


def _bn_hour_volume(con, data_dir: Path, coin: str, lo: int, hi: int) -> pd.DataFrame:
    """Binance USD-M quote volume per hour (keyed by the hour's open time); empty without the column or data."""
    files = sorted((data_dir / "bn_klines").glob(f"month=*/{coin}.parquet"))
    if not files:
        return pd.DataFrame(columns=["ts", "bq"])
    fl = ", ".join(f"'{p.as_posix()}'" for p in files)
    try:
        return con.execute(f"select (ts // {HOUR}) * {HOUR} as ts, sum(quote_volume) as bq, count(*) as n "
                           f"from read_parquet([{fl}]) where ts between {int(lo)} and {int(hi) + HOUR - MIN} "
                           "group by 1 order by 1").df()
    except Exception as e:                   # optional: kimchi must not depend on it
        log.warning("binance hourly volume for %s unavailable: %s", coin, e)
        return pd.DataFrame(columns=["ts", "bq"])


def _bn_hours(con, data_dir: Path, coin: str, lo: int, hi: int) -> pd.DataFrame:
    """Binance close of the minute bar ending at each hour's end, keyed by the hour's open time."""
    files = sorted((data_dir / "bn_klines").glob(f"month=*/{coin}.parquet"))
    if not files:
        return pd.DataFrame(columns=["ts", "close"])
    fl = ", ".join(f"'{p.as_posix()}'" for p in files)
    return con.execute(f"select ts - {59 * MIN} as ts, close from read_parquet([{fl}]) "
                       f"where ts % {HOUR} = {59 * MIN} and ts between {int(lo)} and {int(hi) + HOUR} and close > 0 "
                       "order by ts").df()


def kimchi_frame(data_dir: Path, coin: str, lo: int, hi: int, con=None) -> pd.DataFrame:
    """Columns ts_avail (ms, = hour open + 1 h: when the value is known) and UPBIT_COLS (kimchi, kimchi_mkt,
    up_value_usd, korea_share, korea_share_24h; see the module docstring). Empty when the coin has no validated
    Upbit market. For BTC, kimchi is 0 by construction (only kimchi_mkt carries information)."""
    import duckdb

    empty = pd.DataFrame(columns=["ts_avail", *UPBIT_COLS])
    info = markets(data_dir).get(coin)
    if not info or not info.get("ok"):
        return empty
    own = con is None
    con = con or duckdb.connect()
    try:
        lo2 = int(lo) - 26 * HOUR                     # 24 h of warm-up for korea_share_24h
        u, ub = _up_hours(con, data_dir, coin, lo2, hi), _up_hours(con, data_dir, "BTC", lo2, hi)
        b, bb = _bn_hours(con, data_dir, coin, lo2, hi), _bn_hours(con, data_dir, "BTC", lo2, hi)
        bq = _bn_hour_volume(con, data_dir, coin, lo2, hi)
        span = _up_span(con, data_dir, coin)
    finally:
        if own:
            con.close()
    if u.empty or ub.empty or b.empty or bb.empty:
        return empty
    f = (bb.rename(columns={"close": "bb"}).merge(ub[["ts", "close"]].rename(columns={"close": "ub"}), on="ts",
                                                   how="inner")
         .merge(b.rename(columns={"close": "b"}), on="ts", how="left")
         .merge(u.rename(columns={"close": "u"}), on="ts", how="left"))
    f["ts_avail"] = f["ts"].astype(np.int64) + HOUR
    f["kimchi"] = np.log(f["u"] / f["ub"]) - np.log(f["b"] / f["bb"])
    # traded value: KRW -> USD-equivalent at this hour's Binance BTC / Upbit BTC
    inside = (f["ts"] >= span[0]) & (f["ts"] <= span[1]) if span else pd.Series(False, index=f.index)
    vkrw = f["value_krw"].where(f["value_krw"].notna() | ~inside, 0.0).where(inside)
    f["up_value_usd"] = vkrw * f["bb"] / f["ub"]
    if not bq.empty:
        full = bq[bq["n"] >= 50][["ts", "bq"]] if "n" in bq else bq      # hours with most of their minutes only
        f = f.merge(full, on="ts", how="left")
    else:
        f["bq"] = np.nan
    tot = f["up_value_usd"] + f["bq"]
    f["korea_share"] = (f["up_value_usd"] / tot).where(tot > 0)
    r = f.set_index(pd.to_datetime(f["ts"], unit="ms", utc=True))[["up_value_usd", "bq"]]
    both = r.notna().all(axis=1)
    s_up = r["up_value_usd"].where(both).rolling("24h", min_periods=12).sum()
    s_bq = r["bq"].where(both).rolling("24h", min_periods=12).sum()
    n_ok = both.astype(float).rolling("24h").sum()
    f["korea_share_24h"] = (s_up / (s_up + s_bq)).where((n_ok >= 12) & ((s_up + s_bq) > 0)).to_numpy()
    fx = load_fx(data_dir)
    if len(fx):
        fx = fx.assign(ts_avail=fx["ts"].astype(np.int64) + DAY)[["ts_avail", "rate"]].sort_values("ts_avail")
        f = pd.merge_asof(f.sort_values("ts_avail"), fx, on="ts_avail", direction="backward", tolerance=7 * DAY)
        f["kimchi_mkt"] = np.log(f["ub"] / f["rate"]) - np.log(f["bb"])
    else:
        f["kimchi_mkt"] = np.nan
    f = f[f["ts"] >= int(lo) - 2 * HOUR]              # the warm-up hours only fed the 24 h sums
    return f[["ts_avail", *UPBIT_COLS]].reset_index(drop=True)
