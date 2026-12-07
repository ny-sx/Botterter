"""Forward signal ledger (botterter.discovery): statistics, markouts without look-ahead, batching, leads."""
from __future__ import annotations

import json
import math

import numpy as np
import pandas as pd
import pytest

from botterter.data.store import write_rows
from botterter.discovery import estats
from botterter.discovery.ledger import (DEFAULTS, MIN, SignalLedger, closed_batches, on_scan,
                                        round_trip_cost_bps)
from botterter.scanners.base import Candidate
from botterter.scanners.funding_oi import FundingExtreme, LiquidationProxy, OISurge
from botterter.scanners.market import LeadLag, NewListing

HOUR = 3_600_000


# ---------------------------------------------------------------------------------------------- statistics
def test_mixture_e_value_basics():
    assert estats.halfnormal_mixture_e(0.0, 0) == 1.0
    assert estats.halfnormal_mixture_e(30.0, 50) > 1e3          # strong positive drift
    assert estats.halfnormal_mixture_e(-30.0, 50) < 0.1         # evidence against
    assert estats.halfnormal_mixture_e(-1e6, 10) >= 0.0         # no overflow / log of zero


def _ever(paths: list[np.ndarray], level: float) -> float:
    return float(np.mean([p.max() >= level for p in paths]))


@pytest.mark.parametrize("dist", ["normal", "t3", "steamroller", "lottery"])
def test_null_false_positive_rate_is_controlled(dist):
    """Under the null (net edge exactly 0) the e-process must rarely EVER reach 1/alpha (Ville).
    steamroller = small steady gains, rare large losses; lottery = the mirror image (rare large gains).
    The lottery case uses a predicted scale 3.5x too small: the upside clip must still protect it."""
    rng = np.random.default_rng(3)
    paths = []
    for _ in range(300):
        if dist == "normal":
            x, se = rng.normal(0, 30, 150), 30.0
        elif dist == "t3":
            x, se = rng.standard_t(3, 150) * 30 / math.sqrt(3), 30.0
        else:
            lot = np.where(rng.random(150) < 0.05, 300.0, -300.0 * 0.05 / 0.95)   # mean 0, SD ~69
            x, se = (-lot, 69.0) if dist == "steamroller" else (lot, 20.0)
        paths.append(estats.evidence_path(x + 20.0, 20.0, se, min_prior=5, inflation=1.15)[0])
    assert _ever(paths, 10.0) <= 0.10


def test_power_on_a_real_edge():
    rng = np.random.default_rng(5)
    hit = 0
    for _ in range(200):
        g = rng.normal(20.0 + 0.8 * 30.0, 30.0, 120)            # net edge 0.8 SD per batch
        hit += estats.evidence_path(g, 20.0, 30.0, min_prior=5, inflation=1.15)[0].max() >= 100
    assert hit / 200 >= 0.8


def test_fade_side_is_tested_too():
    rng = np.random.default_rng(9)
    g = rng.normal(-60.0, 30.0, 80)                             # price moves against the signal by 60 bps
    ev = estats.batch_evidence(g, 20.0, 30.0)
    assert ev.side == "fade" and ev.e_fade > 100 and ev.e_follow < 1


def test_e_bh():
    assert estats.e_bh([100, 50, 1, 1], 0.1) == [True, True, False, False]   # thresholds 40, 20
    assert estats.e_bh([30, 1, 1, 1], 0.1) == [False] * 4                    # 30 < 4 / 0.1
    assert estats.e_bh([], 0.1) == []


# ---------------------------------------------------------------------------------------------- scanners
def test_scanner_directions():
    assert FundingExtreme.direction_of({"apr": -0.7}) == -1
    assert OISurge.direction_of({"price_change": 0.02}) == 1
    assert LiquidationProxy.direction_of({"price_move": float("nan")}) == 0
    assert NewListing.direction_of({}) == 1
    assert LeadLag.direction_of({"lag_corr": 0.5}) == 0 and not LeadLag.DIRECTIONAL
    c = FundingExtreme({}).cand("ETH", -4.0, "x", apr=-0.9)
    assert c.direction == -1


