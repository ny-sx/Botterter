"""P6 live scanner (scanners/pump.py) vs the confirmed hypothesis file's events() on the same synthetic bars."""
import importlib.util

import numpy as np
import pandas as pd
import pytest

from botterter.config import PROJECT_ROOT
from botterter.scanners.base import load_scanner_config
from botterter.scanners.pump import MinutePumpSignature, pump_hits

DAYS = 33
CFG = load_scanner_config()["minute_pump"]


def _hypothesis():
    p = PROJECT_ROOT / "hypotheses" / "minute_pump_signature_short.py"
    spec = importlib.util.spec_from_file_location("p6", p)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def _bars(move: float, vol_mult: float, day_usd: float = 1.44e6):
    """One coin, flat price, constant volume; a 5-minute burst near the end."""
    n = DAYS * 1440
    idx = pd.date_range("2026-01-01", periods=n, freq="1min", tz="UTC")
    rng = np.random.default_rng(1)
    close = 1.0 * np.exp(np.cumsum(rng.normal(0, 1e-4, n)))
    q = np.full(n, day_usd / 1440)
    t = n - 200                                      # burst ends at bar t
    for k in range(5):
        close[t - 4 + k:] *= (1 + move) ** (1 / 5)
        q[t - 4 + k] = vol_mult * day_usd / 1440
    btc = np.full(n, 100_000.0)
    bars = pd.DataFrame({"close": close, "btc_close": btc, "quote_volume": q, "listed_days": 400.0}, index=idx)
    return bars, idx[t]


@pytest.mark.parametrize("move,vol,hit", [(0.10, 40, True), (0.06, 40, False), (0.10, 20, False)])
def test_scanner_matches_hypothesis(move, vol, hit):
    bars, t_burst = _bars(move, vol)
    hyp = _hypothesis().events(bars)
    live_window = bars.iloc[-26 * 60:]               # what the scanner loads (26 h of 1m)
    close = pd.DataFrame({"PUMP": live_window["close"], "BTC": live_window["btc_close"]})
    qv = pd.DataFrame({"PUMP": live_window["quote_volume"], "BTC": 1e9})
    base30 = pd.Series({"PUMP": float(bars["quote_volume"].iloc[:-1440].tail(30 * 1440).sum() / 30)})
    hits = pump_hits(close, qv, close["BTC"], base30, {"PUMP": 400.0}, CFG, live_window.index[0])
    assert bool(len(hyp)) == hit == bool(hits)
    if hit:
        assert hits[0]["ts"] == hyp.index.max() and (hyp["direction"] == -1).all()
        assert t_burst - pd.Timedelta("5min") <= hits[0]["ts"] <= t_burst + pd.Timedelta("5min")


def test_scanner_filters_big_and_young_coins():
    bars, _ = _bars(0.10, 40)
    w = bars.iloc[-26 * 60:]
    close = pd.DataFrame({"PUMP": w["close"], "BTC": w["btc_close"]})
    qv = pd.DataFrame({"PUMP": w["quote_volume"], "BTC": 1e9})
    since = w.index[0]
    assert not pump_hits(close, qv, close["BTC"], pd.Series({"PUMP": 25e6}), {"PUMP": 400.0}, CFG, since)
    assert not pump_hits(close, qv, close["BTC"], pd.Series({"PUMP": 1e6}), {"PUMP": 60.0}, CFG, since)
    assert not pump_hits(close, qv, close["BTC"], pd.Series({"PUMP": 1e6}), {}, CFG, since)   # no listing date


def test_direction_is_the_pump():
    assert MinutePumpSignature.direction_of({"move": 0.12}) == 1
