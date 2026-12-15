"""Event runtime phase 3a (2026-12-12): worker-side detection and ops-side paper fills."""
from __future__ import annotations

import asyncio
import json

from botterter.ops import events as E
from botterter.scanners.base import Candidate

NOW = 1_797_000_000_000


class _S:
    def __init__(self, raw):
        self.raw = raw

    def get(self, dotted, default=None):
        cur = self.raw
        for part in dotted.split("."):
            if not isinstance(cur, dict) or part not in cur:
                return default
            cur = cur[part]
        return cur


SETTINGS = _S({"events": {"bots": {"f15": {"scanner": "twap_flow", "horizon_min": 15, "side": "follow", "mode": "paper"},
                                   "x60": {"scanner": "twap_flow", "horizon_min": 60, "side": "fade", "mode": "paper"},
                                   "live1": {"scanner": "twap_flow", "horizon_min": 5, "side": "follow",
                                             "mode": "live"}},
                          "notional_usd": 15, "max_concurrent": 1, "entry_max_delay_seconds": 120},
               "discovery": {"refractory_hours": {"default": 6}},
               "paper": {"fee_bps": 4.5}})


def _cand(sym, d, ts_ms, scanner="twap_flow"):
    return Candidate(scanner, "flow", sym, 3.0, "h", {}, ts=ts_ms / 1000, direction=d)


def test_detect_maps_sides_and_applies_refractory(tmp_path):
    scan = lambda names: [_cand("HYPE", 1, NOW), _cand("ZEC", -1, NOW), _cand("BTC", 0, NOW)]   # noqa: E731
    new = E.detect_once(SETTINGS, NOW, tmp_path, scan)
    got = {(e["bot"], e["symbol"]): e["direction"] for e in new}
    assert got == {("f15", "HYPE"): 1, ("x60", "HYPE"): -1, ("f15", "ZEC"): -1, ("x60", "ZEC"): 1}   # live1 ignored
    again = E.detect_once(SETTINGS, NOW + 3_600_000, tmp_path,
                          lambda names: [_cand("HYPE", 1, NOW + 3_600_000)])
    assert again == []                                       # inside the 6 h refractory window
    later = E.detect_once(SETTINGS, NOW + 7 * 3_600_000, tmp_path,
                          lambda names: [_cand("HYPE", 1, NOW + 7 * 3_600_000)])
    assert len(later) == 2
    assert len(E.read_events(NOW + 7 * 3_600_000, tmp_path)) == 6


def test_read_events_drops_malformed(tmp_path):
    (tmp_path / E.EVENTS_NAME).write_text(json.dumps({"events": [
        {"id": "a", "bot": "f15", "symbol": "HYPE", "direction": 1, "horizon_min": 15, "ts": NOW},
        {"id": "b", "bot": "f15", "symbol": "HYPE", "direction": 5, "horizon_min": 15, "ts": NOW},
        {"id": "c", "bot": "f15", "symbol": "HYPE", "direction": 1, "horizon_min": 99999, "ts": NOW},
        {"id": "d", "bot": "f15", "symbol": "HYPE", "direction": 1, "horizon_min": 15, "ts": NOW - 2 * E.DAY},
        {"bot": "f15"}]}), encoding="utf-8")
    assert [e["id"] for e in E.read_events(NOW, tmp_path)] == ["a"]


