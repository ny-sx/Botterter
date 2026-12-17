"""Execution lane stage 1 (2026-12-17): the passive-quote simulator's queue, fill, inventory and accounting rules, the
forward registration of cells, and the collector giving young listings and ranks 21-50 (reduced depth) the 5 s L2
stream."""
import asyncio
import json

import numpy as np
import pandas as pd

from botterter.collectors.hl_stream import HLStream
from botterter.collectors.status import Status
from botterter.collectors.universe import Universe, refresh_universe
from botterter.data.store import ParquetSink
from botterter.config import Settings
from botterter.discovery import quote_sim as Q

DAY = 86_400_000
T = 1_797_000_000_000 // DAY * DAY
QTY = 15.0 / 100.5                    # one clip at the first mid


def _book(n=40, step=5000, bid=100.0, ask=101.0, bid_sz=2.0, ask_sz=2.0, t0=T, changes=None):
    rows = []
    for k in range(n):
        b, a, bs, as_ = bid, ask, bid_sz, ask_sz
        if changes and k in changes:
            b, a, bs, as_ = changes[k]
        rows.append({"ts": t0 + k * step, "bid0_px": b, "bid0_sz": bs, "ask0_px": a, "ask0_sz": as_,
                     "bid1_px": b - 0.1, "bid1_sz": 5.0, "ask1_px": a + 0.1, "ask1_sz": 5.0})
    return pd.DataFrame(rows)


def _trades(rows):
    return pd.DataFrame(rows, columns=["ts", "side", "px", "sz"])


def _sim(book, trades, **kw):
    pol = kw.pop("policy", Q.Policy("touch"))
    return Q.simulate(book, trades, pol, clip_usd=15.0, maker_bps=1.5, taker_bps=4.5, latency_ms=1000,
                      max_gap_ms=30_000, **kw)


def test_fill_needs_the_queue_ahead_to_trade_first():
    # queue ahead 2.0 at our bid; 1.0 trades in the first interval, 1.2 in the second: 1.2 >= 1.0 left + qty (0.149)
    tr = _trades([(T + 2000, "A", 100.0, 1.0), (T + 3000, "B", 101.0, 0.5), (T + 7000, "A", 100.0, 1.2)])
    fills, end = _sim(_book(), tr)
    mk = fills[fills["kind"] == "maker"]
    assert len(mk) == 1 and mk.iloc[0]["side"] == 1 and mk.iloc[0]["px"] == 100.0 and mk.iloc[0]["ts"] == T + 7000
    assert abs(end["inv"] - QTY) < 1e-12


def test_prints_at_our_price_short_of_the_queue_do_not_fill():
    tr = _trades([(T + 2000, "A", 100.0, 1.0), (T + 7000, "A", 100.0, 0.9)])     # 1.9 < 2.0 + qty
    fills, _ = _sim(_book(), tr)
    assert fills.empty


def test_only_the_opposite_aggressor_fills_our_bid():
    tr = _trades([(T + 2000, "B", 99.0, 50.0)])          # a buyer's print below our bid: not a fill for a bid
    fills, _ = _sim(_book(), tr)
    assert fills.empty


def test_through_print_fills_inventory_cap_and_round_trip_pnl():
    # a sell through our bid fills it; further sells cannot add (1-clip cap); a buy through our ask closes the round trip
    tr = _trades([(T + 2000, "A", 99.9, 0.01), (T + 12_000, "A", 99.8, 5.0), (T + 22_000, "B", 101.5, 0.01)])
    fills, end = _sim(_book(), tr)
    assert list(fills["side"]) == [1, -1] and list(fills["px"]) == [100.0, 101.0]
    m = Q.day_metrics(fills, end, _book())
    want = QTY * 1.0 - QTY * 100.0 * 1.5e-4 - QTY * 101.0 * 1.5e-4
    assert abs(m["pnl_usd"] - want) < 1e-12 and m["fills"] == 2 and abs(end["inv"]) < 1e-12