def test_round_trip_cost():
    tiers = [[50e6, 1], [0, 8]]
    assert round_trip_cost_bps(60e6, 4.5, tiers, 5) == 2 * (4.5 + 1)
    assert round_trip_cost_bps(1e6, 4.5, tiers, 5) == 2 * (4.5 + 8)
    assert round_trip_cost_bps(float("nan"), 4.5, tiers, 5) == 2 * (4.5 + 8)   # unknown = worst tier


# ---------------------------------------------------------------------------------------------- ledger
@pytest.fixture
def lake(tmp_path):
    """market_ctx for BTC and AAA every 60 s (+5 s offset): random walks for 25 h, then AAA jumps +1 %."""
    root = tmp_path / "root"
    (root / "config").mkdir(parents=True)
    (root / "config" / "gate.yaml").write_text(
        "fee_bps: 4.5\ndefault_slippage_bps: 5\nslippage_tiers_bps:\n  - [50000000, 1]\n  - [0, 8]\n", encoding="utf-8")
    data = tmp_path / "data"
    t_event = 1_800_000_000_000                     # decision time
    base = t_event - 25 * HOUR
    rng = np.random.default_rng(1)
    rows, btc, aaa = [], 100.0, 10.0
    for k in range(int(28 * 60)):
        ts = base + k * MIN + 5_000
        btc *= math.exp(rng.normal(0, 5e-4))
        aaa *= math.exp(rng.normal(0, 1e-3))
        if ts >= t_event + 3 * MIN and ts - MIN < t_event + 3 * MIN:
            aaa *= 1.01                              # +1 % jump three minutes after the decision
        for sym, px, vol in (("BTC", btc, 5e9), ("AAA", aaa, 60e6)):
            rows.append({"ts": ts, "symbol": sym, "mark": px, "index": px, "mid": px, "funding_rate": 1e-4,
                         "funding_interval_h": 1.0, "open_interest": 1.0, "open_interest_usd": 1.0, "premium": 0.0,
                         "day_volume_usd": vol})
    write_rows(data, "market_ctx", "hyperliquid", rows)
    df = pd.DataFrame(rows)
    return root, data, t_event, df


def _cfg(**over):
    cfg = json.loads(json.dumps(DEFAULTS))
    cfg.update({"horizons_minutes": [5, 60]}, **over)
    return cfg


def test_markouts_use_only_quotes_after_the_decision(lake, tmp_path):
    root, data, t_event, df = lake
    led = SignalLedger(tmp_path / "l.sqlite", _cfg(), root=root)
    led.record([Candidate("oi_surge", "funding_oi", "AAA", 4.0, "h", {"price_change": 0.02}, t_event / 1000, 1)])
    led.update_markouts(data, now_ms=t_event + 2 * HOUR)
    m = pd.read_sql_query("select * from markouts order by horizon", led.db)
    assert list(m["horizon"]) == [5, 60] and set(m["status"]) == {"done"}
    q = df[df["symbol"] == "AAA"].set_index("ts")["mid"]
    b = df[df["symbol"] == "BTC"].set_index("ts")["mid"]
    entry = q.index[q.index >= t_event + 60_000][0]           # first quote at/after decision + delay
    assert m["entry_ts"].iloc[0] == entry and m["entry_ts"].iloc[0] > t_event
    for _, r in m.iterrows():
        exit_ = q.index[q.index >= entry + r["horizon"] * MIN][0]
        raw = 1e4 * math.log(q[exit_] / q[entry])
        hedged = raw - 1e4 * math.log(b[exit_] / b[entry])
        funding = 1e-4 * 1e4 * r["horizon"] / 60
        assert r["exit_ts"] == exit_
        assert r["raw_bps"] == pytest.approx(raw) and r["hedged_bps"] == pytest.approx(hedged)
        assert r["follow_bps"] == pytest.approx(hedged - funding)
        assert r["cost_bps"] == pytest.approx(2 * (4.5 + 1))          # 60M day volume -> 1 bps tier
        assert r["sigma_bps"] > 0
    assert m["raw_bps"].iloc[0] > 50                            # the +1 % jump is inside the 5 m window


