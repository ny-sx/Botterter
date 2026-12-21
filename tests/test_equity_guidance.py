"""Earnings press releases (SEC EX-99.1) and the guidance an LLM reads from them (design review A, 2026-12-19):
fetching, resumption, masking, the extraction record, the research table and md.guidance() timing."""
import json

import numpy as np
import pandas as pd
import pytest

from botterter.equity import filing_text as FT
from botterter.equity import fundamentals as F
from botterter.equity import guidance as G
from botterter.equity.data import FIELDS, EqMarketData


def _ms(s: str) -> int:
    return int(pd.Timestamp(s, tz="UTC").value // 1_000_000)


INDEX = """<html><body><div class="companyInfo"><span class="companyName">ACME WIDGETS CORP /DE/ (Filer)
<acronym>CIK</acronym></span></div><table class="tableFile" summary="Document Format Files">
<tr><th>Seq</th><th>Description</th><th>Document</th><th>Type</th><th>Size</th></tr>
<tr><td>1</td><td>8-K</td><td><a href="/Archives/edgar/data/1/000000000124000001/a8k.htm">a8k.htm</a></td>
<td>8-K</td><td>30,000</td></tr>
<tr class="blueRow"><td>2</td><td>PRESS RELEASE</td><td><a href="/Archives/edgar/data/1/000000000124000001/ex991.htm">
ex991.htm</a></td><td>EX-99.1</td><td>60,000</td></tr>
<tr><td>3</td><td></td><td><a href="/Archives/edgar/data/1/000000000124000001/g1.jpg">g1.jpg</a></td>
<td>GRAPHIC</td><td>5,000</td></tr></table></body></html>"""
DOC = ("<html><head><style>p{}</style></head><body><p>ACME Widgets Corp (NYSE: ACM) reports Q3 2024.</p>"
       "<table><tr><td>Revenue</td><td>$10.0</td></tr></table><p>Acme raises its fiscal 2024 outlook; FY25 EPS "
       "of $2.00 to $2.20, up from $1.90 to $2.10.</p></body></html>")


# ------------------------------------------------------------------------------------------------ fetching
def test_index_parsing_picks_ex99_1_and_the_filer_name():
    rows = FT.parse_index(INDEX)
    assert [r["type"] for r in rows] == ["8-K", "EX-99.1", "GRAPHIC"]
    assert FT.pick_document(rows)["name"] == "ex991.htm"
    assert FT.company_name(INDEX) == "ACME WIDGETS CORP /DE/"
    # no EX-99.1: the largest EX-99.x; no exhibit at all: the 8-K body
    two = [dict(rows[0]), {**rows[1], "type": "EX-99.2", "size": 10}, {**rows[1], "type": "EX-99.3", "name": "b.htm",
                                                                       "size": 99}]
    assert FT.pick_document(two)["name"] == "b.htm"
    assert FT.pick_document([rows[0], rows[2]])["name"] == "a8k.htm"


def test_html_to_text_drops_styles_and_keeps_table_cells():
    t = FT.html_to_text(DOC)
    assert "p{}" not in t and "Revenue | $10.0" in t and "raises its fiscal 2024 outlook" in t


class FakeFetcher:
    def __init__(self, fail: set[str] | None = None):
        self.calls: list[str] = []
        self.fail = fail or set()

    def get(self, url: str) -> str:
        self.calls.append(url)
        if any(f in url for f in self.fail):
            raise TimeoutError("timed out")
        return INDEX if url.endswith("-index.htm") else DOC


def _filings(tmp_path, n=3):
    fl = pd.DataFrame({"ts": [_ms("2024-10-30 20:30") + i * 86_400_000 for i in range(n)],
                       "symbol": [f"US.S{i}" for i in range(n)], "cik": 1,
                       "accn": [f"0000000001-24-00000{i}" for i in range(n)], "form": "8-K",
                       "items": ["2.02,9.01"] * n, "report_date": ""})
    fl = pd.concat([fl, fl.iloc[:1].assign(accn="x-10q", form="10-Q", items="")], ignore_index=True)
    (tmp_path / "eq_fund").mkdir(parents=True)
    fl.to_parquet(tmp_path / F.FILINGS, index=False)
    return fl


def test_update_is_resumable_and_retries_transient_errors(tmp_path):
    _filings(tmp_path)
    f = FakeFetcher(fail={"00000124000002"})
    r = FT.update(tmp_path, fetcher=f, batch=2)
    assert r == {**r, "fetched": 3, "errors": 1}                 # the 10-Q is not an earnings release
    d = FT.load(tmp_path)
    assert len(d) == 3 and d["company"].iloc[0] == "ACME WIDGETS CORP /DE/" and d["doc_type"].iloc[0] == "EX-99.1"
    assert d["text"].notna().sum() == 2 and (d["sha256"].str.len() == 64).sum() == 2
    f2 = FakeFetcher()
    r2 = FT.update(tmp_path, fetcher=f2)
    assert r2["fetched"] == 1 and len(f2.calls) == 2              # only the transient failure is fetched again
    assert FT.load(tmp_path)["error"].isna().all()
    assert FT.update(tmp_path, fetcher=FakeFetcher())["fetched"] == 0
    assert len(FT.load(tmp_path, end_ms=_ms("2024-10-31 00:00"))) == 1      # cut at SEC acceptance


# ------------------------------------------------------------------------------------------------ masking
def test_mask_hides_name_ticker_and_absolute_years():
    text = FT.html_to_text(DOC) + "\nACME-Widgets shares; Acme's results; In 2019 we listed. Revenue $2,024 million."
    m = G.mask(text, 2024, "ACME WIDGETS CORP /DE/", "ACM")
    for leak in ("ACME", "Acme", "ACM)", "2024 outlook", "FY25", "2019"):
        assert leak not in m, leak
    assert "the Company" in m and "TICKER" in m and "fiscal Y outlook" in m and "FY(Y+1)" in m and "Y-5" in m
    assert "$2,024 million" in m                                  # amounts are not years
    # a common first word is never masked alone
    assert "General" in G.mask("General demand rose.", 2024, "GENERAL MILLS INC", "GIS")
    assert "the Company" in G.mask("General Mills reported.", 2024, "GENERAL MILLS INC", "GIS")


# ------------------------------------------------------------------------------------------------ extraction
ANS = {"rev": {"action": "raised", "period": "full_year", "old_mid": 100.0, "new_mid": 110.0, "unit": "millions"},
       "eps": {"action": "lowered", "period": "full_year", "old_mid": 2.0, "new_mid": 1.8, "unit": "dollars per share"},
       "opm": {"action": "initiated", "period": "next_quarter", "old_mid": None, "new_mid": 20.0, "unit": "percent"},
       "one_time": False}


def test_run_records_versions_and_skips_done_releases(tmp_path):
    _filings(tmp_path)
    FT.update(tmp_path, fetcher=FakeFetcher())
    seen = []

    def caller(cmd, text):
        seen.append(text)
        return ANS, "claude-haiku-test", None

    r = G.run(tmp_path, "claude", caller=caller, workers=2)
    assert r["extracted"] == 3 and r["errors"] == 0 and r["prompt_sha"] == G.prompt_sha()
    assert len(seen) == 3 and all("ACME" not in s and "Acme" not in s and "the Company" in s for s in seen)
    x = G.load(tmp_path)
    assert set(x["model"]) == {"claude-haiku-test"} and set(x["model_alias"]) == {"haiku"}
    assert x["guid_rev_change_pct"].iloc[0] == pytest.approx(10.0) and x["guid_eps_action"].iloc[0] == "lowered"
    assert G.run(tmp_path, "claude", caller=caller)["extracted"] == 0         # nothing left for this prompt
    assert G.run(tmp_path, "claude", caller=caller, deadline=0)["extracted"] == 0


def test_run_stops_at_the_usage_limit_and_keeps_the_rest_pending(tmp_path):
    # 2026-12-21 auto-fix: after "usage_limit_reached" no new call starts, so the backfill stays oldest first
    _filings(tmp_path)
    FT.update(tmp_path, fetcher=FakeFetcher())
    calls = []
    lim = 'exit 1: {"api_error":"usage_limit_reached","result":"You\'ve hit your 5-hour limit"}'

    def caller(cmd, text):
        calls.append(text)
        return (ANS, "m", None) if len(calls) == 1 else (None, None, lim)

    r = G.run(tmp_path, "claude", caller=caller, workers=1)
    assert len(calls) == 2 and r["extracted"] == 2 and r["errors"] == 1 and r["pending"] == 1
    assert r["stopped"] == "usage limit"
    assert G.USAGE_LIMIT.search("You've hit your 5-hour limit") and not G.USAGE_LIMIT.search("timeout")
    r2 = G.run(tmp_path, "claude", caller=lambda c, t: (ANS, "m", None))
    assert r2["extracted"] == 2 and "stopped" not in r2                  # the errored and the skipped one


def test_table_scores_direction_change_and_drops_growth_rates(tmp_path):
    _filings(tmp_path, n=1)
    FT.update(tmp_path, fetcher=FakeFetcher())
    ans = json.loads(json.dumps(ANS))
    ans["rev"]["unit"] = "percent growth"
    G.run(tmp_path, "claude", caller=lambda c, t: (ans, "m", None))
    t = G.table(tmp_path).iloc[0]
    assert t["rev_dir"] == 1 and t["eps_dir"] == -1 and t["opm_dir"] == 0 and t["opm_new"] == 1
    assert np.isnan(t["rev_chg"]) and t["eps_chg"] == pytest.approx(-10.0)       # growth-rate guidance: no change %
    assert t["dir"] == 0 and t["one_time"] == 0                                   # +1 revenue and -1 EPS cancel
    assert G.table(tmp_path, end_ms=_ms("2024-01-01")).empty


# ------------------------------------------------------------------------------------------------ md.guidance
def _md(filings, days=8, syms=("US.X", "US.Y")):
    idx = pd.date_range("2024-10-28", periods=days, freq="B", tz="UTC")
    panel = {c: pd.DataFrame(100.0, index=idx, columns=list(syms)) for c in FIELDS}
    return EqMarketData(panel, None, None, filings)


def _guid_filings():
    fl = pd.DataFrame({"ts": [_ms("2024-10-29 20:30"), _ms("2024-10-31 12:00"), _ms("2024-11-01 20:30")],
                       "symbol": ["US.X", "US.Y", "US.X"], "cik": 1, "accn": ["a", "b", "c"], "form": "8-K",
                       "items": "2.02", "report_date": ""})
    fl["guid_dir"] = [1.0, -1.0, np.nan]
    fl["guid_eps_chg"] = [5.0, np.nan, np.nan]
    return fl


def test_guidance_appears_on_the_reaction_day_only():
    md = _md(_guid_filings())
    d = md.guidance("dir")
    assert np.isnan(d["US.X"].loc["2024-10-29"]) and d["US.X"].loc["2024-10-30"] == 1     # after close -> next day
    assert d["US.Y"].loc["2024-10-31"] == -1                                              # pre-market -> same day
    assert d["US.X"].notna().sum() == 1 and d["US.Y"].notna().sum() == 1                 # release c gave none
    held = md.guidance("dir", hold_days=2)["US.X"]
    assert list(held.loc["2024-10-30":"2024-11-04"].fillna(0)) == [1, 1, 1, 0]
    assert md.filings().columns.tolist() == ["ts", "symbol", "cik", "accn", "form", "items", "report_date"]
    with pytest.raises(KeyError):
        md.guidance("not_a_field")


def test_guidance_respects_truncation_and_pending_points():
    md = _md(_guid_filings())
    t = md.truncated(pd.Timestamp("2024-10-29", tz="UTC"))
    assert t.guidance("dir").isna().all().all()                    # the 10-29 after-close release is not known yet
    assert md.guidance("dir").loc[:"2024-10-29"].isna().all().all()
    p = md.for_execution("pre").pending_guidance("dir")
    assert p["US.X"].loc["2024-10-29"] == 1                       # known before the next pre-market trade
    assert md.pending_guidance("dir").isna().all().all()           # close execution: nothing pending


def test_load_attaches_guidance_by_accession(tmp_path):
    fl = _filings(tmp_path, n=2)
    FT.update(tmp_path, fetcher=FakeFetcher())
    G.run(tmp_path, "claude", caller=lambda c, t: (ANS, "m", None))
    out = G.attach(fl, tmp_path)
    assert out["guid_eps_dir"].notna().sum() == 2 and out.loc[out["form"] == "10-Q", "guid_dir"].isna().all()


def test_text_features_build():
    from botterter.equity import features as FE

    md = _md(_guid_filings())
    errs = {}
    out = FE.build(md, [n for n in FE.names("text")], errors=errs)
    assert not errs and out["guid_dir_63"]["US.X"].loc["2024-11-06"] == 1
    assert FE.valid_at("pending_guid_pre", "open") and not FE.valid_at("pending_guid_pre", "close")