def test_flatten_policy_closes_old_inventory_with_a_taker_order():
    tr = _trades([(T + 2000, "A", 99.9, 0.01)])
    pol = Q.Policy("flat", flatten_after_s=10)
    fills, end = _sim(_book(), tr, policy=pol)
    assert list(fills["kind"]) == ["maker", "taker"]
    assert fills.iloc[1]["ts"] == T + 15_000 and fills.iloc[1]["side"] == -1 and fills.iloc[1]["px"] == 100.0
    m = Q.day_metrics(fills, end, _book())
    assert abs(m["pnl_usd"] + QTY * 100.0 * (1.5 + 4.5) / 1e4) < 1e-12


def test_queue_ahead_shrinks_to_the_displayed_size_only():
    # the second snapshot shows only 0.5 at our price: whatever was ahead of us beyond that was cancelled
    book = _book(changes={1: (100.0, 101.0, 0.5, 2.0)})
    tr = _trades([(T + 7000, "A", 100.0, 0.6)])              # 0.6 < 0.5 + qty (0.149): not yet
    assert _sim(book, tr)[0].empty
    tr = _trades([(T + 7000, "A", 100.0, 0.7)])              # 0.7 >= 0.649: filled
    assert len(_sim(book, tr)[0]) == 1


def test_capture_and_markouts():
    # buy at 100 with mid 100.5 (capture +50 bps); from snapshot 3 on the book drops to 99 / 100 (mid 99.5)
    changes = {k: (99.0, 100.0, 2.0, 2.0) for k in range(3, 120)}
    book = _book(n=120, changes=changes)
    tr = _trades([(T + 2000, "A", 99.9, 0.01)])
    fills, end = _sim(book, tr)
    m = Q.day_metrics(fills, end, book)
    assert abs(m["capture_bps"] - 50.0) < 1e-9
    assert abs(m["mo60_bps"] - (99.5 / 100 - 1) * 1e4) < 1e-9 and abs(m["mo300_bps"] - (99.5 / 100 - 1) * 1e4) < 1e-9


def test_order_actions_count_places_moves_cancels_and_flattens():
    assert Q._actions(None, None) == 0 and Q._actions(None, [1, 1, 0]) == 1
    o = [100.0, 1.0, 2.0]
    assert Q._actions(o, o) == 0 and Q._actions(o, [100.1, 1.0, 2.0]) == 1 and Q._actions(o, None) == 1
    assert _sim(_book(), _trades([]))[1]["actions"] == 2                        # one bid and one ask, kept all day
    moved = _book(changes={5: (99.9, 101.0, 2.0, 2.0)})                          # bid moves away and back
    assert _sim(moved, _trades([]))[1]["actions"] == 4
    # fill the bid (the exchange removes it: free), close through the ask, then both are placed again
    tr = _trades([(T + 2000, "A", 99.9, 0.01), (T + 22_000, "B", 101.5, 0.01)])
    fills, end = _sim(_book(), tr)
    assert end["actions"] == 4
    m = Q.day_metrics(fills, end, _book())
    assert m["orders"] == 4 and abs(m["traded_usd"] - QTY * 201.0) < 1e-9
    # a taker flatten is one more action, and the bid is placed again after it
    pol = Q.Policy("flat", flatten_after_s=10)
    assert _sim(_book(), _trades([(T + 2000, "A", 99.9, 0.01)]), policy=pol)[1]["actions"] == 4
    assert Q._per_usd(4, 0) == float("inf") and np.isnan(Q._per_usd(0, 0)) and Q._per_usd(3, 30) == 0.1


def test_book_frame_pivots_levels_and_drops_crossed_books():
    rows = []
    for ts, (b, a) in [(T, (100.0, 101.0)), (T + 5000, (101.0, 100.0))]:
        for side, px in (("bid", b), ("ask", a)):
            for lv in (0, 1):
                rows.append({"ts": ts, "side": side, "level": lv, "px": px + (0.1 if side == "ask" else -0.1) * lv,
                             "sz": 1.0 + lv})
    bf = Q.book_frame(pd.DataFrame(rows))
    assert list(bf["ts"]) == [T] and bf.iloc[0]["bid1_px"] == 99.9 and bf.iloc[0]["ask1_sz"] == 2.0


