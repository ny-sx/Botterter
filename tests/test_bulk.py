"""Binance bulk history (botterter.data.bulk): parsing, resumable month units, views and the research cutoff."""
from __future__ import annotations

import asyncio
import io
import zipfile
from datetime import date

import pandas as pd
import pytest

from botterter.data import bulk
from botterter.data.bulk import Manifest, NotFound, days_of, months_between, parse, sync_unit, write_month

KLINE_HEADER = ("open_time,open,high,low,close,volume,close_time,quote_volume,count,taker_buy_volume,"
                "taker_buy_quote_volume,ignore")
METRICS_HEADER = ("create_time,symbol,sum_open_interest,sum_open_interest_value,count_toptrader_long_short_ratio,"
                  "sum_toptrader_long_short_ratio,count_long_short_ratio,sum_taker_long_short_vol_ratio")


def _zip(text: str, name: str = "x.csv") -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr(name, text)
    return buf.getvalue()


def _kline_rows(t0: int, n: int, px: float = 10.0, us: bool = False) -> list[str]:
    k = 1000 if us else 1
    return [f"{(t0 + i * 60_000) * k},{px},{px + 1},{px - 1},{px + i},5,{(t0 + i * 60_000 + 59_999) * k},50,7,2,20,0"
            for i in range(n)]


def test_parse_klines_with_and_without_header_and_microseconds():
    t0 = 1_796_428_800_000
    a = parse("bn_klines", _zip("\n".join([KLINE_HEADER, *_kline_rows(t0, 3)])), "BTC")
    b = parse("bn_klines", _zip("\n".join(_kline_rows(t0, 3))), "BTC")
    c = parse("bn_klines", _zip("\n".join([KLINE_HEADER, *_kline_rows(t0, 3, us=True)])), "BTC")
    for df in (a, b, c):
        assert list(df["ts"]) == [t0, t0 + 60_000, t0 + 120_000]
        assert list(df["close"]) == [10.0, 11.0, 12.0] and set(df["symbol"]) == {"BTC"}
        assert df["trades"].iloc[0] == 7 and df["taker_buy_quote_volume"].iloc[0] == 20
    p = parse("bn_premium", _zip("\n".join([KLINE_HEADER, *_kline_rows(t0, 2)])), "ETH")
    assert list(p.columns) == ["ts", "symbol", "open", "high", "low", "close"]


def test_parse_metrics_sorts_rows_and_uses_utc_ms():
    text = "\n".join([METRICS_HEADER,
                      "2026-12-05 00:05:00,BTCUSDT,2,200,1.5,1.4,1.3,0.9",
                      "2026-12-05 00:00:00,BTCUSDT,1,100,1.5,1.4,1.3,1.1"])
    df = parse("bn_metrics", _zip(text), "BTC")
    assert list(df["ts"]) == [1_796_428_800_000, 1_796_429_100_000]
    assert list(df["oi_usd"]) == [100.0, 200.0] and df["taker_buy_sell_ratio"].iloc[0] == 1.1


def test_calendar_helpers():
    assert months_between(date(2025, 11, 20), date(2026, 2, 1)) == ["2025-11", "2025-12", "2026-01", "2026-02"]
    assert days_of("2026-02", date(2026, 2, 3)) == ["2026-02-01", "2026-02-02", "2026-02-03"]
    assert len(days_of("2024-02", date.max)) == 29


def test_write_month_merges_daily_files(tmp_path):
    t0 = 1_796_428_800_000
    d1 = parse("bn_klines", _zip("\n".join(_kline_rows(t0, 2))), "BTC")
    d2 = parse("bn_klines", _zip("\n".join(_kline_rows(t0 + 60_000, 2, px=20.0))), "BTC")   # overlaps one minute
    write_month(tmp_path, "bn_klines", "2026-12", "BTC", d1, merge=True)
    n = write_month(tmp_path, "bn_klines", "2026-12", "BTC", d2, merge=True)
    out = pd.read_parquet(bulk.month_file(tmp_path, "bn_klines", "2026-12", "BTC"))
    assert n == 3 and list(out["ts"]) == [t0, t0 + 60_000, t0 + 120_000]
    assert out["close"].iloc[1] == 20.0                  # the newer file wins on overlap


