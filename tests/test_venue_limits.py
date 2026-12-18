import asyncio

from botterter.collectors.polling import VenueLimitsCollector, venue_limit_rows
from botterter.data.schemas import DEDUP_KEYS, SCHEMAS


def test_venue_limit_rows_marks_capped_and_leverage():
    meta = {"universe": [
        {"name": "BTC", "maxLeverage": 40},
        {"name": "kPEPE", "maxLeverage": 10, "onlyIsolated": True},
        {"name": "OLD", "maxLeverage": 3, "isDelisted": True},
    ]}
    rows = venue_limit_rows(meta, ["kPEPE"], 123)
    by = {r["symbol"]: r for r in rows}
    assert set(by) == {"BTC", "kPEPE", "OLD"}
    assert by["kPEPE"]["oi_capped"] and not by["BTC"]["oi_capped"]
    assert by["BTC"]["max_leverage"] == 40.0 and by["kPEPE"]["only_isolated"]
    assert by["OLD"]["is_delisted"] and all(r["ts"] == 123 for r in rows)
    assert set(rows[0]) == {f.name for f in SCHEMAS["venue_limits"]}
    assert DEDUP_KEYS["venue_limits"] == ["symbol", "ts"]


def test_venue_limit_rows_handles_empty_cap_list():
    rows = venue_limit_rows({"universe": [{"name": "ETH"}]}, None, 1)
    assert rows[0]["oi_capped"] is False and rows[0]["max_leverage"] is None


class _FakeHL:
    name = "hyperliquid"

    async def info(self, payload, weight=20):
        if payload["type"] == "meta":
            return {"universe": [{"name": "BTC", "maxLeverage": 40}, {"name": "SOL", "maxLeverage": 20}]}
        assert payload["type"] == "perpsAtOpenInterestCap"
        return ["SOL"]


class _Sink:
    def __init__(self):
        self.added = []

    def add(self, ds, ex, rows):
        self.added.append((ds, ex, rows))


class _Status:
    def __init__(self):
        self.oks = []

    def ok(self, name, **kw):
        self.oks.append((name, kw))

    def error(self, name, e):
        raise AssertionError(e)


def test_collector_cycle_writes_one_row_per_asset():
    sink, status = _Sink(), _Status()
    n = asyncio.run(VenueLimitsCollector(_FakeHL(), sink, status).cycle())
    assert n == 2
    ds, ex, rows = sink.added[0]
    assert (ds, ex) == ("venue_limits", "hyperliquid")
    assert [r["symbol"] for r in rows if r["oi_capped"]] == ["SOL"]
    assert status.oks[0][1]["capped"] == 1
