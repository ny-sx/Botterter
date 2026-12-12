"""Upbit KRW history and the kimchi premium (2026-12-12)."""
import json

import numpy as np
import pandas as pd

from botterter.data import upbit
from botterter.discovery.cross import _add_kimchi
from botterter.discovery.screen import HOUR, MIN, _merge_kimchi

T0 = 1_735_689_600_000          # 2025-01-01 00:00 UTC
HOURS = 48


def _bn(tmp_path, coin, px):
    d = tmp_path / "bn_klines" / "month=2025-01"
    d.mkdir(parents=True, exist_ok=True)
    ts = T0 + np.arange(HOURS * 60, dtype=np.int64) * MIN
    pd.DataFrame({"ts": ts, "close": np.full(len(ts), float(px))}).to_parquet(d / f"{coin}.parquet", index=False)


def _up(tmp_path, coin, krw_by_hour):
    ts = T0 + np.arange(HOURS, dtype=np.int64) * HOUR
    df = pd.DataFrame({"ts": ts, "symbol": coin, "close": krw_by_hour, "value_krw": 1e9})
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


def test_panel_value_known_by_bar_close(tmp_path):
    _setup(tmp_path)
    kf = upbit.kimchi_frame(tmp_path, "AAA", T0, T0 + 40 * HOUR)
    idx = T0 + np.arange(40, dtype=np.int64) * HOUR
    k = _add_kimchi(pd.DataFrame(index=idx), kf, 60)
    assert abs(k.loc[T0 + 23 * HOUR, "kimchi"]) < 1e-9                        # bar 23:00-24:00: hour 23's value
    assert abs(k.loc[T0 + 24 * HOUR, "kimchi"] - np.log(1.05)) < 1e-9         # bar 24 closes at 25:00
