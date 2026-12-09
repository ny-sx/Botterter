"""Forward watch of unconfirmed hypotheses (2026-12-09): evidence only, never promoted, never in e-BH."""
import json

import numpy as np

from botterter.discovery.ledger import DEFAULTS, SignalLedger

HOUR = 3_600_000


def _fill(led: SignalLedger, scanner: str, n: int = 80, mean: float = 120.0, seed: int = 0) -> None:
    rng = np.random.default_rng(seed)
    t0 = 1_700_000_000_000
    for i in range(n):
        ts = t0 + i * 3 * HOUR
        cur = led.db.execute(
            "insert into events (ts, scanner, family, symbol, direction, score, headline, metrics_json, version, "
            "source) values (?,?,?,?,?,?,?,?,?,?)",
            (ts, scanner, "other", "AAA", 1, 0.0, "x", json.dumps({"horizon": 60}), "v1", "live"))
        follow = float(mean + rng.normal(0, 40))
        led.db.execute(
            "insert into markouts (event_id, horizon, status, entry_ts, exit_ts, entry_px, exit_px, raw_bps, btc_bps, "
            "hedged_bps, funding_bps, cost_bps, follow_bps, computed_at, sigma_bps) "
            "values (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (cur.lastrowid, 60, "done", ts + 60_000, ts + 61 * 60_000, 1.0, 1.0, follow, 0.0, follow, 0.0, 5.0,
             follow, ts, 40.0))
    led.db.commit()


def _cfg():
    c = json.loads(json.dumps(DEFAULTS))
    c["horizons_minutes"] = [60]
    return c


def test_watch_is_evidence_only_and_does_not_change_promotions(tmp_path):
    a = SignalLedger(tmp_path / "a.sqlite", _cfg())
    _fill(a, "hyp:strong")
    base = {h.key: h.status for h in a.evaluate(now_ms=1_800_000_000_000).hypotheses if h.scanner == "hyp:strong"}

    b = SignalLedger(tmp_path / "b.sqlite", _cfg())
    _fill(b, "hyp:strong")
    _fill(b, "watch:krw", seed=1, mean=200.0)                 # even stronger evidence
    res = b.evaluate(now_ms=1_800_000_000_000)
    w = [h for h in res.hypotheses if h.scanner == "watch:krw"]
    assert w and all(h.status == "evidence-only" for h in w)
    assert any(h.e_value > 1 for h in w)                      # evidence is still measured
    assert not any(h.scanner.startswith("watch:") for h in res.promoted)
    assert {h.key: h.status for h in res.hypotheses if h.scanner == "hyp:strong"} == base