def test_markouts_wait_for_data_then_mark_missing(lake, tmp_path):
    root, data, t_event, _ = lake
    led = SignalLedger(tmp_path / "l.sqlite", _cfg(), root=root)
    led.record([Candidate("oi_surge", "funding_oi", "ZZZ", 4.0, "h", {"price_change": 0.02}, t_event / 1000, 1),
                Candidate("oi_surge", "funding_oi", "AAA", 4.0, "h", {"price_change": 0.02}, t_event / 1000, 1)])
    led.update_markouts(data, now_ms=t_event + 10 * MIN)       # 5 m due, 60 m not yet
    m = pd.read_sql_query("select e.symbol, m.horizon, m.status from markouts m join events e on e.id = m.event_id",
                          led.db)
    assert set(map(tuple, m.values)) == {("AAA", 5, "done"), ("ZZZ", 5, "missing")}


def test_refractory_window(tmp_path):
    led = SignalLedger(tmp_path / "l.sqlite", _cfg(refractory_hours={"default": 6, "oi_surge": 6}))
    t = 1_800_000_000.0
    c = lambda dt, d: Candidate("oi_surge", "funding_oi", "AAA", 4.0, "h", {}, t + dt, d)  # noqa: E731
    ids = led.record([c(0, 1), c(3600, 1), c(3600, -1), c(7 * 3600, 1)])
    assert len(ids) == 3                                        # the 1 h repeat in the same direction is dropped


def test_closed_batches_wait_for_every_event_of_a_block():
    L = 60 * MIN                                                # horizon 5 m -> blocks of 1 h
    ev_ts = np.array([0, 10 * MIN, L + 5 * MIN, 2 * L + 1])
    marks = pd.DataFrame({"ts": [0, 10 * MIN, L + 5 * MIN], "status": ["done", "done", "missing"],
                          "follow_bps": [10.0, 20.0, None], "cost_bps": [5.0, 5.0, None],
                          "sigma_bps": [30.0, 40.0, None]})
    b = closed_batches(ev_ts, marks, 5, now_ms=3 * L)
    assert list(b["block"]) == [0]                              # block 1 is all-missing, block 2 unresolved
    assert b["gross"].iloc[0] == 15.0 and b["n"].iloc[0] == 2
    assert b["se"].iloc[0] == pytest.approx(math.sqrt(30 ** 2 + 40 ** 2) / 2)
    assert closed_batches(ev_ts, marks, 5, now_ms=L - 1).empty  # block 0 has not ended yet


def _inject(led: SignalLedger, scanner: str, n: int, follow: float, t0: int, every: int = 2 * HOUR) -> None:
    for i in range(n):
        ts = t0 + i * every
        cur = led.db.execute("insert into events (ts, scanner, family, symbol, direction, score, headline, "
                             "metrics_json, version, source) values (?,?,?,?,?,?,?,?,?,?)",
                             (ts, scanner, "x", f"C{i % 7}", 1, 1.0, "h", "{}", "v1", "live"))
        led.db.execute("insert into markouts (event_id, horizon, status, entry_ts, follow_bps, cost_bps, sigma_bps) "
                       "values (?,?,?,?,?,?,?)", (cur.lastrowid, 5, "done", ts + MIN, follow, 10.0, 30.0))
    led.db.commit()


