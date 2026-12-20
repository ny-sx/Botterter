"""SEC EDGAR fundamentals: parsing, point-in-time values, alignment to daily closes, earnings days, update."""
import urllib.error
from datetime import datetime, timezone

import numpy as np
import pandas as pd
import pytest

from botterter.equity import fundamentals as F
from botterter.equity.data import FIELDS, EqMarketData


def _ms(s: str) -> int:
    return int(pd.Timestamp(s, tz="UTC").value // 1_000_000)


def _fact(start, end, val, accn, form="10-Q", filed="2024-01-01"):
    d = {"end": end, "val": val, "accn": accn, "form": form, "filed": filed}
    if start:
        d["start"] = start
    return d


def _companyfacts():
    q = [  # fiscal year = calendar year; quarters of 2022 and 2023, FY via 10-K, Q4 only through FY - 9M
        _fact("2022-01-01", "2022-03-31", 100, "a1", filed="2022-05-01"),
        _fact("2022-04-01", "2022-06-30", 110, "a2", filed="2022-08-01"),
        _fact("2022-07-01", "2022-09-30", 120, "a3", filed="2022-11-01"),
        _fact("2022-01-01", "2022-09-30", 330, "a3", filed="2022-11-01"),
        _fact("2022-01-01", "2022-12-31", 470, "a4", "10-K", filed="2023-02-15"),
        _fact("2023-01-01", "2023-03-31", 130, "b1", filed="2023-05-01"),
        _fact("2023-04-01", "2023-06-30", 150, "b2", filed="2023-08-01"),
        _fact("2022-04-01", "2022-06-30", 999, "b2", filed="2023-08-01"),   # restated prior-year quarter
    ]
    return {"facts": {
        "us-gaap": {
            "Revenues": {"units": {"USD": q}},
            "RevenueFromContractWithCustomerExcludingAssessedTax": {"units": {"USD": [
                _fact("2022-01-01", "2022-03-31", 1, "a1", filed="2022-05-01")]}},     # lower priority: ignored
            "Assets": {"units": {"USD": [_fact(None, "2022-12-31", 5000, "a4", "10-K", "2023-02-15"),
                                         _fact(None, "2022-03-31", 4000, "a1", filed="2022-05-01"),
                                         _fact(None, "2021-12-31", 3900, "x0", "S-1", "2022-01-05")]}},
        },
        "dei": {"EntityCommonStockSharesOutstanding": {"units": {"shares": [
            _fact(None, "2023-04-20", 600, "b1", filed="2023-05-01"),
            _fact(None, "2023-04-20", 400, "b1", filed="2023-05-01")]}}},     # two share classes -> 1000
    }}


ACCEPTED = {"a1": _ms("2022-05-01 20:30"), "a2": _ms("2022-08-01 20:30"), "a3": _ms("2022-11-01 20:30"),
            "a4": _ms("2023-02-15 12:00"), "b1": _ms("2023-05-01 20:30")}           # b2 has no acceptance time


def test_parse_facts_priority_forms_classes_and_known_time():
    f = F.parse_facts(_companyfacts(), ACCEPTED)
    rev = f[f["field"] == "revenue"]
    assert 1 not in rev["value"].tolist()                       # the lower-priority tag lost for a1's period
    assert set(f.loc[f["field"] == "assets", "accn"]) == {"a1", "a4"}   # S-1 facts dropped
    sh = f[f["field"] == "shares"]
    assert sh["value"].tolist() == [1000]
    assert rev.loc[rev["accn"] == "a1", "ts"].iloc[0] == ACCEPTED["a1"]
    # no acceptance time: known from 00:00 New York of the next day (EDT: 04:00 UTC)
    assert rev.loc[rev["accn"] == "b2", "ts"].iloc[0] == _ms("2023-08-02 04:00")


def test_quarters_ttm_and_point_in_time():
    f = F.parse_facts(_companyfacts(), ACCEPTED).assign(symbol="US.X")
    pit = F.build_pit(f)

    def at(field, t):
        s = pit[(pit["field"] == field) & (pit["ts"] <= t)]
        return s["value"].iloc[-1] if len(s) else None

    t_fy = ACCEPTED["a4"]
    assert at("revenue_q", t_fy) == 140                         # Q4 = FY 470 - 9M 330
    assert at("revenue", t_fy) == 470                           # TTM of the four quarters
    assert at("revenue", ACCEPTED["b1"]) == 470 - 100 + 130
    assert at("revenue_q_yoy", ACCEPTED["b1"]) == 30
    # the restatement of Q2 2022 (999) is known only from b2's filing; before it TTM used 110
    assert at("revenue", ACCEPTED["b1"]) == 500
    t_b2 = _ms("2023-08-02 04:00")
    assert at("revenue", t_b2) == 130 + 150 + 120 + 140
    assert at("revenue_prev", t_b2) is None                     # needs 2021 quarters, which do not exist
    assert at("revenue_q_yoy", t_b2) == 150 - 999               # the year-ago quarter as restated by then
    assert at("assets", ACCEPTED["a1"]) == 4000 and at("assets", t_fy) == 5000
    assert at("assets_prev", t_fy) is None                      # no balance a year before 2022-12-31 (S-1 dropped)
    assert at("revenue", ACCEPTED["a1"] - 1) is None


def test_sue_needs_history():
    known = []
    for y in range(2018, 2024):
        for k, (s, e) in enumerate([("01-01", "03-31"), ("04-01", "06-30"), ("07-01", "09-30"), ("10-01", "12-31")]):
            known.append((F._day(f"{y}-{s}"), F._day(f"{y}-{e}"), float(10 * (y - 2017) + k + (y % 2))))
    v = F.flow_values(known)
    assert "_sue" in v and np.isfinite(v["_sue"])
    assert "_sue" not in F.flow_values(known[:7])               # fewer than 4 earlier yoy differences


def _md(days=10, syms=("US.X", "US.Y"), pit=None, filings=None):
    idx = pd.date_range("2023-04-27", periods=days, freq="B", tz="UTC")
    panel = {c: pd.DataFrame(100.0, index=idx, columns=list(syms)) for c in FIELDS}
    return EqMarketData(panel, None, pit, filings)


def test_align_uses_the_first_close_after_acceptance():
    pit = pd.DataFrame({"ts": [_ms("2023-05-01 20:30"), _ms("2023-05-03 12:00")], "symbol": ["US.X", "US.X"],
                        "field": ["shares", "shares"], "value": [10.0, 20.0]})
    md = _md(pit=pit)
    s = md.fund("shares")["US.X"]
    # 2023-05-01 close = 20:00 UTC (EDT): a 20:30 filing is known from 05-02; a 12:00 filing on 05-03 the same day
    assert np.isnan(s.loc["2023-05-01"]) and s.loc["2023-05-02"] == 10
    assert s.loc["2023-05-03"] == 20
    assert md.fund("shares")["US.Y"].isna().all()
    assert md.market_cap()["US.X"].loc["2023-05-03"] == 2000
    assert np.isnan(md.fund("shares", max_age_days=1)["US.X"].iloc[-1])   # stale values become NaN
    with pytest.raises(KeyError):
        md.fund("not_a_field")


def test_earnings_reaction_day_and_days_since():
    fl = pd.DataFrame({"ts": [_ms("2023-05-01 20:30"), _ms("2023-05-04 11:00"), _ms("2023-05-02 20:30")],
                       "symbol": ["US.X", "US.Y", "US.Y"], "cik": 1, "accn": ["e1", "e2", "q1"],
                       "form": ["8-K", "8-K", "10-Q"], "items": ["2.02,9.01", "2.02", ""], "report_date": ""})
    md = _md(filings=fl)
    e = md.earnings()
    assert e["US.X"].loc["2023-05-02"] == 1 and e["US.X"].sum() == 1     # after-close release -> next day
    assert e["US.Y"].loc["2023-05-04"] == 1 and e["US.Y"].sum() == 1     # pre-market -> same day; 10-Q ignored
    d = md.days_since_earnings()["US.X"]
    assert np.isnan(d.loc["2023-05-01"]) and d.loc["2023-05-02"] == 0 and d.iloc[-1] == 6


def test_truncated_and_window_drop_later_filings():
    pit = pd.DataFrame({"ts": [_ms("2023-05-01 20:30"), _ms("2023-05-05 20:30")], "symbol": "US.X",
                        "field": "shares", "value": [10.0, 20.0]})
    md = _md(pit=pit)
    t = md.truncated(pd.Timestamp("2023-05-03", tz="UTC"))
    assert t._pit["ts"].max() < _ms("2023-05-05")
    assert t.fund("shares").equals(md.fund("shares").loc[:"2023-05-03"])
    w = md.window(None, pd.Timestamp("2023-05-03", tz="UTC"))
    assert w._pit["ts"].max() < _ms("2023-05-05")


def test_load_cuts_at_end(tmp_path):
    (tmp_path / F.DIR).mkdir()
    pd.DataFrame({"ts": [1, 5], "symbol": "US.X", "field": "shares", "value": [1.0, 2.0]}).to_parquet(
        tmp_path / F.PIT)
    pd.DataFrame({"ts": [1, 5], "symbol": "US.X", "cik": 1, "accn": ["a", "b"], "form": "8-K", "items": "2.02",
                  "report_date": ""}).to_parquet(tmp_path / F.FILINGS)
    pit, fl = F.load(tmp_path, 3)
    assert pit["ts"].tolist() == [1] and fl["ts"].tolist() == [1]


class FakeSec:
    def __init__(self, pages):
        self.pages, self.calls = pages, []

    def get(self, url):
        self.calls.append(url)
        if url not in self.pages:
            raise urllib.error.HTTPError(url, 404, "nf", None, None)
        return self.pages[url]


def _sub(accns):
    return {"filings": {"recent": {
        "accessionNumber": accns, "form": ["10-Q"] * len(accns), "items": [""] * len(accns),
        "filingDate": ["2023-05-01"] * len(accns), "reportDate": [""] * len(accns),
        "acceptanceDateTime": ["2023-05-01T20:30:00.000Z"] * len(accns)}, "files": []}}


def test_update_merges_predecessors_handles_404_and_keeps_other_symbols(tmp_path):
    cf = _companyfacts()
    pages = {F.TICKERS_URL: {"0": {"ticker": "X", "cik_str": 2}, "1": {"ticker": "Y", "cik_str": 3},
                             "2": {"ticker": "Z", "cik_str": 4}},
             F.SUBMISSIONS_URL.format(cik=2): _sub(["b1"]), F.SUBMISSIONS_URL.format(cik=1): _sub(["a1", "a4"]),
             F.SUBMISSIONS_URL.format(cik=3): _sub(["y1"]), F.SUBMISSIONS_URL.format(cik=4): _sub([]),
             F.FACTS_URL.format(cik=2): {"facts": {"us-gaap": {"Revenues": {"units": {"USD": [
                 _fact("2023-01-01", "2023-03-31", 130, "b1", filed="2023-05-01")]}}}}},
             F.FACTS_URL.format(cik=1): cf, F.FACTS_URL.format(cik=3): cf}
    sec = FakeSec(pages)
    now = datetime(2023, 9, 1, tzinfo=timezone.utc)
    r = F.update(tmp_path, ["US.X", "US.Y", "US.Z", "US.ETF"], {"extra_ciks": {"US.X": [1]}}, sec, now)
    assert r["errors"] == [] and r["facts_fetched"] == 3       # Z: facts 404 = no XBRL, not an error; ETF: no CIK
    facts = pd.read_parquet(tmp_path / F.FACTS)
    assert set(facts.loc[facts["symbol"] == "US.X", "cik"]) == {1, 2}
    # a later partial run must keep the other symbols' rows
    r = F.update(tmp_path, ["US.X"], {"extra_ciks": {"US.X": [1]}}, sec, now)
    facts = pd.read_parquet(tmp_path / F.FACTS)
    assert {"US.X", "US.Y"} <= set(facts["symbol"])
    assert r["facts_fetched"] == 0                              # nothing new: stored facts reused
    assert set(pd.read_parquet(tmp_path / F.PIT)["symbol"]) >= {"US.X", "US.Y"}


def test_sec_ticker():
    assert F.sec_ticker("US.BRK.B") == "BRK-B" and F.sec_ticker("US.aapl") == "AAPL"


def test_daily_update_runs_fundamentals_only_when_enabled(tmp_path, monkeypatch):
    from botterter.equity import update as U

    calls = []
    monkeypatch.setattr(F, "update", lambda d, codes, fcfg: calls.append(codes) or
                        {"symbols": len(codes), "facts_fetched": 0, "errors": []})
    monkeypatch.setattr(U.klines, "update_symbol", lambda *a, **k: 0)
    monkeypatch.setattr(U.refdata, "refresh_usdjpy", lambda d: 0)
    monkeypatch.setattr(U.refdata, "refresh_calendar", lambda *a, **k: 0)
    monkeypatch.setattr(U.universe, "load_selected", lambda d: {"US.X": {"active": True, "market": "US"}})
    st = {"universe_refreshed": "2099-01-01", "calendar_refreshed": "2099-01-01"}
    monkeypatch.setattr(U, "load_state", lambda d: dict(st))
    cfg = {"markets": ["US"], "klines": {"1d": {"start": "2025-01-01"}}}
    U.run_update(None, tmp_path, cfg)
    assert calls == []
    U.run_update(None, tmp_path, {**cfg, "fundamentals": {"enabled": True}})
    assert calls == [["US.X"]]
    U.run_update(None, tmp_path, {**cfg, "fundamentals": {"enabled": True}}, symbols=["US.X"])
    assert calls == [["US.X"]]                                  # a targeted kline refresh skips the SEC step


def test_quarters_from_year_to_date_cash_flow():
    from botterter.equity.fundamentals import Fact, _quarters

    # fiscal year from day 0: 3M = 10, 6M YTD = 25, 9M YTD = 45, FY = 70 -> quarters 10, 15, 20, 25
    known: list[Fact] = [(0, 90, 10.0), (0, 181, 25.0), (0, 273, 45.0), (0, 364, 70.0)]
    q = _quarters(known)
    assert [round(q[e], 6) for e in sorted(q)] == [10.0, 15.0, 20.0, 25.0]


def test_revenue_falls_back_to_net_of_interest_expense():
    # banks / brokers (GS) report revenue only as RevenuesNetOfInterestExpense (2026-12-20 auto-fix)
    cf = {"facts": {"us-gaap": {
        "RevenuesNetOfInterestExpense": {"units": {"USD": [
            _fact("2023-01-01", "2023-03-31", 12000, "g1", filed="2023-05-01"),
            _fact("2023-04-01", "2023-06-30", 11000, "g2", filed="2023-08-01")]}},
        "Revenues": {"units": {"USD": [_fact("2023-04-01", "2023-06-30", 10500, "g2", filed="2023-08-01")]}},
    }}}
    rev = F.parse_facts(cf, {}).query("field == 'revenue'").set_index("accn")["value"]
    assert rev["g1"] == 12000                                   # only the net-revenue tag: used
    assert rev["g2"] == 10500                                   # Revenues present: it keeps priority
