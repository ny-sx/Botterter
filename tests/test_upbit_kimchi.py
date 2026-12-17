"""Upbit KRW history and the kimchi premium (2026-12-12)."""
import json

import numpy as np
import pandas as pd

from botterter.data import upbit
from botterter.discovery.cross import _add_kimchi
from botterter.discovery.screen import HOUR, MIN, _merge_kimchi

T0 = 1_735_689_600_000          # 2025-01-01 00:00 UTC
HOURS = 48


BQ_MIN = 10_000.0               # Binance quote volume per minute -> $600k per hour


def _bn(tmp_path, coin, px):
    d = tmp_path / "bn_klines" / "month=2025-01"
    d.mkdir(parents=True, exist_ok=True)
    ts = T0 + np.arange(HOURS * 60, dtype=np.int64) * MIN
    pd.DataFrame({"ts": ts, "close": np.full(len(ts), float(px)),
                  "quote_volume": np.full(len(ts), BQ_MIN)}).to_parquet(d / f"{coin}.parquet", index=False)


def _up(tmp_path, coin, krw_by_hour, hours=None):
    hours = np.arange(HOURS) if hours is None else np.asarray(hours)
    ts = T0 + hours.astype(np.int64) * HOUR
    df = pd.DataFrame({"ts": ts, "symbol": coin, "close": np.asarray(krw_by_hour)[hours], "value_krw": 1e9})
    upbit._write(tmp_path, coin, df)


def _setup(tmp_path, premium_from_hour=24):
    _bn(tmp_path, "BTC", 100_000.0)
    _bn(tmp_path, "AAA", 10.0)
    fx = 1400.0
    _up(tmp_path, "BTC", np.full(HOURS, 100_000.0 * fx * 1.03))            # 3 % market-wide premium
    aaa = np.full(HOURS, 10.0 * fx * 1.03)
    aaa[premium_from_hour:] *= 1.05                                         # AAA: +5 % on top from hour 24
    _up(tmp_path, "AAA", aaa)
    pd.DataFrame({"ts": [T0 - 3 * 86_400_000, T0 - 86_400_000], "rate": [fx, fx]}).to_parquet(
        tmp_path / upbit.FX_FILE, index=False)
    (tmp_path / upbit.MARKETS_FILE).write_text(json.dumps({
        "BTC": {"ticker": "BTC", "mult": 1, "median_gap": 0.0, "ok": True},
        "AAA": {"ticker": "AAA", "mult": 1, "median_gap": 0.0, "ok": True}}), encoding="utf-8")


def test_plan_maps_1000_prefixed_symbols():
    plan = upbit.plan_markets({"BTC", "PEPE", "SOL"}, {"BTC": "BTCUSDT", "kPEPE": "1000PEPEUSDT", "SOL": "SOLUSDT",
                                                       "XYZ": "XYZUSDT"})
    assert plan["kPEPE"] == {"ticker": "PEPE", "mult": 1000}
    assert plan["SOL"]["mult"] == 1 and "XYZ" not in plan


def test_kimchi_values_and_timing(tmp_path):
    _setup(tmp_path)
    k = upbit.kimchi_frame(tmp_path, "AAA", T0, T0 + (HOURS - 2) * HOUR)
    k = k.set_index("ts_avail")
    assert abs(k.loc[T0 + 10 * HOUR, "kimchi"]) < 1e-9
    assert abs(k.loc[T0 + 25 * HOUR, "kimchi"] - np.log(1.05)) < 1e-9     # hour 24's candle, known at 25:00
    assert abs(k.loc[T0 + 10 * HOUR, "kimchi_mkt"] - np.log(1.03)) < 1e-9


def test_event_bars_never_see_an_hour_before_it_closes(tmp_path):
    _setup(tmp_path)
    f = pd.DataFrame({"ts": T0 + np.arange(30 * 60, dtype=np.int64) * MIN})
    _merge_kimchi(None, tmp_path, "AAA", f, T0, T0 + 30 * HOUR)
    at = f.set_index("ts")["kimchi"]
    assert abs(at[T0 + 25 * HOUR - MIN]) < 1e-9                               # 24:59 bar: hour 24 not closed yet
    assert abs(at[T0 + 25 * HOUR] - np.log(1.05)) < 1e-9


