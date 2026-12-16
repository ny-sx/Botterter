"""Multiplicative split / dividend factors from moomoo's corporate-action events (2026-12-16). moomoo's HFQ prices
are additive for dividends, which understated dividend payers' returns; these tests pin the replacement."""
from datetime import date

import numpy as np
import pandas as pd

from botterter.equity import adjust, klines, sessions


def ev(rows):
    cols = ["ex_div_date", "forward_adj_factorA", "forward_adj_factorB", "split_ratio", "per_cash_div",
            "special_dividend"]
    return pd.DataFrame(rows, columns=cols)


def test_factors_dividend_and_split_give_total_return():
    dates = ["2025-01-06", "2025-01-07", "2025-01-08", "2025-01-09", "2025-01-10"]
    raw = np.array([100.0, 100.0, 99.0, 49.5, 49.5])        # $1 dividend ex on the 8th, 2:1 split on the 9th
    e = adjust.normalize_events(ev([["2025-01-08", 0.99, 0.0, np.nan, 1.0, np.nan],
                                    ["2025-01-09", 0.5, 0.0, 0.5, np.nan, np.nan]]), "X")
    g = adjust.factors(dates, raw, e)
    adj = raw * g
    r = adj[1:] / adj[:-1] - 1
    assert np.allclose(r, [0.0, 0.0, 0.0, 0.0], atol=1e-12)    # the dividend and the split are not losses
    assert g[0] == 1.0 and np.isclose(g[-1], 1 / (0.99 * 0.5))


def test_additive_b_uses_previous_raw_close_and_old_events_ignored():
    dates = ["2025-01-06", "2025-01-07", "2025-01-08"]
    raw = np.array([50.0, 50.0, 49.5])
    e = adjust.normalize_events(ev([["2010-01-04", 0.25, 0.0, 0.25, np.nan, np.nan],     # before the data: no effect
                                    ["2025-01-08", 1.0, -0.5, np.nan, 0.5, np.nan],       # f = 1 - 0.5 / 50
                                    ["2030-01-02", 0.5, 0.0, 0.5, np.nan, np.nan]]), "X")  # future: no effect
    g = adjust.factors(dates, raw, e)
    assert np.allclose(g, [1.0, 1.0, 1 / 0.99])


def test_refresh_marks_codes_without_events_and_reports_changes(tmp_path):
    class C:
        def __init__(self, frames):
            self.frames = frames

        def rehab(self, code):
            if code == "US.BAD":
                raise RuntimeError("timeout")
            return self.frames.get(code, ev([]))

    c = C({"US.KO": ev([["2025-03-14", 0.993, 0.0, np.nan, 0.51, np.nan]])})
    changed, errs = adjust.refresh(c, tmp_path, ["US.KO", "US.NOEV", "US.BAD"])
    assert changed == {"US.KO", "US.NOEV"} and len(errs) == 1
    e = adjust.load(tmp_path)
    assert adjust.events_of(e, "US.NOEV").empty                 # fetched, no events: factor 1 everywhere
    assert adjust.events_of(e, "US.BAD") is None                # never fetched: stored factors are kept
    changed, _ = adjust.refresh(c, tmp_path, ["US.KO", "US.NOEV"])
    assert changed == set()
    c.frames["US.KO"] = ev([["2025-03-14", 0.993, 0.0, np.nan, 0.51, np.nan],
                            ["2025-06-13", 0.994, 0.0, np.nan, 0.51, np.nan]])
    changed, _ = adjust.refresh(c, tmp_path, ["US.KO"])
    assert changed == {"US.KO"} and len(adjust.events_of(adjust.load(tmp_path), "US.KO")) == 2


def _daily(code, dates, closes):
    return pd.DataFrame({"code": code, "time_key": [d + " 00:00:00" for d in dates], "open": closes, "high": closes,
                         "low": closes, "close": closes, "volume": 1e6, "turnover": 1e8})