def _write(root, dataset, df, date):
    d = root / dataset / "exchange=hyperliquid" / f"date={date}"
    d.mkdir(parents=True, exist_ok=True)
    df.to_parquet(d / f"part-{len(list(d.iterdir()))}.parquet", index=False)


def _lake_day(root, day_ms):
    date = pd.Timestamp(day_ms, unit="ms", tz="UTC").strftime("%Y-%m-%d")
    l2 = []
    for k in range(60):
        for side, px in (("bid", 100.0), ("ask", 101.0)):
            for lv in (0, 1):
                l2.append({"ts": day_ms + k * 5000, "symbol": "AAA", "side": side, "level": lv,
                           "px": px + (0.1 if side == "ask" else -0.1) * lv, "sz": 2.0, "n": 1})
    _write(root, "l2", pd.DataFrame(l2), date)
    tr = pd.DataFrame([{"ts": day_ms + 2000, "symbol": "AAA", "side": "A", "px": 99.9, "sz": 0.01, "tid": day_ms,
                        "hash": "x", "buyer": "a", "seller": "b"},
                       {"ts": day_ms + 22_000, "symbol": "AAA", "side": "B", "px": 101.5, "sz": 0.01,
                        "tid": day_ms + 1, "hash": "y", "buyer": "a", "seller": "b"}])
    _write(root, "trades", tr, date)


def test_run_registers_cells_and_counts_only_later_days_as_forward(tmp_path):
    s = Settings(raw={"data_dir": ".", "log_dir": "logs", "quote_sim": {"min_snapshots": 10, "backfill_days": 3}},
                 root=tmp_path)
    for d in range(3):
        _lake_day(tmp_path, T + d * DAY)
    state = tmp_path / "state"
    out = Q.run(now_ms=T + 3 * DAY + 3_600_000, state_dir=state, out=tmp_path / "r.md", settings=s)
    assert out["days_measured"] == 3 and out["rows_added"] == 9 and out["cells"] == 6   # 3 policies x (AAA, *all)
    reg = json.loads((state / "registry.json").read_text(encoding="utf-8"))
    run_date = pd.Timestamp(T + 3 * DAY, unit="ms", tz="UTC").strftime("%Y-%m-%d")
    assert reg["cells"]["AAA|touch"] == run_date                       # backfilled days are explore, not forward
    ev = Q.evidence(pd.read_parquet(state / "days.parquet"), reg, Q.config(s))
    assert (ev["forward_days"] == 0).all()
    _lake_day(tmp_path, T + 3 * DAY)
    out = Q.run(now_ms=T + 4 * DAY + 3_600_000, state_dir=state, out=tmp_path / "r.md", settings=s)
    assert out["days_measured"] == 1 and out["forward_cells"] == 6
    df = pd.read_parquet(state / "days.parquet")
    touch = df[(df["policy"] == "touch")]
    assert len(touch) == 4 and (touch["fills"] == 2).all() and (touch["orders"] == 4).all()
    text = (tmp_path / "r.md").read_text(encoding="utf-8")
    assert "| AAA | touch |" in text and "## Leads" in text and "orders / $" in text
    ev = Q.evidence(df, json.loads((state / "registry.json").read_text(encoding="utf-8")), Q.config(s))
    row = ev[(ev["cell"] == "AAA") & (ev["policy"] == "touch")].iloc[0]
    assert abs(row["orders_per_usd"] - 16 / touch["traded_usd"].sum()) < 1e-12
    # a re-run on the same day measures nothing new and keeps the registration
    out = Q.run(now_ms=T + 4 * DAY + 7_200_000, state_dir=state, out=None, settings=s)
    assert out["days_measured"] == 0