def test_promotion_and_leads_hide_unpromoted_outcomes(tmp_path):
    led = SignalLedger(tmp_path / "l.sqlite", _cfg(horizons_minutes=[5]))
    t0 = 1_800_000_000_000
    rng = np.random.default_rng(2)
    _inject(led, "volume_spike", 60, 0.0, t0)
    for i, r in enumerate(led.db.execute("select event_id from markouts").fetchall()):
        led.db.execute("update markouts set follow_bps = ? where event_id = ?", (60.0 + rng.normal(0, 30), r[0]))
    _inject(led, "oi_surge", 60, 3.0, t0 + 1)                   # no edge after costs
    led.db.commit()
    res = led.evaluate(now_ms=t0 + 200 * HOUR)
    by = {h.key: h for h in res.hypotheses}
    assert by["volume_spike@5m"].status == "promoted" and by["volume_spike@5m"].side == "follow"
    assert by["oi_surge@5m"].status in ("accumulating", "watch")
    out = led.write_leads(res, tmp_path / "leads")
    md = out.read_text(encoding="utf-8")
    js = json.loads((tmp_path / "leads" / "leads.json").read_text(encoding="utf-8"))
    assert [p["key"] for p in js["promoted"]] == ["volume_spike@5m"]
    assert "oi_surge@5m" not in md and "oi_surge@5m" not in json.dumps(js)
    assert [tuple(r) for r in led.db.execute("select hypothesis, change from lead_log")] == [("volume_spike@5m", "promoted")]


def test_on_scan_never_writes_in_research_sessions(monkeypatch):
    monkeypatch.setenv("BOTTERTER_RESEARCH_CUTOFF_MS", "1")
    assert on_scan([], {}) is None


def test_discord_messages_announce_once_and_on_fade():
    from botterter.ops.app import discovery_messages

    lead = {"key": "oi_surge@60m", "side": "fade", "e_value": 250.0, "n_events": 80, "n_batches": 40,
            "mean_net_bps": 12.3, "median_net_bps": 8.0, "hit_rate": 0.58}
    msgs, cur = discovery_messages({"promoted": [lead]}, set())
    assert len(msgs) == 1 and "oi_surge@60m" in msgs[0] and cur == {"oi_surge@60m:fade"}
    assert discovery_messages({"promoted": [lead]}, cur)[0] == []
    msgs, cur = discovery_messages({"promoted": []}, cur)
    assert len(msgs) == 1 and cur == set()


def test_wallet_follow_copies_only_trades_after_the_flag(tmp_path):
    from botterter.discovery.wallets import update_wallet_follow

    data = tmp_path / "data"
    flag_t = 1_800_000_000_000
    addr, other = "0xabc", "0xdef"
    trades = []
    for i, (dt, taker, side, sym) in enumerate([
            (-10 * MIN, addr, "B", "AAA"),          # before the flag: in-sample, never copied
            (5 * MIN, addr, "A", "AAA"),            # first trade after the flag in this hour -> sell
            (20 * MIN, addr, "B", "AAA"),           # same coin, same hour: not a new decision
            (25 * MIN, addr, "B", "BBB"),           # other coin -> buy
            (30 * MIN, other, "B", "AAA"),          # not flagged
            (4 * 24 * HOUR, addr, "B", "AAA")]):    # after the 3-day follow window
        buyer, seller = (taker, "0xmm") if side == "B" else ("0xmm", taker)
        trades.append({"ts": flag_t + dt, "symbol": sym, "side": side, "px": 10.0, "sz": 1.0, "tid": i,
                       "hash": "h", "buyer": buyer, "seller": seller})
    write_rows(data, "trades", "hyperliquid", trades)
    led = SignalLedger(tmp_path / "l.sqlite", _cfg())
    led.record([Candidate("wallet_markout", "wallet", f"wallet:{addr}", 3.5, "h", {}, flag_t / 1000, 0)])
    n = update_wallet_follow(led, data, now_ms=flag_t + 2 * 24 * HOUR)
    got = led.db.execute("select symbol, direction, ts from events where scanner = 'wallet_follow' order by ts").fetchall()
    assert n == 2 and [tuple(r) for r in got] == [("AAA", -1, flag_t + 5 * MIN), ("BBB", 1, flag_t + 25 * MIN)]
    # incremental from the watermark; the day-4 trade is past the 3-day follow window
    assert update_wallet_follow(led, data, now_ms=flag_t + 5 * 24 * HOUR) == 0