class FakeFetcher:
    """Serves archives from a dict url -> bytes; anything else is a 404."""

    def __init__(self, files: dict[str, bytes]):
        self.files, self.requests = files, 0

    async def verified(self, url: str) -> bytes:
        self.requests += 1
        if url not in self.files:
            raise NotFound(url)
        return self.files[url]


def _day_zip(day: str) -> bytes:
    t0 = int(pd.Timestamp(day, tz="UTC").timestamp() * 1000)
    return _zip("\n".join(_kline_rows(t0, 2)))


def test_sync_unit_monthly_daily_partial_and_absent(tmp_path):
    man = Manifest(tmp_path / "m.sqlite")
    # complete month with a monthly archive
    f = FakeFetcher({bulk.url_for("bn_klines", "BTCUSDT", "2026-10"): _day_zip("2026-10-01")})
    st = asyncio.run(sync_unit(f, man, tmp_path, "bn_klines", "BTC", "BTCUSDT", "2026-10", date(2026, 12, 6)))
    assert st == "done" and man.unit("bn_klines", "BTC", "2026-10")[0] == "done"
    # current month: daily files up to yesterday; the newest day is not published yet -> partial, resumed later
    days = {bulk.url_for("bn_klines", "BTCUSDT", d): _day_zip(d) for d in ("2026-12-01", "2026-12-02", "2026-12-03")}
    f = FakeFetcher(days)
    st = asyncio.run(sync_unit(f, man, tmp_path, "bn_klines", "BTC", "BTCUSDT", "2026-12", date(2026, 12, 4)))
    assert st == "partial" and man.unit("bn_klines", "BTC", "2026-12")[2] == "2026-12-03"
    f.files[bulk.url_for("bn_klines", "BTCUSDT", "2026-12-04")] = _day_zip("2026-12-04")
    st = asyncio.run(sync_unit(f, man, tmp_path, "bn_klines", "BTC", "BTCUSDT", "2026-12", date(2026, 12, 4)))
    assert st == "partial" and man.unit("bn_klines", "BTC", "2026-12")[1] == 8   # 4 days x 2 rows, merged
    # a month with no data at all is remembered as absent (never fetched again)
    f = FakeFetcher({})
    st = asyncio.run(sync_unit(f, man, tmp_path, "bn_klines", "NEW", "NEWUSDT", "2026-09", date(2026, 12, 6)))
    assert st == "absent"
    n = f.requests
    assert asyncio.run(sync_unit(f, man, tmp_path, "bn_klines", "NEW", "NEWUSDT", "2026-09",
                                 date(2026, 12, 6))) == "absent" and f.requests == n


def test_bulk_views_respect_research_cutoffs(tmp_path, monkeypatch):
    from botterter.data.query import connect

    t0 = 1_796_428_800_000
    write_month(tmp_path, "bn_klines", "2026-12", "BTC", parse("bn_klines", _zip("\n".join(_kline_rows(t0, 10))),
                                                              "BTC"), merge=False)
    assert connect(tmp_path).execute("select count(*) from bn_klines").fetchone()[0] == 10
    monkeypatch.setenv("BOTTERTER_BULK_CUTOFF_MS", str(t0 + 4 * 60_000))
    assert connect(tmp_path).execute("select count(*) from bn_klines").fetchone()[0] == 5
    assert connect(tmp_path, respect_cutoff=False).execute("select count(*) from bn_klines").fetchone()[0] == 10
    monkeypatch.delenv("BOTTERTER_BULK_CUTOFF_MS")
    monkeypatch.setenv("BOTTERTER_RESEARCH_CUTOFF_MS", str(t0 + 1 * 60_000))   # the HL holdout also applies
    assert connect(tmp_path).execute("select count(*) from bn_klines").fetchone()[0] == 2


@pytest.mark.parametrize("coin,expected", [("BTC", ["BTCUSDT"]), ("kPEPE", ["1000PEPEUSDT", "PEPEUSDT", "kPEPEUSDT"])])
def test_symbol_candidates(coin, expected):
    from botterter.adapters.symbols import candidate_bases

    assert [f"{b}USDT" for b in candidate_bases(coin)] == expected