def test_next_run_is_on_the_scan_grid():
    t = E.next_run_ms(NOW, 7)
    assert t > NOW and (t // 60_000) % 15 == 7 and t - NOW <= 15 * 60_000


class _Kill:
    engaged = False


def test_paper_entry_exit_skips_and_pnl(tmp_path):
    E.detect_once(SETTINGS, NOW, tmp_path, lambda names: [_cand("HYPE", 1, NOW), _cand("ZEC", 1, NOW)])
    price = {"HYPE": 100.0, "ZEC": 50.0}

    async def book(sym):
        p = price[sym]
        return [(p - 0.01, 1e6)], [(p + 0.01, 1e6)]

    ep = E.EventPaper(SETTINGS, None, book, _Kill(), db_path=tmp_path / "ep.sqlite")
    asyncio.run(ep.step(NOW + 30_000, tmp_path))
    s = ep.summary()
    assert s["f15"]["open"] == 1 and s["f15"]["skipped"] == {"max concurrent": 1}    # max_concurrent 1
    price["HYPE"] = 101.0
    price["ZEC"] = 51.0
    asyncio.run(ep.step(NOW + 30_000 + 15 * 60_000, tmp_path))
    s = ep.summary()
    assert s["f15"]["closed"] == 1 and s["f15"]["mean_net_bps"] > 80          # long +1% minus spread and fees
    assert s["x60"]["open"] == 1                                              # 60 m not due yet
    asyncio.run(ep.step(NOW + 61 * 60_000, tmp_path))
    assert ep.summary()["x60"]["closed"] == 1 and ep.summary()["x60"]["mean_net_bps"] < -80   # fade lost


def test_metrics_and_cost_model_flow_to_trades_and_live_rule(tmp_path):
    c = _cand("HYPE", 1, NOW)
    c.metrics = {"share": 0.3, "net_usd": 2e5, "top_address": "0xabc", "top_active_min": 9}
    E.detect_once(SETTINGS, NOW, tmp_path, lambda names: [c], costs=lambda syms: {s: 10.0 for s in syms})
    ev = [e for e in E.read_events(NOW, tmp_path) if e["bot"] == "f15"][0]
    assert ev["metrics"] == {"share": 0.3, "net_usd": 2e5, "top_active_min": 9.0} and ev["cost_model_bps"] == 10.0

    async def book(sym):
        return [(99.99, 1e6)], [(100.01, 1e6)]

    ep = E.EventPaper(SETTINGS, None, book, _Kill(), db_path=tmp_path / "ep.sqlite")
    asyncio.run(ep.step(NOW + 30_000, tmp_path))
    asyncio.run(ep.step(NOW + 30_000 + 15 * 60_000, tmp_path))
    s = ep.summary(leads={"promoted": [{"key": "twap_flow@15m", "side": "follow"}]})["f15"]
    # realized: 2 x 4.5 bps fee + 2 x 1 bp half-spread = 11 bps vs model 10 -> ratio 1.1
    assert abs(s["cost_bps_median"] - 11.0) < 0.1 and s["cost_ratio"] == 1.1
    assert s["ledger"] == "promoted" and not s["live_ready"] and "closed < 30" in s["live_ready_why"][0]
    s2 = ep.summary(leads={})["x60"]
    assert s2["ledger"] == "not promoted" and any("not promoted" in w for w in s2["live_ready_why"])
    row = ep.db.execute("select metrics_json from trades where bot = 'f15'").fetchone()
    assert json.loads(row[0])["share"] == 0.3


def test_late_events_are_skipped(tmp_path):
    E.detect_once(SETTINGS, NOW, tmp_path, lambda names: [_cand("HYPE", 1, NOW)])

    async def book(sym):
        return [(99.99, 1e6)], [(100.01, 1e6)]

    ep = E.EventPaper(SETTINGS, None, book, _Kill(), db_path=tmp_path / "ep.sqlite")
    asyncio.run(ep.step(NOW + 300_000, tmp_path))
    assert ep.summary()["f15"]["skipped"] == {"late": 1}


# ---- shadow limit order (2026-12-15) --------------------------------------------------------------------------
def _tape(rows):
    import pandas as pd
    return pd.DataFrame(rows, columns=["ts", "px", "sz"])


def test_limit_fills_only_through_or_after_the_queue():
    t0 = NOW
    # buy limit at 100 behind 5 units: prints AT 100 of 3 + 2 = 5 do not reach queue + our 0.1
    at_only = _tape([[t0 + 1_000, 100.0, 3.0], [t0 + 2_000, 100.0, 2.0], [t0 + 3_000, 100.5, 9.0]])
    assert E.limit_outcome(1, 100.0, 5.0, 0.1, at_only, t0, 120_000) is None
    more = _tape([[t0 + 1_000, 100.0, 3.0], [t0 + 2_000, 100.0, 2.2]])
    assert E.limit_outcome(1, 100.0, 5.0, 0.1, more, t0, 120_000) == t0 + 2_000
    through = _tape([[t0 + 4_000, 99.9, 0.01]])                              # level exhausted: filled
    assert E.limit_outcome(1, 100.0, 5.0, 0.1, through, t0, 120_000) == t0 + 4_000
    late = _tape([[t0 + 130_000, 99.0, 1.0]])                                # after the wait: not filled
    assert E.limit_outcome(1, 100.0, 5.0, 0.1, late, t0, 120_000) is None
    sell = _tape([[t0 + 4_000, 100.1, 0.01]])                                # sell limit at 100: through = above
    assert E.limit_outcome(-1, 100.0, 5.0, 0.1, sell, t0, 120_000) == t0 + 4_000


def test_shadow_limit_is_evaluated_after_the_flush_and_summarised(tmp_path):
    E.detect_once(SETTINGS, NOW, tmp_path, lambda names: [_cand("HYPE", 1, NOW)])

    async def book(sym):
        return [(99.99, 50.0)], [(100.01, 50.0)]

    entry = NOW + 30_000
    # a seller sweeps through our bid 20 s after entry, then the price falls (adverse selection)
    tape = _tape([[entry + 20_000, 99.95, 100.0], [entry + 80_000, 99.80, 1.0], [entry + 330_000, 99.50, 1.0]])
    ep = E.EventPaper(SETTINGS, None, book, _Kill(), db_path=tmp_path / "ep.sqlite",
                      tape=lambda coins, a, b: {"HYPE": tape})
    asyncio.run(ep.step(entry, tmp_path))
    assert asyncio.run(ep.eval_limits(entry + 60_000)) == 0                 # window not flushed yet
    asyncio.run(ep.step(entry + 15 * 60_000, tmp_path))                     # taker trade closes
    assert asyncio.run(ep.eval_limits(entry + 15 * 60_000)) == 2            # f15 and x60 both took the event
    r = ep.db.execute("select * from trades where bot = 'f15'").fetchone()
    assert r["lim_status"] == "filled" and r["lim_fill_ts"] == entry + 20_000
    assert abs(r["lim_mo60"] - (99.80 / 99.99 - 1) * 1e4) < 1e-6           # last print by fill + 60 s
    sl = ep.summary()["f15"]["shadow_limit"]
    assert sl["evaluated"] == 1 and sl["fill_rate"] == 1.0 and sl["lim_mo300_bps"] < 0
    assert sl["limit_net_bps_filled"] is not None
