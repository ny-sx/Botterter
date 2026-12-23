"""GOLD machine screen (2026-12-23): the vectorised simulation equals the research loop, the screen never reads the
gate's holdout, the spec is checked, the report, and the worker's once-a-day child run."""
from __future__ import annotations

import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from gold_helpers import gold_cfg, make_root

from botterter.fx.gold import screen as SC
from botterter.fx.gold.cli import screen_step
from botterter.fx.gold.settings import load_gold_settings, paths


@pytest.fixture
def root(tmp_path, monkeypatch):
    r = make_root(tmp_path)
    monkeypatch.setattr("botterter.fx.gold.settings.PROJECT_ROOT", r)
    for k in ("BOTTERTER_RESEARCH_CUTOFF_MS", "BOTTERTER_BULK_CUTOFF_MS", "BOTTERTER_GOLD_RUN",
              "BOTTERTER_GOLD_CUTOFF_MS"):
        monkeypatch.delenv(k, raising=False)
    return r


def _m1(n=60_000, start="2025-01-06", seed=3) -> pd.DataFrame:
    """Synthetic GOLD M1 bars (UTC), weekdays only, with a gap and spreads like GOLD#."""
    rng = np.random.default_rng(seed)
    ts = pd.date_range(start, periods=int(n * 1.5), freq="1min", tz="UTC")
    ts = ts[ts.day_of_week < 5][:n]
    ts = ts.delete(slice(5000, 5300))                          # a hole of 5 h
    c = 2600 + np.cumsum(rng.normal(0, 0.35, len(ts)))
    o = np.r_[c[0], c[:-1]] + rng.normal(0, 0.05, len(ts))
    h = np.maximum(o, c) + np.abs(rng.normal(0, 0.25, len(ts)))
    lo = np.minimum(o, c) - np.abs(rng.normal(0, 0.25, len(ts)))
    return pd.DataFrame({"ts": ts.as_unit("ms").asi8.astype(np.int64), "open": o, "high": h, "low": lo, "close": c,
                         "spread": rng.integers(8, 30, len(ts)), "tick_volume": rng.integers(20, 400, len(ts))})


def _loop(d, sig_i, dirs, sl, tp, max_hold, extra=0.05, flat_hm=2340, news=None):
    """research/gold_lib.simulate, copied as it was on 2026-12-23 (the reference)."""
    O = d.open.values; H = d.high.values; L = d.low.values; S = d.spr.values
    HM = np.where(d.flat.values, 2400, d.hour.values * 100 + d.minute.values); STS = d.sts.values
    n = len(d); out = []; busy_until = -1
    for i, dr, s, t, mh in zip(sig_i, dirs, sl, tp, max_hold):
        e = i + 1
        if e >= n or e <= busy_until: continue
        if STS[e] - STS[i] > 10 * 60000: continue
        if news is not None and news[e]: continue
        cost = S[e] + extra
        if dr > 0:
            ent = O[e] + cost; slp, tpp = ent - s, ent + t
        else:
            ent = O[e]; slp, tpp = ent + s, ent - t
        j = e; res = None
        while j < n:
            if STS[j] - STS[e] >= mh * 60000 or HM[j] >= flat_hm or (news is not None and news[j]) or (
                    j > e and STS[j] - STS[j - 1] > 3 * 3600000):
                px = O[j] if dr > 0 else O[j] + S[j]
                res = (px - ent) * dr; break
            if dr > 0:
                if L[j] <= slp: res = (min(O[j], slp) if j > e else slp) - ent; break
                if H[j] >= tpp: res = tpp - ent; break
            else:
                a = S[j]
                if H[j] + a >= slp: res = ent - (max(O[j] + a, slp) if j > e else slp); break
                if L[j] + a <= tpp: res = ent - tpp; break
            j += 1
        if res is None: break
        busy_until = j
        out.append((i, e, j, dr, s, res, res / s))
    return pd.DataFrame(out, columns=["i", "e", "x", "dir", "sl", "pnl", "R"])


def test_the_vectorised_simulation_equals_the_research_loop():
    d = SC.prepare(_m1(), "eet")
    rng = np.random.default_rng(7)
    news = np.zeros(len(d), bool)
    news[rng.choice(len(d), 40)] = True
    news = np.convolve(news, np.ones(30), "same") > 0          # 30-minute windows
    sig = np.sort(rng.choice(np.arange(100, len(d) - 10), 3000, replace=False))
    dirs = rng.choice([1, -1], len(sig))
    sl = rng.uniform(0.8, 3.0, len(sig)); tp = rng.uniform(0.8, 6.0, len(sig))
    for hold in (60, 240):
        ref = _loop(d, sig, dirs, sl, tp, [hold] * len(sig), news=news)
        ok, e, x, R = SC.simulate(d, sig, dirs, sl, tp, hold, news, chunk=700)
        k = np.where(ok)[0]
        k = k[SC.one_at_a_time(e[k], x[k])]
        assert len(ref) > 300
        assert list(e[k]) == list(ref.e) and list(x[k]) == list(ref.x)
        assert np.allclose(R[k], ref.R.values)