def test_mismatched_ticker_is_ignored(tmp_path):
    _setup(tmp_path)
    m = json.loads((tmp_path / upbit.MARKETS_FILE).read_text(encoding="utf-8"))
    m["AAA"]["ok"] = False
    (tmp_path / upbit.MARKETS_FILE).write_text(json.dumps(m), encoding="utf-8")
    assert upbit.kimchi_frame(tmp_path, "AAA", T0, T0 + 40 * HOUR).empty


def test_korea_share_values_gaps_and_timing(tmp_path):
    """Upbit KRW traded value -> USD at Binance BTC / Upbit BTC; 0 in a no-trade hour inside the coin's Upbit history,
    NaN before it; the 24 h share sums both sides and needs 12 hours."""
    _setup(tmp_path)
    fx = 1400.0
    aaa = np.full(HOURS, 10.0 * fx * 1.03)
    (tmp_path / "up_klines").joinpath("month=2025-01", "AAA.parquet").unlink()
    _up(tmp_path, "AAA", aaa, hours=[h for h in range(5, HOURS) if h not in (30, 31)])
    k = upbit.kimchi_frame(tmp_path, "AAA", T0, T0 + (HOURS - 2) * HOUR).set_index("ts_avail")
    usd = 1e9 * 100_000.0 / (100_000.0 * fx * 1.03)                 # KRW at the Upbit BTC / Binance BTC rate
    bq = BQ_MIN * 60
    assert np.isnan(k.loc[T0 + 3 * HOUR, "up_value_usd"])           # before the coin's first Upbit hour
    assert abs(k.loc[T0 + 11 * HOUR, "up_value_usd"] - usd) < 1e-6  # hour 10, known at 11:00
    assert abs(k.loc[T0 + 11 * HOUR, "korea_share"] - usd / (usd + bq)) < 1e-12
    assert k.loc[T0 + 31 * HOUR, "up_value_usd"] == 0.0              # hour 30: listed, no trade
    assert k.loc[T0 + 31 * HOUR, "korea_share"] == 0.0
    assert np.isnan(k.loc[T0 + 15 * HOUR, "korea_share_24h"])        # only 10 hours with Upbit history yet
    assert abs(k.loc[T0 + 29 * HOUR, "korea_share_24h"] - usd / (usd + bq)) < 1e-12
    want = 22 * usd / (22 * usd + 24 * bq)                           # window hours 9..32: two without a trade
    assert abs(k.loc[T0 + 33 * HOUR, "korea_share_24h"] - want) < 1e-12
    # the event bar at 10:59 has not seen hour 10 yet
    f = pd.DataFrame({"ts": T0 + np.arange(20 * 60, dtype=np.int64) * MIN})
    _merge_kimchi(None, tmp_path, "AAA", f, T0, T0 + 20 * HOUR)
    at = f.set_index("ts")["korea_share"]
    assert np.isnan(at[T0 + 6 * HOUR - MIN]) and abs(at[T0 + 6 * HOUR] - usd / (usd + bq)) < 1e-12


def test_panel_value_known_by_bar_close(tmp_path):
    _setup(tmp_path)
    kf = upbit.kimchi_frame(tmp_path, "AAA", T0, T0 + 40 * HOUR)
    idx = T0 + np.arange(40, dtype=np.int64) * HOUR
    k = _add_kimchi(pd.DataFrame(index=idx), kf, 60)
    assert abs(k.loc[T0 + 23 * HOUR, "kimchi"]) < 1e-9                        # bar 23:00-24:00: hour 23's value
    assert abs(k.loc[T0 + 24 * HOUR, "kimchi"] - np.log(1.05)) < 1e-9         # bar 24 closes at 25:00
    assert k["korea_share"].notna().all() and "korea_share_24h" in k


def test_kimchi_survives_klines_without_quote_volume(tmp_path):
    _setup(tmp_path)
    for c in ("BTC", "AAA"):
        p = tmp_path / "bn_klines" / "month=2025-01" / f"{c}.parquet"
        pd.read_parquet(p).drop(columns="quote_volume").to_parquet(p, index=False)
    k = upbit.kimchi_frame(tmp_path, "AAA", T0, T0 + 40 * HOUR).set_index("ts_avail")
    assert abs(k.loc[T0 + 25 * HOUR, "kimchi"] - np.log(1.05)) < 1e-9
    assert k["korea_share"].isna().all() and k["up_value_usd"].notna().any()
