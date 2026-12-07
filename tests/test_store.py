import asyncio

from botterter.collectors.hl_stream import HLStream
from botterter.collectors.status import Status
from botterter.collectors.universe import Universe
from botterter.data.compact import compact_all
from botterter.data.query import connect
from botterter.data.store import ParquetSink

DAY1 = 1_700_000_000_000  # 2023-11-14 UTC
DAY0 = DAY1 - 86_400_000


def bar(ts, sym="BTC", c=1.0):
    return {"ts": ts, "symbol": sym, "open": c, "high": c, "low": c, "close": c, "volume": 1.0, "trades": None}


def test_sink_partitions_dedup_and_compaction(tmp_path):
    sink = ParquetSink(tmp_path)
    sink.add("candles", "hyperliquid", [bar(DAY0), bar(DAY0 + 60_000), bar(DAY1)])
    asyncio.run(sink.flush())
    sink.add("candles", "hyperliquid", [bar(DAY0 + 60_000)])  # duplicate (e.g. refetch after restart)
    sink.add("candles", "bybit", [bar(DAY0)])
    asyncio.run(sink.flush())

    parts = list((tmp_path / "candles").glob("*/*/*.parquet"))
    assert len(parts) == 4  # hl day0 x2, hl day1, bybit day0

    con = connect(tmp_path)
    assert con.execute("select count(*) from candles where exchange='hyperliquid'").fetchone()[0] == 3
    assert connect(tmp_path, dedup=False).execute("select count(*) from candles").fetchone()[0] == 5

    assert compact_all(tmp_path) == 1  # only hyperliquid/day0 has more than one part file
    files = list((tmp_path / "candles" / "exchange=hyperliquid").glob("*/*.parquet"))
    assert len(files) == 2
    assert connect(tmp_path, dedup=False).execute(
        "select count(*) from candles where exchange='hyperliquid'").fetchone()[0] == 3


def test_hl_stream_handlers(tmp_path):
    sink = ParquetSink(tmp_path)
    st = HLStream(sink, Universe(), Status(tmp_path / "s.json"), l2_sample_seconds=5, l2_depth=2)
    n = st.on_trades([{"coin": "BTC", "side": "B", "px": "100.5", "sz": "0.1", "time": DAY1, "tid": 123,
                       "hash": "0xabc", "users": ["0xbuyer", "0xseller"]}])
    assert n == 1
    book = {"coin": "BTC", "time": DAY1, "levels": [
        [{"px": "100", "sz": "1", "n": 1}, {"px": "99", "sz": "2", "n": 2}, {"px": "98", "sz": "3", "n": 3}],
        [{"px": "101", "sz": "1", "n": 1}],
    ]}
    assert st.on_l2(book) == 3            # depth 2 bids + 1 ask
    assert st.on_l2({**book, "time": DAY1 + 1000}) == 0  # within sample interval -> dropped
    assert st.on_l2({**book, "time": DAY1 + 5000}) == 3
    asyncio.run(sink.flush())
    con = connect(tmp_path)
    assert con.execute("select buyer, seller from trades").fetchone() == ("0xbuyer", "0xseller")
    assert con.execute("select count(*) from l2").fetchone()[0] == 6
