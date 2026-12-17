"""Base-yield measurement (2026-12-17): hedged HL short funding and the fixed HL - reference funding-spread rule."""
import numpy as np
import pandas as pd

from botterter.config import Settings
from botterter.discovery import carry as C

DAY = 86_400_000
HOUR = 3_600_000
T = 1_797_000_000_000 // DAY * DAY


def _write(root, dataset, exchange, df):
    for date, g in df.groupby(pd.to_datetime(df["ts"], unit="ms", utc=True).dt.strftime("%Y-%m-%d")):
        d = root / dataset / f"exchange={exchange}" / f"date={date}"
        d.mkdir(parents=True, exist_ok=True)
        g.to_parquet(d / f"part-{len(list(d.iterdir()))}.parquet", index=False)


def _funding(sym, every_h, rate, days):
    ts = [T + h * HOUR + 5 for h in range(every_h, days * 24 + 1, every_h)]    # stamped a few ms after the hour
    return pd.DataFrame({"ts": ts, "symbol": sym, "rate": rate, "interval_h": float(every_h), "premium": 0.0})


def _candles(sym, days, px=100.0):
    ts = [T + h * HOUR for h in range(days * 24)]
    return pd.DataFrame({"ts": ts, "symbol": sym, "open": px, "high": px, "low": px, "close": px, "volume": 1.0,
                         "trades": 1})


def test_carry_report_on_a_constant_spread(tmp_path):
    days = 60
    _write(tmp_path, "funding", "hyperliquid", _funding("AAA", 1, 1e-4, days))        # 24 bp a day to the short
    _write(tmp_path, "funding", "binanceusdm", _funding("AAA", 8, 1e-4, days))        # 3 bp a day
    _write(tmp_path, "candles_1h", "hyperliquid", _candles("AAA", days))
    _write(tmp_path, "candles_1h", "binanceusdm", _candles("AAA", days))
    s = Settings(raw={"data_dir": ".", "log_dir": "logs", "carry": {"lookback_days": 90}}, root=tmp_path)
    out = C.run(now_ms=T + days * DAY + HOUR, out=tmp_path / "carry.md", settings=s)
    assert out["coins"] == 1 and out["pairs"] == 1 and out["days"] == days
    text = (tmp_path / "carry.md").read_text(encoding="utf-8")
    assert "| AAA |" in text and "87.6%" in text                                     # 24 bp x 365

    con = __import__("duckdb").connect()
    hl = C.daily_funding(con, tmp_path, "hyperliquid", T, T + days * DAY + HOUR)
    ref = C.daily_funding(con, tmp_path, "binanceusdm", T, T + days * DAY + HOUR)
    assert np.allclose(hl["AAA"], 24e-4) and np.allclose(ref["AAA"], 3e-4) and len(hl) == days
    summary, pooled = C.cross_venue(hl, ref, pd.DataFrame(), pd.DataFrame(), C.config(s), T + days * DAY)
    r = summary.iloc[0]
    assert r["days_held"] == days - 7 and r["now_side"] == 1                        # trailing 7 days needed first
    assert abs(r["net"] - ((days - 7) * 21e-4 - 27e-4 / 2)) < 1e-12                 # spread minus the entry


def test_cross_rule_needs_the_carry_to_cover_a_round_trip_and_pays_basis_moves():
    cfg = {**C.DEFAULTS}
    idx = pd.Index([T + d * DAY for d in range(30)])
    small = pd.Series(3e-4, index=idx)                       # 7 x 3 bp = 21 bp < 27 bp round trip: never entered
    b = C.cross_pair(small, pd.Series(dtype=float), cfg)
    assert (b["side"] == 0).all() and b["pnl"].sum() == 0
    big = pd.Series(-10e-4, index=idx)                       # Binance pays more: long HL / short ref (side -1)
    basis = pd.Series(np.log(np.linspace(1.0, 1.01, 30)), index=idx)    # HL drifts up vs ref: good for a long HL
    b = C.cross_pair(big, basis, cfg)
    assert (b["side"].iloc[7:] == -1).all() and (b["side"].iloc[:7] == 0).all()
    assert abs(b["basis"].sum() - (basis.iloc[-1] - basis.iloc[7 - 1])) < 1e-12
    flip = pd.Series([5e-4] * 10 + [-5e-4] * 20, index=idx)
    b = C.cross_pair(flip, pd.Series(dtype=float), cfg)
    assert b["side"].iloc[10] == 1 and b["side"].iloc[-1] == -1 and (b["side"].diff().abs() > 0).sum() >= 2
