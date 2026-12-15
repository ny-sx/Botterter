"""Reference data of the moomoo domain: trading calendars (moomoo) and USD/JPY (FRED, public).

eq_calendar  data/eq_calendar.parquet: market, date (local), kind (WHOLE / MORNING / AFTERNOON = half day),
             ts = that date 00:00 UTC (for the research cutoff). Future days are included as far as moomoo publishes.
usdjpy       data/usdjpy.parquet: the Fed's noon New York USD/JPY (FRED DEXJPUS), ts = that day 00:00 UTC, one row per
             US business day. Published with a lag of about a week; for causal use take the latest row whose date + 1
             day is before your decision time (the noon rate of day D is not known at D 00:00).
"""
from __future__ import annotations

import io
import urllib.request
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

CALENDAR_FILE = "eq_calendar.parquet"
FX_FILE = "usdjpy.parquet"
FRED_URL = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=DEXJPUS&cosd={start}"
USER_AGENT = "botterter-bulk/1.0"


def _day_ms(dates: pd.Series) -> pd.Series:
    return (pd.to_datetime(dates, utc=True) - pd.Timestamp("1970-01-01", tz="UTC")) // pd.Timedelta(milliseconds=1)


def refresh_calendar(client, data_dir: Path, markets: list[str], start: str, end: str) -> int:
    """Trading days per market, requested in chunks of < 1 year (moomoo's range limit)."""
    rows = []
    for mk in markets:
        d0, d1 = date.fromisoformat(start), date.fromisoformat(end)
        while d0 <= d1:
            e = min(d1, d0 + timedelta(days=360))
            for r in client.trading_days(mk, d0.isoformat(), e.isoformat()):
                rows.append((mk, str(r["time"])[:10], str(r.get("trade_date_type", "WHOLE"))))
            d0 = e + timedelta(days=1)
    if not rows:
        return 0
    df = pd.DataFrame(rows, columns=["market", "date", "kind"]).drop_duplicates(["market", "date"], keep="last")
    df["ts"] = _day_ms(df["date"]).astype("int64")
    df = df.sort_values(["market", "date"]).reset_index(drop=True)
    df[["ts", "market", "date", "kind"]].to_parquet(data_dir / CALENDAR_FILE, index=False)
    return len(df)


def refresh_usdjpy(data_dir: Path, start: str = "2015-01-01") -> int:
    req = urllib.request.Request(FRED_URL.format(start=start), headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=60) as r:
        df = pd.read_csv(io.BytesIO(r.read()))
    return write_usdjpy(data_dir, df)


def write_usdjpy(data_dir: Path, csv_frame: pd.DataFrame) -> int:
    df = csv_frame.copy()
    df.columns = ["date", "rate"]
    df["rate"] = pd.to_numeric(df["rate"], errors="coerce")
    df = df.dropna()
    df["ts"] = _day_ms(df["date"]).astype("int64")
    out = df[["ts", "rate"]].sort_values("ts").reset_index(drop=True)
    out.to_parquet(data_dir / FX_FILE, index=False)
    return len(out)
