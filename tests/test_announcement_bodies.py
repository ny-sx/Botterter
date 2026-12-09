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
