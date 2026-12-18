"""moomoo equity domain, stage 1 (data only), 2026-12-15. No OpenD needed: a fake client stands in for moomoo."""
import json
import re
from datetime import date
from pathlib import Path

import pandas as pd
import pytest

from botterter.equity import klines, universe, update
from botterter.equity.settings import load_moomoo_limits, load_moomoo_settings

ROOT = Path(__file__).resolve().parents[1]


def utc(s: str) -> int:
    return int(pd.Timestamp(s, tz="UTC").value // 1_000_000)


def bars(keys, close=100.0):
    n = len(keys)
    return pd.DataFrame({"code": "X", "time_key": keys, "open": close, "high": close + 1, "low": close - 1,
                         "close": [close + i for i in range(n)], "volume": 1000.0, "turnover": 1e6})


class FakeClient:
    def __init__(self, hist=None, info=None, snap=None, remain=100):
        self.hist = hist or {}          # (code, ktype, adjusted) -> frame
        self.info = info or {}          # (market, type) -> frame
        self.snap = snap if snap is not None else pd.DataFrame()
        self.remain = remain
        self.calls = []

    def history(self, code, ktype, start, end, adjusted=False):
        self.calls.append((code, ktype, start, end, adjusted))
        df = self.hist.get((code, ktype, adjusted), pd.DataFrame())
        if df.empty:
            return df
        d = df["time_key"].str.slice(0, 10)
        return df[(d >= start) & (d <= end)].reset_index(drop=True)

    def basicinfo(self, market, stock_type="STOCK"):
        return self.info.get((market, stock_type), pd.DataFrame())

    def snapshots(self, codes):
        return self.snap[self.snap["code"].isin(codes)].reset_index(drop=True)

    def quota(self):
        return 0, self.remain

    def rehab(self, code):
        return pd.DataFrame()                       # no splits / dividends

    def trading_days(self, market, start, end):
        return [{"time": start, "trade_date_type": "WHOLE"}]

    def global_state(self):
        return {"qot_logined": True}


# --- time conversion ---------------------------------------------------------------------------------------------

def test_daily_jp_session_times_and_adj_factor():
    raw = bars(["2025-01-06 00:00:00", "2025-01-07 00:00:00"])
    hfq = raw.assign(close=raw["close"] * 2.0)
    df = klines.normalize(raw, "JP.7203", "1d", adj=hfq)
    assert df["ts"].tolist() == [utc("2025-01-06 00:00"), utc("2025-01-07 00:00")]          # 09:00 JST
    assert df["ts_close"].tolist() == [utc("2025-01-06 06:30"), utc("2025-01-07 06:30")]    # 15:30 JST
    assert df["adj_factor"].tolist() == [2.0, 2.0]
    assert set(df["market"]) == {"JP"} and df["date"].tolist() == ["2025-01-06", "2025-01-07"]


def test_daily_us_follows_dst():
    df = klines.normalize(bars(["2025-01-06 00:00:00", "2025-07-01 00:00:00"]), "US.SPY", "1d")
    assert df["ts"].tolist() == [utc("2025-01-06 14:30"), utc("2025-07-01 13:30")]
    assert df["ts_close"].tolist() == [utc("2025-01-06 21:00"), utc("2025-07-01 20:00")]
    assert df["adj_factor"].isna().all()


def test_intraday_us_end_labeled_half_bar():
    keys = [f"2025-01-06 {h}" for h in ("10:30:00", "11:30:00", "12:30:00", "13:30:00", "14:30:00", "15:30:00",
                                         "16:00:00")]
    df = klines.normalize(bars(keys), "US.SPY", "60m", label="end")
    assert df["ts"].iloc[0] == utc("2025-01-06 14:30")                      # 09:30 ET
    assert df["ts_close"].iloc[-1] == utc("2025-01-06 21:00")               # 16:00 ET
    assert df["ts"].iloc[-1] == utc("2025-01-06 20:30")                     # 15:30 ET, not 15:00
    assert (df["ts"] < df["ts_close"]).all()


def test_intraday_jp_end_labeled_lunch_break():
    keys = [f"2025-01-06 {h}" for h in ("10:00:00", "11:00:00", "11:30:00", "13:30:00", "14:30:00", "15:30:00")]
    df = klines.normalize(bars(keys), "JP.7203", "60m", label="end")
    jst = pd.to_datetime(df["ts"], unit="ms", utc=True).dt.tz_convert("Asia/Tokyo").dt.strftime("%H:%M").tolist()
    assert jst == ["09:00", "10:00", "11:00", "12:30", "13:30", "14:30"]


def test_intraday_start_labeled_clips_to_session_close():
    keys = [f"2025-01-06 {h}" for h in ("09:30:00", "10:30:00", "11:30:00", "12:30:00", "13:30:00", "14:30:00",
                                         "15:30:00")]
    df = klines.normalize(bars(keys), "US.SPY", "60m", label="start")
    assert df["ts"].iloc[0] == utc("2025-01-06 14:30")
    assert df["ts_close"].iloc[-1] == utc("2025-01-06 21:00")               # min(16:30, session close 16:00)


def test_unknown_market_rejected():
    with pytest.raises(ValueError):
        klines.normalize(bars(["2025-01-06 00:00:00"]), "HK.00700", "1d")


# --- storage and incremental updates -----------------------------------------------------------------------------

def test_write_idempotent_and_split_by_year(tmp_path):
    df = klines.normalize(bars(["2024-12-30 00:00:00", "2025-01-06 00:00:00"]), "US.SPY", "1d")
    klines.write(tmp_path, "1d", df)
    klines.write(tmp_path, "1d", df)
    assert klines.symbol_file(tmp_path, "1d", "2024", "US.SPY").exists()
    assert klines.symbol_file(tmp_path, "1d", "2025", "US.SPY").exists()
    assert klines.last_date(tmp_path, "1d", "US.SPY") == "2025-01-06"
    n = sum(len(pd.read_parquet(p)) for p in (tmp_path / "eq_klines").rglob("*.parquet"))
    assert n == 2


def test_update_symbol_incremental_drops_unfinished_and_adjusts_intraday(tmp_path):
    days = [f"2025-01-{d:02d} 00:00:00" for d in (6, 7, 8, 9, 10)]
    daily = bars(days)
    intra = bars(["2025-01-10 10:30:00", "2025-01-10 11:30:00"])
    c = FakeClient(hist={("US.SPY", "1d", False): daily, ("US.SPY", "60m", False): intra})
    from botterter.equity import adjust
    ev = adjust.normalize_events(pd.DataFrame({"ex_div_date": ["2025-01-08"], "forward_adj_factorA": [0.5],
                                               "forward_adj_factorB": [0.0], "split_ratio": [0.5]}), "US.SPY")
    now = utc("2025-01-10 18:00")                    # 13:00 ET on the 10th: that day's daily bar is not final
    n = klines.update_symbol(c, tmp_path, "US.SPY", "1d", "2025-01-01", date(2025, 1, 11), now, events=ev)
    assert n == 4 and klines.last_date(tmp_path, "1d", "US.SPY") == "2025-01-09"
    assert c.calls[0][2] == "2025-01-01"
    klines.update_symbol(c, tmp_path, "US.SPY", "1d", "2025-01-01", date(2025, 1, 11), utc("2025-01-11 00:00"),
                         events=ev)
    assert c.calls[-1][2] == "2025-01-04"             # last stored date minus the 5-day overlap
    assert klines.last_date(tmp_path, "1d", "US.SPY") == "2025-01-10"
    assert not any(call[4] for call in c.calls)       # no HFQ requests any more (2026-12-16)
    d = pd.read_parquet(klines.symbol_file(tmp_path, "1d", "2025", "US.SPY"))
    assert d["adj_factor"].tolist() == [1.0, 1.0, 2.0, 2.0, 2.0]       # 2:1 split on the 8th
    klines.update_symbol(c, tmp_path, "US.SPY", "60m", "2025-01-01", date(2025, 1, 11), utc("2025-01-11 00:00"))
    f = pd.read_parquet(klines.symbol_file(tmp_path, "60m", "2025", "US.SPY"))
    assert f["adj_factor"].tolist() == [2.0, 2.0]


# --- universe ----------------------------------------------------------------------------------------------------

def _frame(rows):
    return pd.DataFrame([{"market": m, "symbol": s, "turnover": t, "suspended": False} for m, s, t in rows])


UCFG = {"max_symbols": {"JP": 2, "US": 2}, "quota_reserve": 0, "min_turnover": {"JP": 10, "US": 10},
        "core": ["US.SPY"]}


def test_select_core_cap_min_turnover_and_interleave():
    fr = _frame([("US", "US.SPY", 1), ("US", "US.A", 100), ("US", "US.B", 90), ("JP", "JP.1", 50),
                 ("JP", "JP.2", 40), ("JP", "JP.3", 30), ("JP", "JP.4", 5)])
    sel = universe.select(fr, {}, UCFG, remain_quota=100, day="2026-12-15")
    assert sel["US.SPY"]["reason"] == "core"                        # core despite low turnover
    assert sorted(sel) == ["JP.1", "JP.2", "US.A", "US.SPY"]       # caps of 2 per market
    sel = universe.select(fr, {}, UCFG, remain_quota=3, day="2026-12-15")
    assert sorted(sel) == ["JP.1", "US.A", "US.SPY"]                # quota: core, then one per market


def test_select_sticky_and_inactive():
    prev = {"JP.OLD": {"market": "JP", "added": "2026-01-01", "reason": "turnover", "active": True},
            "JP.GONE": {"market": "JP", "added": "2026-01-01", "reason": "turnover", "active": True}}
    fr = _frame([("JP", "JP.OLD", 11), ("JP", "JP.1", 50), ("JP", "JP.2", 40)])
    sel = universe.select(fr, prev, {**UCFG, "core": []}, remain_quota=0, day="2026-12-15")
    assert sel["JP.OLD"]["active"] and not sel["JP.GONE"]["active"]
    assert "JP.1" not in sel                                         # no free quota: nothing new


def test_refresh_filters_exchanges_keeps_core_and_snapshots(tmp_path):
    info = pd.DataFrame({"code": ["US.SPY", "US.A", "US.OTC"], "name": ["spy", "a", "otc"], "lot_size": 1,
                         "stock_type": "STOCK", "exchange_type": ["US_ARCA?", "US_NASDAQ", "US_PINK"],
                         "delisting": False})
    snap = pd.DataFrame({"code": ["US.SPY", "US.A", "US.OTC"], "last_price": [500.0, 10.0, 1.0],
                         "turnover": [1e10, 1e9, 1e9], "volume": 1.0, "total_market_val": 1.0, "lot_size": 1,
                         "suspension": False})
    c = FakeClient(info={("US", "STOCK"): info}, snap=snap)
    cfg = {"markets": ["US"], "universe": {**UCFG, "exchanges": {"US": ["US_NYSE", "US_NASDAQ", "US_AMEX"]}}}
    frame, sel = universe.refresh(c, tmp_path, cfg, utc("2026-12-15 00:00"), "2026-12-15")
    assert set(frame["symbol"]) == {"US.SPY", "US.A"}
    assert sorted(sel) == ["US.A", "US.SPY"]
    snapf = pd.read_parquet(tmp_path / "eq_universe" / "date=2026-12-15.parquet")
    assert snapf["selected"].all() and json.loads((tmp_path / "eq_selected.json").read_text(encoding="utf-8"))


def test_run_update_end_to_end(tmp_path, monkeypatch):
    monkeypatch.setattr(update.refdata, "refresh_usdjpy", lambda d: 0)
    daily = bars(["2025-01-06 00:00:00", "2025-01-07 00:00:00"])
    info = pd.DataFrame({"code": ["US.SPY"], "name": ["spy"], "lot_size": 1, "stock_type": "ETF",
                         "exchange_type": "US_NYSE", "delisting": False})
    snap = pd.DataFrame({"code": ["US.SPY"], "last_price": [500.0], "turnover": [1e10], "volume": 1.0,
                         "total_market_val": 1.0, "lot_size": 1, "suspension": False})
    c = FakeClient(hist={("US.SPY", "1d", False): daily, ("US.SPY", "1d", True): daily},
                   info={("US", "ETF"): info}, snap=snap)
    cfg = {"markets": ["US"], "universe": {**UCFG}, "klines": {"1d": {"start": "2025-01-01"}},
           "intraday_time_key": "end"}
    res = update.run_update(c, tmp_path, cfg, now_ms=utc("2025-01-08 00:00"))
    assert res["errors"] == [] and res["rows"] == {"1d": 2, "rehab_changed": 1} and res["symbols"] == 1
    st = update.load_state(tmp_path)
    assert st["universe_refreshed"] == "2025-01-08" and st["calendar_refreshed"] == "2025-01-08"
    res = update.run_update(c, tmp_path, cfg, now_ms=utc("2025-01-08 01:00"), symbols=[])   # `eq universe` path
    assert res["symbols"] == 0


def test_query_views_respect_bulk_cutoff(tmp_path, monkeypatch):
    from botterter.data.query import connect

    df = klines.normalize(bars(["2024-01-05 00:00:00", "2026-01-05 00:00:00"]), "US.SPY", "1d")
    klines.write(tmp_path, "1d", df)
    monkeypatch.setenv("BOTTERTER_BULK_CUTOFF_MS", str(utc("2025-01-01 00:00")))
    monkeypatch.delenv("BOTTERTER_RESEARCH_CUTOFF_MS", raising=False)
    con = connect(tmp_path)
    assert con.execute("select count(*), max(ktype) from eq_klines").fetchone() == (1, "1d")
    con = connect(tmp_path, respect_cutoff=False)
    assert con.execute("select count(*) from eq_klines").fetchone()[0] == 2


# --- money limits and safety rails -------------------------------------------------------------------------------

def test_repo_config_allotment_and_settings():
    lim = load_moomoo_limits(ROOT)
    assert lim.capital_jpy > 0 and lim.trading_enabled is False and lim.trd_env == "SIMULATE"
    cfg = load_moomoo_settings(ROOT)
    assert cfg["markets"] == ["US"] and "1d" in cfg["klines"]      # US only (human decision 2026-12-15)
    assert not any(c.startswith("JP.") for c in cfg["universe"]["core"])


@pytest.mark.parametrize("bad", ["0", "-5", "'100000'", "true", "null"])
def test_allotment_must_be_positive_number(tmp_path, bad):
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "moomoo_risk_limits.yaml").write_text(f"capital_jpy: {bad}\n", encoding="utf-8")
    with pytest.raises(ValueError):
        load_moomoo_limits(tmp_path)