def test_evidence_leads_need_forward_days_and_e_bh():
    rng = np.random.default_rng(3)
    dates = [pd.Timestamp(T + d * DAY, unit="ms").strftime("%Y-%m-%d") for d in range(40)]
    rows = []
    for i, dt in enumerate(dates):
        rows.append({"date": dt, "coin": "GOOD", "policy": "touch", "new_listing": False,
                     "pnl_usd": 1.0 + rng.normal(0, 0.3), "volume_usd": 1000.0, "fills": 50})
        rows.append({"date": dt, "coin": "NOISE", "policy": "touch", "new_listing": False,
                     "pnl_usd": rng.normal(0, 1.0) - 0.2, "volume_usd": 1000.0, "fills": 50})
    df = pd.DataFrame(rows)
    cfg = {**Q.DEFAULTS, "policies": Q.POLICIES}
    reg = {"cells": {"GOOD|touch": dates[0], "NOISE|touch": dates[0], "*all|touch": dates[30]}}
    ev = Q.evidence(df, reg, cfg).set_index("cell")
    assert bool(ev.loc["GOOD", "lead"]) and not bool(ev.loc["NOISE", "lead"])
    assert ev.loc["*all", "forward_days"] == 10 and not bool(ev.loc["*all", "lead"])   # < lead_min_days


class _HL:
    name = "hyperliquid"

    def __init__(self, assets):
        self.assets = assets

    async def meta_and_ctxs(self):
        return self.assets


def _asset(sym, vol):
    return {"symbol": sym, "dayNtlVlm": vol, "markPx": "1.0", "isDelisted": False}


def test_young_listings_get_the_l2_stream():
    for flag, want in ((True, ["BTC", "NEW"]), (False, ["BTC"])):
        u = Universe()
        hl = _HL([_asset("BTC", 1e9), _asset("ETH", 5e8)])
        asyncio.run(refresh_universe(u, hl, [], 5e5, 0, 1, 0.05, new_listing_days=7, l2_new_listings=flag))
        assert u.l2_coins == ["BTC"]
        hl.assets.append(_asset("NEW", 1e3))
        asyncio.run(refresh_universe(u, hl, [], 5e5, 0, 1, 0.05, new_listing_days=7, l2_new_listings=flag))
        assert u.coins == ["BTC", "ETH", "NEW"] and u.l2_coins == want


def test_next_ranks_get_the_stream_at_reduced_depth():
    u = Universe()
    hl = _HL([_asset("BTC", 1e9), _asset("ETH", 5e8), _asset("SOL", 4e8), _asset("DOGE", 3e8)])
    run = lambda: asyncio.run(refresh_universe(u, hl, [], 5e5, 0, 1, 0.05, new_listing_days=7,
                                               l2_new_listings=True, l2_extra_n=2))
    run()
    assert u.l2_coins == ["BTC", "ETH", "SOL"] and u.l2_lite == ["ETH", "SOL"]
    hl.assets.append(_asset("NEW", 4.5e8))            # a young listing inside the extra ranks keeps the full depth
    assert run() and u.coins[:3] == ["BTC", "ETH", "NEW"]
    assert u.l2_coins == ["BTC", "NEW", "ETH"] and u.l2_lite == ["ETH"]
    v = u.version
    assert not run() and u.version == v                 # unchanged universe: no resubscribe
    u2 = Universe()                                     # default: no extra ranks
    asyncio.run(refresh_universe(u2, _HL(hl.assets[:4]), [], 5e5, 0, 1, 0.05))
    assert u2.l2_coins == ["BTC"] and u2.l2_lite == []


def test_stream_keeps_fewer_levels_for_lite_coins(tmp_path):
    u = Universe()
    u.update(["BTC", "ETH"], ["BTC", "ETH"], l2_lite=["ETH"])
    st = HLStream(ParquetSink(tmp_path), u, Status(tmp_path / "s.json"), l2_depth=3, l2_extra_depth=1)
    lv = [{"px": str(100 - i), "sz": "1", "n": 1} for i in range(3)]
    book = {"time": T, "levels": [lv, lv]}
    assert st.on_l2({**book, "coin": "BTC"}) == 6
    assert st.on_l2({**book, "coin": "ETH"}) == 2
    assert HLStream(ParquetSink(tmp_path), u, Status(tmp_path / "t.json"), l2_depth=3).on_l2(
        {**book, "coin": "ETH"}) == 6                   # no extra depth configured: the full depth