def test_the_screen_never_reads_the_gate_holdout(root, tmp_path, monkeypatch):
    cfg, _ = gold_cfg(tmp_path, root)
    g = load_gold_settings(cfg)
    today = date(2025, 1, 6) + timedelta(days=int(g["holdout_days"]) + 110)   # the data run past the holdout start
    end = SC.visible_end_ms(g, today)
    hs = today.toordinal() - int(g["holdout_days"])
    assert end == int(datetime.fromordinal(hs).replace(tzinfo=timezone.utc).timestamp() * 1000) - 3 * 3_600_000
    monkeypatch.setenv("BOTTERTER_GOLD_CUTOFF_MS", str(end - 86_400_000))      # an earlier research cut wins
    assert SC.visible_end_ms(g, today) == end - 86_400_000
    monkeypatch.delenv("BOTTERTER_GOLD_CUTOFF_MS")
    m1 = _m1(n=130_000)
    seen = {}

    def loader(end_ms):
        seen["end"] = end_ms
        return m1, np.array([], dtype=np.int64)            # rows after the end too: the screen must drop them
    spec = _spec(tmp_path)
    info = SC.run_screen(cfg, g, root, today=today, spec_path=spec, loader=loader)
    assert seen["end"] == end
    assert int(m1.ts.max()) >= end                       # there was holdout data to drop
    csv = pd.read_csv(paths(root).reports / "screen" / f"{today}.csv")
    assert len(csv) == info["combos"] == 2 * 2 * 1 * 1 * 2 * 1
    assert info["last"] < info["holdout_from"]
    text = (paths(root).reports / "screen" / f"{today}.md").read_text(encoding="utf-8")
    assert "chance alone" in text and "check part" in text and "not evidence" in text


def _spec(tmp_path, **over) -> Path:
    s = {"check_months": 1, "min_trades": 20, "min_check_trades": 3, "top": 5, "reps": 20, "placebo_bars": 3000,
         "triggers": ["donchian48", "impulse_follow"], "filters": {"trend": ["none", "with"], "session": ["none", "london"]},
         "exits": [[1.5, 2.0, 60]],
         "reference": {"ref_a": {"trigger": "donchian48", "trend": "with", "exit": [1.5, 2.0, 60]}}}
    s.update(over)
    import yaml
    p = tmp_path / "spec.yaml"
    p.write_text(yaml.safe_dump(s), encoding="utf-8")
    return p


def test_the_spec_is_checked(tmp_path):
    assert SC.load_spec(_spec(tmp_path))["exits"] == [(1.5, 2.0, 60)]
    with pytest.raises(ValueError, match="triggers"):
        SC.load_spec(_spec(tmp_path, triggers=["donchian48", "moon_phase"]))
    with pytest.raises(ValueError, match="filters.trend"):
        SC.load_spec(_spec(tmp_path, filters={"trend": ["sideways"]}))
    with pytest.raises(ValueError, match="exit"):
        SC.load_spec(_spec(tmp_path, exits=[[1.5, 2.0]]))
    with pytest.raises(ValueError, match="unknown keys"):
        SC.load_spec(_spec(tmp_path, holdout=True))


def test_the_shipped_spec_loads():
    s = SC.load_spec(Path(__file__).resolve().parents[1] / "strategies" / "gold" / "screen_spec.yaml")
    assert set(s["triggers"]) <= set(SC.TRIGGERS) and s["reference"]


def test_every_trigger_gives_signals_only_inside_the_trading_hours():
    d = SC.prepare(_m1(n=80_000), "eet")
    X = SC.context(d)
    for t in SC.TRIGGERS:
        U, D = SC.trigger(X, t)
        assert not (U & D).any()
        assert not ((U | D) & ~X["hrs"]).any()


def test_the_worker_runs_the_screen_once_a_day_in_a_child(root, tmp_path):
    g = load_gold_settings(gold_cfg(tmp_path, root)[0])
    calls = []

    def ok_runner(argv, timeout_s, log_name, log_dir):
        calls.append(argv)
        return 0, "screen ...\n" + json.dumps({"combos": 10, "beat90": 2, "chance90": 1.0, "shortlist": 1,
                                                  "report": "reports/fx_gold/screen/x.md"})
    day = date(2026, 12, 24)
    out = screen_step({}, g, root, today=day, runner=ok_runner)
    assert calls == [["fx", "gold", "screen"]] and "1 leads" in out[0]
    assert screen_step({}, g, root, today=day, runner=ok_runner) == [] and len(calls) == 1
    paths(root).research_lock.parent.mkdir(parents=True, exist_ok=True)
    paths(root).research_lock.write_text("x", encoding="utf-8")
    assert "waits" in screen_step({}, g, root, today=date(2026, 12, 25), runner=ok_runner)[0]
    paths(root).research_lock.unlink()
    bad = screen_step({}, g, root, today=date(2026, 12, 25), runner=lambda *a: (1, "Traceback\nValueError: boom"))
    assert bad[0].startswith("FAILED") and "boom" in bad[0]
    assert screen_step({}, g, root, today=date(2026, 12, 25), runner=ok_runner) == []     # one try a day
