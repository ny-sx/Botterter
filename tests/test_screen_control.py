"""Same-time, same-age control for event screens (2026-12-11)."""
import numpy as np
import pandas as pd

from botterter.discovery.screen import DAY, HOUR, MIN, add_control, market_index, summarize

T0 = 1_735_689_600_000          # 2025-01-01 00:00 UTC


def _klines(tmp_path, coin, slope_per_h, hours=200):
    d = tmp_path / "bn_klines" / "month=2025-01"
    d.mkdir(parents=True, exist_ok=True)
    ts = T0 + np.arange(hours * 60, dtype=np.int64) * MIN
    close = np.exp(slope_per_h * (ts - T0) / HOUR)
    pd.DataFrame({"ts": ts, "close": close}).to_parquet(d / f"{coin}.parquet", index=False)


def test_index_follows_each_age_bucket(tmp_path):
    _klines(tmp_path, "BTC", 0.0)
    _klines(tmp_path, "OLD", 0.001)
    _klines(tmp_path, "YOUNG", -0.002)
    pd.DataFrame({"coin": ["OLD", "YOUNG"], "bn_onboard_ms": [T0 - 800 * DAY, T0 - 10 * DAY],
                  "hl_first_seen_ms": [np.nan, np.nan]}).to_parquet(tmp_path / "listings.parquet", index=False)
    idx = market_index(tmp_path, ["BTC", "OLD", "YOUNG"], T0, T0 + 199 * HOUR)
    assert abs((idx[2].iloc[-1] - idx[2].iloc[0]) / (len(idx) - 1) - 0.001) < 1e-9
    assert abs((idx[0].iloc[-1] - idx[0].iloc[0]) / (len(idx) - 1) + 0.002) < 1e-9
    assert idx[1].isna().all()


def test_excess_removes_the_age_group_move():
    idx = pd.DataFrame({0: np.arange(100) * -0.002, 1: np.nan, 2: np.arange(100) * 0.001},
                       index=T0 + np.arange(100, dtype=np.int64) * HOUR)
    h = 24 * 60
    # a young coin short (direction -1) that fell exactly with its age group: gross +480 bps, no excess
    m = pd.DataFrame({"ts": [T0 + 10 * HOUR], "coin": ["YOUNG"], "horizon": [h], "gross": [480.0],
                      "sigma": [300.0], "funding": [0.0], "exit_ts": [T0 + 34 * HOUR], "direction": [-1]})
    m = add_control(m, idx, {"YOUNG": T0 - 10 * DAY})
    assert abs(m["ctl"].iloc[0] - 480.0) < 1e-6
    t = summarize(m, {"YOUNG": 20.0})
    assert abs(t.loc[t["side"] == "follow", "excess"].iloc[0]) < 1e-6
    # under one hour: no control
    short = add_control(m.assign(horizon=15), idx, {"YOUNG": T0 - 10 * DAY})
    assert short["ctl"].isna().all()