def test_readjust_rewrites_daily_and_intraday_and_drops_zero_bars(tmp_path):
    dates = ["2025-01-06", "2025-01-07", "2025-01-08"]
    d = klines.normalize(_daily("US.KO", dates, [60.0, 60.0, 59.4]), "US.KO", "1d")
    d["adj_factor"] = [1.3, 1.31, 1.32]                         # the old additive-HFQ ratio: drifts every day
    klines.write(tmp_path, "1d", d)
    ext = pd.DataFrame({"code": "US.KO", "time_key": ["2025-01-08 09:00:00", "2025-01-08 10:00:00",
                                                      "2025-01-09 05:00:00"],
                        "open": [59.0, 0.0, 59.5], "high": [59.0, 0.0, 59.5], "low": [59.0, 0.0, 59.5],
                        "close": [59.0, 0.0, 59.5], "volume": [1e3, 0.0, 1e3], "turnover": 1e5})
    x = klines.normalize(ext, "US.KO", "60m_ext")
    assert len(x) == 2                                          # the all-zero bar is not stored any more
    x = pd.concat([x, x.iloc[[0]].assign(ts=x["ts"].iloc[0] + 1, close=0.0)])     # an old stored zero bar
    klines.write(tmp_path, sessions.EXT_KTYPE, x)
    e = adjust.normalize_events(ev([["2025-01-08", 0.99, 0.0, np.nan, 0.6, np.nan]]), "US.KO")
    res = adjust.readjust(tmp_path, ["US.KO", "US.NONE"], e)
    assert res["symbols"] == 1 and res["skipped"] == ["US.NONE"]
    d2 = pd.read_parquet(klines.symbol_file(tmp_path, "1d", "2025", "US.KO"))
    assert np.allclose(d2["adj_factor"], [1.0, 1.0, 1 / 0.99])
    x2 = pd.read_parquet(klines.symbol_file(tmp_path, sessions.EXT_KTYPE, "2025", "US.KO"))
    assert (x2["close"] > 0).all() and len(x2) == 2
    assert np.allclose(x2["adj_factor"], [1 / 0.99, 1 / 0.99])  # the 9th has no daily bar yet: the last factor


def test_dividends_frame_on_ex_dates():
    idx = pd.DatetimeIndex(["2025-01-06", "2025-01-07", "2025-01-08"], tz="UTC")
    e = adjust.normalize_events(ev([["2025-01-07", 0.99, 0.0, np.nan, 0.5, 0.25],
                                    ["2024-12-02", 0.99, 0.0, np.nan, 0.4, np.nan],      # before the index
                                    ["2025-01-08", 0.5, 0.0, 0.5, np.nan, np.nan]]), "X")  # a split: no cash
    d = adjust.dividends(e, idx, ["X", "Y"])
    assert d["X"].isna().tolist() == [True, False, True] and d["X"].iloc[1] == 0.75
    assert d["Y"].isna().all()


def test_update_refreshes_events_before_daily_bars(tmp_path):
    from botterter.equity import update

    calls = []

    class C:
        def rehab(self, code):
            calls.append(("rehab", code))
            return ev([["2025-01-08", 0.5, 0.0, 0.5, np.nan, np.nan]])

        def history(self, code, ktype, start, end, adjusted=False):
            calls.append(("history", code, ktype))
            return _daily(code, ["2025-01-06", "2025-01-07", "2025-01-08"], [100.0, 100.0, 50.0])

        def trading_days(self, market, start, end):
            return []

    mcfg = {"markets": ["US"], "klines": {"1d": {"start": "2025-01-01"}}, "universe": {"refresh_days": 99}}
    import json
    (tmp_path / "eq_selected.json").write_text(json.dumps({"US.X": {"market": "US", "active": True}}))
    st = {"calendar_refreshed": "2099-01-01", "fx_refreshed": "2025-01-10", "universe_refreshed": "2025-01-10"}
    (tmp_path / update.STATE_FILE).write_text(json.dumps(st))
    res = update.run_update(C(), tmp_path, mcfg, now_ms=int(pd.Timestamp("2025-01-10", tz="UTC").value // 10**6))
    assert calls[0] == ("rehab", "US.X") and res["rows"]["rehab_changed"] == 1
    d = pd.read_parquet(klines.symbol_file(tmp_path, "1d", "2025", "US.X"))
    assert np.allclose(d["close"] * d["adj_factor"], [100.0, 100.0, 100.0])
