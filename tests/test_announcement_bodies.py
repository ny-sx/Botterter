"""Pair-removal notices name their coins only in the body (review round 2: 116 of 121 rows had no symbol)."""
import json

from botterter.data import announcements as A

BODY = "<p>Binance will remove and cease trading on the following spot trading pairs: GAS/TRY, HBAR/BNB, " \
       "1000SATS/FDUSD, KSM/TRY and BTC/TRY</p>"


def test_body_tickers_fill_untitled_pair_removals(tmp_path, monkeypatch):
    calls = []

    def fake_get(url, **kw):
        calls.append(url)
        return {"data": {"body": BODY}}
    monkeypatch.setattr(A, "_get", fake_get)
    raw = [{"ts": 1, "source": "binance", "catalog": "delisting", "id": "binance:1", "code": "abc",
            "title": "Notice of Removal of Spot Trading Pairs - 2026-11-20"},
           {"ts": 2, "source": "binance", "catalog": "delisting", "id": "binance:2", "code": "def",
            "title": "Binance Will Delist FOO (FOO) on 2026-11-30"}]
    body = A.body_tickers_cached(tmp_path, raw, pause=0)
    assert body == {"binance:1": ["GAS", "HBAR", "SATS", "KSM"]}       # quote assets and BTC dropped
    assert len(calls) == 1                                               # titled notice needs no body
    A.body_tickers_cached(tmp_path, raw, pause=0)
    assert len(calls) == 1                                               # cached
    assert json.loads((tmp_path / A.BODY_CACHE).read_text())["binance:1"][0] == "GAS"
    df = A.build(raw, {"GAS", "KSM", "FOO"}, body)
    got = df[df["id"] == "binance:1"]
    assert set(got["ticker"]) == {"GAS", "HBAR", "SATS", "KSM"} and set(got["symbol"].dropna()) == {"GAS", "KSM"}
    assert set(df[df["id"] == "binance:2"]["symbol"]) == {"FOO"}


# --------------------------------------------------------------------------- news catalog (2026-12-13)
def test_monitoring_tag_titles_split_added_and_removed():
    t1 = ("Binance Will Extend the Monitoring Tag to Include COS, DEGO, HOOK & WIF, Remove the Monitoring Tag for "
          "FLOW, and Remove the Seed Tag for ONDO on 2026-02-05")
    assert A.monitoring_tag_tickers(t1) == (["COS", "DEGO", "HOOK", "WIF"], ["FLOW"])
    t2 = "Binance Will Extend the Monitoring Tag to Include BANK, ONE, THE & ZIL, Remove the Seed Tag for HYPE on 2026-11-20"
    assert A.monitoring_tag_tickers(t2) == (["BANK", "ONE", "THE", "ZIL"], [])      # THE / ONE are coins here
    assert A.monitoring_tag_tickers("Binance Will Extend the Monitoring Tag to GPS on 2025-03-07") == (["GPS"], [])
    t3 = "Binance Will Remove the Monitoring Tag for ZEC and the Seed Tag for ENA, PYTH & W on 2025-07-09"
    assert A.monitoring_tag_tickers(t3) == ([], ["ZEC"])
    t4 = ("Binance Will Extend the Monitoring Tag to Include ACA, D, DATA & FLOW on 2026-01-02")
    assert A.monitoring_tag_tickers(t4)[0] == ["ACA", "D", "DATA", "FLOW"]
    df = A.build([{"ts": 1, "source": "binance", "catalog": "news", "id": "binance:9", "title": t1}], {"WIF", "FLOW"})
    kinds = dict(zip(df["ticker"], df["kind"]))
    assert kinds["WIF"] == "binance_monitoring_tag" and kinds["FLOW"] == "binance_monitoring_tag_removed"
    assert "ONDO" not in kinds and set(df["symbol"].dropna()) == {"WIF", "FLOW"}


def test_news_catalog_keeps_only_relevant_notices_and_backfills_once(tmp_path, monkeypatch):
    pages = {48: [{"releaseDate": 5_000, "id": 1, "title": "Binance Will List FOO (FOO)", "code": "a"}],
             161: [{"releaseDate": 5_000, "id": 2, "title": "Binance Will Delist BAR (BAR) on 2026-01-01", "code": "b"}],
             49: [{"releaseDate": 4_000, "id": 3, "title": "Binance Will Extend the Monitoring Tag to Include BAZ on "
                                                          "2026-01-01", "code": "c"},
                  {"releaseDate": 3_000, "id": 4, "title": "Binance Launches a New Trading Competition", "code": "d"},
                  {"releaseDate": 2_000, "id": 5, "title": "Binance Will Support the Foo Network Upgrade & Hard Fork",
                   "code": "e"}]}
    seen = []

    def fake_get(url, **kw):
        cat, page = int(url.split("catalogId=")[1].split("&")[0]), int(url.split("pageNo=")[1].split("&")[0])
        seen.append((cat, page))
        return {"data": {"catalogs": [{"articles": pages[cat] if page == 1 else []}]}}
    monkeypatch.setattr(A, "_get", fake_get)
    rows = A.fetch_binance(pause=0, stop_before_ms={"listing": 6_000, "delisting": 6_000})
    assert {r["id"] for r in rows} == {"binance:1", "binance:2", "binance:3", "binance:5"}   # news noise dropped
    assert (49, 2) in seen and (48, 2) not in seen     # news (no stored rows) read on, the others stop early
    assert A.label("binance", "news", "Binance Will Support the Foo Network Upgrade & Hard Fork") == \
        "binance_network_upgrade"
    assert A.label("binance", "news", "Binance Will Support the RAMP (RAMP) Token Swap & Rebranding") == \
        "binance_token_swap"
    assert A.label("binance", "news", "Binance Will Start the First Batch of Vote to Delist") == "binance_vote_delist"