def test_allotment_file_required(tmp_path):
    (tmp_path / "config").mkdir()
    with pytest.raises(FileNotFoundError):
        load_moomoo_limits(tmp_path)


def test_allotment_is_variable(tmp_path):
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "moomoo_risk_limits.yaml").write_text("capital_jpy: 300000\n", encoding="utf-8")
    assert load_moomoo_limits(tmp_path).capital_jpy == 300000


def test_moomoo_configs_are_protected_from_agents():
    from botterter.agent.integrity import protected_files

    names = {p.name for p in protected_files(ROOT)}
    assert {"moomoo.yaml", "moomoo_risk_limits.yaml"} <= names
    deny = json.loads((ROOT / "agents" / "agent_settings.json").read_text(encoding="utf-8"))["permissions"]["deny"]
    assert "Write(**/config/moomoo_risk_limits.yaml)" in deny and "Edit(**/config/moomoo_risk_limits.yaml)" in deny


def test_status_text_shows_allotment_and_coverage(tmp_path):
    df = klines.normalize(bars(["2025-01-06 00:00:00"]), "JP.7203", "1d")
    klines.write(tmp_path, "1d", df)
    cfg = load_moomoo_settings(ROOT)
    limits = load_moomoo_limits(ROOT)
    txt = update.status_text(tmp_path, cfg, limits, FakeClient())
    # the allotment is a human setting (capital_jpy): check the text shows whatever it is, not a fixed amount
    assert f"{limits.capital_jpy:,.0f} JPY" in txt and "trading_enabled=False" in txt and "remaining 100" in txt
    assert "JP" in txt and "2025-01-06" in txt


def test_refresh_skips_market_without_quote_rights(tmp_path):
    info = pd.DataFrame({"code": ["US.A"], "name": ["a"], "lot_size": 1, "stock_type": "STOCK",
                         "exchange_type": "US_NASDAQ", "delisting": False})
    snap = pd.DataFrame({"code": ["US.A"], "last_price": [10.0], "turnover": [1e9], "volume": 1.0,
                         "total_market_val": 1.0, "lot_size": 1, "suspension": False})

    class NoJP(FakeClient):
        def basicinfo(self, market, stock_type="STOCK"):
            if market == "JP":
                raise RuntimeError("JP: no quote rights")
            return super().basicinfo(market, stock_type)

    c = NoJP(info={("US", "STOCK"): info}, snap=snap)
    cfg = {"markets": ["JP", "US"], "universe": {**UCFG, "core": []}}
    frame, sel = universe.refresh(c, tmp_path, cfg, utc("2026-12-15 00:00"), "2026-12-15")
    assert sorted(sel) == ["US.A"] and set(frame["market"]) == {"US"}
