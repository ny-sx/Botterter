"""Hypothesis screening (botterter.discovery.screen): windows, markouts, look-ahead refusal, one-shot confirmation."""
from __future__ import annotations

import json
import math
import textwrap

import numpy as np
import pandas as pd
import pytest

from botterter.data.bulk import SCHEMAS, write_month
from botterter.discovery.screen import (DAY, MIN, HypothesisLedger, clean_events, elond_gamma, load_hypothesis,
                                        markouts, run_screen, windows)

NOW = 1_796_688_000_000          # 2026-12-08 00:00 UTC
N_DAYS = 40


def _write_coin(data: "Path", coin: str, df: pd.DataFrame) -> None:  # noqa: F821
    df = df.assign(symbol=coin)
    month = pd.to_datetime(df["ts"], unit="ms", utc=True).dt.strftime("%Y-%m")
    for m, part in df.groupby(month):
        cols = [f.name for f in SCHEMAS["bn_klines"]]
        write_month(data, "bn_klines", m, coin, part[cols].reset_index(drop=True), merge=False)


@pytest.fixture
def root(tmp_path):
    r = tmp_path / "root"
    (r / "config").mkdir(parents=True)
    (r / "hypotheses").mkdir()
    (r / "config" / "settings.yaml").write_text(
        "data_dir: data\nlog_dir: logs\nbulk:\n  confirm_days: 10\ndiscovery:\n  screen_alpha: 0.1\n", encoding="utf-8")
    (r / "config" / "gate.yaml").write_text(
        "fee_bps: 4.5\ndefault_slippage_bps: 5\nslippage_tiers_bps:\n  - [50000000, 1]\n  - [0, 8]\n", encoding="utf-8")
    rng = np.random.default_rng(0)
    ts = np.arange(NOW - N_DAYS * DAY, NOW, MIN, dtype=np.int64)
    n = len(ts)
    btc = 100 * np.exp(np.cumsum(rng.normal(0, 4e-4, n)))
    r_aaa = rng.normal(0, 8e-4, n)
    vol = np.full(n, 10.0)
    spikes = rng.choice(np.arange(2000, n - 300), size=3 * N_DAYS, replace=False)
    vol[spikes] = 1000.0
    r_aaa[spikes + 2] += 0.008                 # AAA jumps 0.8 % two minutes after each volume spike
    aaa = 10 * np.exp(np.cumsum(r_aaa) + np.log(btc / 100))
    for coin, px in (("BTC", btc), ("AAA", aaa)):
        df = pd.DataFrame({"ts": ts, "open": px, "high": px, "low": px, "close": px,
                           "volume": vol if coin == "AAA" else 10.0, "quote_volume": 1.0, "trades": 1,
                           "taker_buy_volume": 1.0, "taker_buy_quote_volume": 1.0})
        _write_coin(r / "data", coin, df)
    return r


MEMO = ("{'counterparty': 'slow sellers', 'why_they_lose': 'they sell late', 'why_not_arbitraged': 'too small', "
        "'cost_budget_bps': 25, 'kill_rule': 'ledger net < 0 after 60 events'}")


def _hyp(root, name: str, body: str, confirm: str = "None", horizons: str = "[5, 15]", extra: str = "",
         mechanism: bool = True) -> "Path":  # noqa: F821
    p = root / "hypotheses" / f"{name}.py"
    p.write_text(textwrap.dedent(f'''
        """Test hypothesis: volume spikes are followed by a move up; the other side is a slow seller."""
        import numpy as np
        import pandas as pd
        NAME = "{name}"
        FAMILY = "listing_event"
        HORIZONS = {horizons}
        REFRACTORY_MINUTES = 30
        WARMUP_DAYS = 1
        CONFIRM = {confirm}
        MECHANISM = {MEMO if mechanism else None}
        {extra}
        def events(bars):
        ''') + textwrap.indent(textwrap.dedent(body), "    "), encoding="utf-8")
    return p


SPIKE = """
med = bars["volume"].rolling(600, min_periods=100).median()
hit = bars["volume"] > 20 * med
return pd.DataFrame({"direction": 1}, index=bars.index[hit])
"""


def test_windows_do_not_overlap():
    (e0, e1), (c0, c1) = windows(365, NOW + 5 * 3_600_000)
    assert e1 + 1 == c0 and c1 == NOW - 1 and c1 - c0 + 1 == 365 * DAY


def test_load_hypothesis_validates(root):
    with pytest.raises(ValueError, match="NAME"):
        p = _hyp(root, "good_name", SPIKE)
        p.rename(root / "hypotheses" / "other_name.py")
        load_hypothesis(root / "hypotheses" / "other_name.py", root)
    with pytest.raises(PermissionError):
        load_hypothesis(root / "elsewhere.py", root)


def test_markouts_enter_one_bar_after_the_decision():
    n = 2000                                    # enough history for the pre-event volatility (24 h window)
    idx = pd.date_range("2026-01-01", periods=n, freq="1min", tz="UTC")
    close = 100 * (1 + 1e-4 * np.sin(np.arange(n)))
    close[1511:] *= 1.01                        # jumps on the bar right after the decision bar 1510
    close[1520:] *= 1.02
    bars = pd.DataFrame({"ts": idx.asi8 // 1_000_000, "close": close, "btc_close": 50.0}, index=idx)
    ev = pd.DataFrame({"direction": [1]}, index=idx[[1510]])
    m = markouts(bars, ev, [5, 10], "AAA").set_index("horizon")
    # entry = close of bar 1511: the jump at bar 1511 itself is NOT captured; the one at bar 1520 is (h = 10)
    assert m.loc[5, "gross"] == pytest.approx(0.0, abs=3) and m.loc[10, "gross"] == pytest.approx(1e4 * math.log(1.02), abs=3)
    assert m.loc[5, "sigma"] > 0 and m.loc[10, "sigma"] == pytest.approx(m.loc[5, "sigma"] * math.sqrt(2))


def test_refractory_keeps_first_event_per_direction():
    idx = pd.date_range("2026-01-01", periods=100, freq="1min", tz="UTC")
    bars = pd.DataFrame(index=idx)
    ev = pd.DataFrame({"direction": [1, 1, -1, 1]}, index=idx[[0, 10, 12, 40]])
    out = clean_events(ev, bars, refractory_min=30)
    assert list(out.index) == list(idx[[0, 12, 40]])


def test_explore_finds_planted_effect_and_stays_out_of_the_confirm_window(root):
    led = HypothesisLedger(root / "h.sqlite")
    res = run_screen(_hyp(root, "vol_spike_up", SPIKE), data_dir=root / "data", ledger=led, now_ms=NOW, root=root)
    assert not res.violations and res.mode == "explore"
    (e0, e1), _ = windows(10, NOW)
    assert res.window[1] == e1
    row = res.table[(res.table["horizon"] == 15) & (res.table["side"] == "follow")].iloc[0]
    assert row["mean_net"] > 30 and row["e"] > 100          # +80 bps jump minus 25 bps cost
    assert led.explore_count("vol_spike_up") == 1 and res.report.exists()


def test_look_ahead_is_refused(root):
    led = HypothesisLedger(root / "h.sqlite")
    cheat = """
nxt = bars["close"].shift(-5) / bars["close"] - 1
hit = nxt > 0.004
return pd.DataFrame({"direction": 1}, index=bars.index[hit])
"""
    res = run_screen(_hyp(root, "cheat", cheat), data_dir=root / "data", ledger=led, now_ms=NOW, root=root)
    assert res.violations and res.table.empty


def test_confirm_is_once_per_version_and_bar_rises(root):
    led = HypothesisLedger(root / "h.sqlite")
    with pytest.raises(ValueError, match="CONFIRM"):
        run_screen(_hyp(root, "vol_spike_up", SPIKE), confirm=True, data_dir=root / "data", ledger=led, now_ms=NOW,
                   root=root)
    p = _hyp(root, "vol_spike_up", SPIKE, confirm="{'horizon': 15, 'side': 'follow'}")
    t1 = 1 / (0.1 * elond_gamma(1))
    assert led.next_threshold(0.1) == (1, pytest.approx(t1)) and 30 < t1 < 40
    res = run_screen(p, confirm=True, data_dir=root / "data", ledger=led, now_ms=NOW, root=root)
    assert res.confirm["seq"] == 1 and res.confirm["threshold"] == pytest.approx(t1)
    assert (res.table["horizon"] == 15).all()
    with pytest.raises(PermissionError):
        run_screen(p, confirm=True, data_dir=root / "data", ledger=led, now_ms=NOW, root=root)
    d = 1 if res.confirm["passed"] else 0
    assert led.next_threshold(0.1)[1] == pytest.approx(1 / (0.1 * elond_gamma(2) * (d + 1)))


def test_elond_spending_sequence_never_exceeds_the_budget():
    import numpy as np

    g = np.array([elond_gamma(i) for i in range(1, 2_000_001)])
    assert np.all(np.diff(g) <= 0) and g.sum() < 1.0                   # FDR control needs sum <= 1
    need = {i: 1 / (0.1 * elond_gamma(i)) for i in (1, 2, 5, 10, 20, 100)}
    assert [round(need[i], -1 if need[i] < 1e3 else -2) for i in need] == [40, 110, 500, 1500, 4500, 38800]


def test_confirmed_hypothesis_is_forward_tracked_on_hl(root, tmp_path):
    """A confirmed hypothesis's events on HL 1m data become ledger events (exact version only, no duplicates)."""
    from botterter.data.store import write_rows
    from botterter.discovery.forward import update_confirmed
    from botterter.discovery.ledger import DEFAULTS, SignalLedger

    data = tmp_path / "hl"
    now = NOW
    t0 = now - 3 * DAY
    rng = np.random.default_rng(4)
    candles, ctx = [], []
    for sym, base in (("BTC", 100.0), ("AAA", 10.0)):
        px = base
        for k in range(3 * 1440):
            ts = t0 + k * MIN
            px *= math.exp(rng.normal(0, 5e-4))
            vol = 1000.0 if (sym == "AAA" and k % 700 == 0 and k > 900) else 10.0
            candles.append({"ts": ts, "symbol": sym, "open": px, "high": px, "low": px, "close": px, "volume": vol,
                            "trades": 1})
            ctx.append({"ts": ts + 30_000, "symbol": sym, "mark": px, "index": px, "mid": px, "funding_rate": 0.0,
                        "funding_interval_h": 1.0, "open_interest": 5.0, "open_interest_usd": 5.0 * px,
                        "premium": 0.0, "day_volume_usd": 1e6})
    write_rows(data, "candles", "hyperliquid", candles)
    write_rows(data, "market_ctx", "hyperliquid", ctx)
    p = _hyp(root, "vol_spike_up", SPIKE, confirm="{'horizon': 15, 'side': 'follow'}")
    hl = HypothesisLedger(root / "h.sqlite")
    from botterter.discovery.screen import load_hypothesis

    hyp = load_hypothesis(p, root)
    hl.record_confirmation(hyp, 15, "follow", 1e6, 0.1, 50, 30.0)            # pretend it passed
    led = SignalLedger(tmp_path / "l.sqlite", json.loads(json.dumps(DEFAULTS)))
    led.db.execute("insert into meta values ('hyp_wm:vol_spike_up:' || ?, ?)", (hyp.version, str(t0 + DAY)))
    n = update_confirmed(led, data, now, root=root, hyp_ledger=hl)
    got = led.db.execute("select scanner, symbol, direction, ts from events").fetchall()
    assert n == len(got) >= 2 and {g[0] for g in got} == {"hyp:vol_spike_up"} and {g[1] for g in got} == {"AAA"}
    assert all((g[3] - MIN - t0) % (700 * MIN) == 0 for g in got)          # decision = close of the spike bar
    assert update_confirmed(led, data, now, root=root, hyp_ledger=hl) == 0  # nothing new, no duplicates
    p.write_text(p.read_text(encoding="utf-8") + "\n# edited\n", encoding="utf-8")
    led.db.execute("delete from meta")
    assert update_confirmed(led, data, now, root=root, hyp_ledger=hl) == 0  # changed file: not the confirmed one


def test_confirm_in_a_research_session_shows_only_the_verdict(root, monkeypatch):
    from botterter.data.query import CUTOFF_ENV as RESEARCH_CUTOFF_ENV

    monkeypatch.setenv(RESEARCH_CUTOFF_ENV, str(NOW - 45 * DAY))
    led = HypothesisLedger(root / "h.sqlite")
    p = _hyp(root, "vol_spike_up", SPIKE, confirm="{'horizon': 15, 'side': 'follow'}")
    res = run_screen(p, confirm=True, data_dir=root / "data", ledger=led, now_ms=NOW, root=root)
    text = res.report.read_text(encoding="utf-8")
    assert res.hidden and "Confirmation #1" in text and "| horizon |" not in text
    stored = led.db.execute("select result_json from screens where mode = 'confirm'").fetchone()[0]
    assert '"table": [{' in stored                                   # kept for humans


# ---------------------------------------------------------------------------- 2026-12-09: counterparty / events
def test_confirm_needs_the_mechanism_memo_but_explore_does_not(root):
    led = HypothesisLedger(root / "h.sqlite")
    p = _hyp(root, "vol_spike_up", SPIKE, confirm="{'horizon': 15, 'side': 'follow'}", mechanism=False)
    res = run_screen(p, data_dir=root / "data", ledger=led, now_ms=NOW, root=root)
    assert "Warning" in res.report.read_text(encoding="utf-8")
    with pytest.raises(ValueError, match="mechanism memo"):
        run_screen(p, confirm=True, data_dir=root / "data", ledger=led, now_ms=NOW, root=root)
    assert led.next_threshold(0.1)[0] == 1                              # the refusal used no confirmation slot


def test_entry_ms_hourly_waits_for_the_next_hh11_after_the_data_lag():
    from botterter.discovery.screen import HOUR, entry_ms

    h0 = NOW                                                            # 00:00 UTC
    assert entry_ms(h0 + 3 * MIN) == h0 + 3 * MIN                       # next_bar: the bar after the decision
    assert entry_ms(h0 - 10 * MIN, "hourly") == h0 + 11 * MIN           # 23:50 + 15 min lag -> 00:11
    assert entry_ms(h0 + 3 * MIN, "hourly") == h0 + HOUR + 11 * MIN     # 00:03 + 15 = 00:18 -> 01:11
    assert entry_ms(h0 - 4 * MIN, "hourly") == h0 + 11 * MIN            # exactly on the slot


def _bars(n: int, close, fund=0.0, btc_fund=0.0, start=NOW):
    ts = start + np.arange(n, dtype=np.int64) * MIN
    idx = pd.to_datetime(ts, unit="ms", utc=True)
    return pd.DataFrame({"ts": ts, "close": close, "btc_close": 50.0, "funding_rate_h": fund,
                         "btc_funding_rate_h": btc_fund}, index=idx)


def test_markouts_hourly_entry_starts_at_the_hh11_bar():
    n = 4000
    close = np.full(n, 100.0) * (1 + 1e-4 * np.sin(np.arange(n)))
    close[1520:] *= 1.02                                                # 25:20 after start: before the entry
    close[1600:] *= 1.03                                                # after the entry
    bars = _bars(n, close)
    ev = pd.DataFrame({"direction": [1]}, index=bars.index[[1500]])     # decision bar 25:00, closes 25:01
    m = markouts(bars, ev, [120], "AAA", entry="hourly").iloc[0]
    # 25:01 + 15 min -> entry bar opens 26:11 (index 1571), exit 120 bars later
    assert m["exit_ts"] == bars["ts"].iloc[1571 + 120]
    assert m["gross"] == pytest.approx(1e4 * math.log(1.03), abs=3)


def test_long_horizon_markouts_charge_funding_net_of_the_btc_hedge():
    n = 7000
    close = 100 * (1 + 1e-4 * np.sin(np.arange(n)))
    bars = _bars(n, close, fund=0.0010, btc_fund=0.0002)                # per hour: long pays 8 bps/h net
    ev = pd.DataFrame({"direction": [1, -1]}, index=bars.index[[100, 200]])
    m = markouts(bars, ev, [1440, 2880], "AAA").set_index(["horizon", "ts"])
    short = m.xs(1440)
    assert (short["funding"] == 0).all()                                # <= 1 day: unchanged (no funding)
    long_ = m.xs(2880)
    up, down = long_.iloc[0], long_.iloc[1]
    assert up["funding"] == pytest.approx(-8.0 * 48, rel=1e-6)          # 48 h x 8 bps paid by the long
    assert down["funding"] == pytest.approx(+8.0 * 48, rel=1e-6)        # the short receives it
    assert up["gross"] - up["funding"] == pytest.approx(0.0, abs=3)


def test_long_horizons_batch_by_multi_day_blocks(root):
    led = HypothesisLedger(root / "h.sqlite")
    p = _hyp(root, "vol_spike_up", SPIKE, horizons="[15, 4320]")
    res = run_screen(p, data_dir=root / "data", ledger=led, now_ms=NOW, root=root)
    t = res.table.set_index(["horizon", "side"])
    assert t.loc[(4320, "follow"), "days"] <= math.ceil(t.loc[(15, "follow"), "days"] / 3) + 1
    assert "density" in res.table.columns and "funding |" in res.report.read_text(encoding="utf-8")


def test_horizon_and_entry_are_validated(root):
    with pytest.raises(ValueError, match="HORIZONS"):
        load_hypothesis(_hyp(root, "too_long", SPIKE, horizons="[20000]"), root)
    with pytest.raises(ValueError, match="ENTRY"):
        load_hypothesis(_hyp(root, "bad_entry", SPIKE, extra='ENTRY = "daily"'), root)
    assert load_hypothesis(_hyp(root, "ok_entry", SPIKE, horizons="[60, 10080]", extra='ENTRY = "hourly"'), root)


def test_null_long_horizon_screen_rarely_reaches_the_pilot_bar():
    """No edge, 7-day horizon, events every day sharing one market path (overlapping holding periods, same side):
    with one-day batches this null reached e >= 10 in ~27 % of runs; ceil(h / 1 day)-day blocks keep it ~0.5 %."""
    from botterter.discovery.screen import summarize

    rng = np.random.default_rng(7)
    hits, runs = 0, 60
    for _ in range(runs):
        days = 400
        n = days * 6                                                   # ~6 events a day
        ts = np.sort(rng.integers(0, days * DAY, n)) + NOW
        # a common market path: events within a week share most of their markout (strong overlap)
        path = np.cumsum(rng.normal(0, 60, days + 8))
        d0 = (ts - NOW) // DAY
        gross = (path[d0 + 7] - path[d0]) + rng.normal(0, 80, n)
        m = pd.DataFrame({"ts": ts, "coin": "AAA", "horizon": 10080, "gross": gross,
                          "sigma": 160.0, "funding": 0.0})
        t = summarize(m, {"AAA": 0.0})
        hits += int((t["e"] >= 10).any())
    assert hits / runs <= 0.05


def _hl_data(tmp_path, days: int = 3):
    from botterter.data.store import write_rows

    data = tmp_path / "hl"
    t0 = NOW - days * DAY
    candles, ctx = [], []
    for sym, base in (("BTC", 100.0), ("AAA", 10.0)):
        for k in range(days * 1440):
            ts = t0 + k * MIN
            candles.append({"ts": ts, "symbol": sym, "open": base, "high": base, "low": base, "close": base,
                            "volume": 10.0, "trades": 1})
            ctx.append({"ts": ts + 30_000, "symbol": sym, "mark": base, "index": base, "mid": base,
                        "funding_rate": 1e-5, "funding_interval_h": 1.0, "open_interest": 5.0,
                        "open_interest_usd": 5.0 * base, "premium": 0.0, "day_volume_usd": 1e6})
    write_rows(data, "candles", "hyperliquid", candles)
    write_rows(data, "market_ctx", "hyperliquid", ctx)
    return data, t0


ANN = """
hit = bars["ann_kind"].fillna("").str.contains("upbit_krw_listing")
return pd.DataFrame({"direction": -1}, index=bars.index[hit])
"""


def test_announcement_hypothesis_fires_on_hl_with_hourly_entry_and_its_confirmed_horizon(root, tmp_path):
    """hl_frames carry ann_* (before 2026-12-09 they did not, so announcement hypotheses never fired forward); the
    event is stamped when the hourly signal worker would act, and the ledger measures the confirmed 3-day horizon."""
    from botterter.data.announcements import COLS, path as ann_path
    from botterter.discovery.forward import hl_frames, update_confirmed
    from botterter.discovery.ledger import DEFAULTS, SignalLedger

    data, t0 = _hl_data(tmp_path)
    pub = t0 + DAY + 5 * 3_600_000 + 2 * MIN + 17_000                       # day 2, 05:02:17
    ann = pd.DataFrame([{"ts": pub, "source": "upbit", "catalog": "trade", "kind": "upbit_krw_listing",
                         "symbol": "AAA", "ticker": "AAA", "effective_ms": np.nan, "title": "t", "id": "1"}])[COLS]
    ann_path(data).parent.mkdir(parents=True, exist_ok=True)
    ann.to_parquet(ann_path(data), index=False)
    f = hl_frames(data, t0, NOW)
    assert f["AAA"]["ann_kind"].notna().sum() == 1 and "btc_funding_rate_h" in f["AAA"] and "listed_days" in f["AAA"]

    p = _hyp(root, "krw_fade", ANN, confirm="{'horizon': 4320, 'side': 'follow'}", horizons="[60, 4320]",
             extra='ENTRY = "hourly"')
    hl = HypothesisLedger(root / "h.sqlite")
    hyp = load_hypothesis(p, root)
    hl.record_confirmation(hyp, 4320, "follow", 1e6, 0.1, 50, 30.0)
    cfg = json.loads(json.dumps(DEFAULTS))
    led = SignalLedger(tmp_path / "l.sqlite", cfg)
    led.db.execute("insert into meta values ('hyp_wm:krw_fade:' || ?, ?)", (hyp.version, str(t0 + DAY)))
    assert update_confirmed(led, data, NOW, root=root, hyp_ledger=hl) == 1
    ts, meta = led.db.execute("select ts, metrics_json from events").fetchone()
    decision = (pub // MIN) * MIN + MIN                                     # close of the 05:02 bar
    from botterter.discovery.screen import entry_ms

    assert ts + int(cfg["entry_delay_seconds"]) * 1000 == entry_ms(decision, "hourly") + MIN   # close of 06:11
    assert json.loads(meta)["horizon"] == 4320
    led.update_markouts(data, now_ms=NOW)
    hs = {r[0] for r in led.db.execute("select horizon from markouts where status = 'done'")}
    assert 4320 not in hs and 1440 in hs                                    # 3 days have not passed yet ...
    res = led.evaluate(now_ms=NOW)
    assert any(h.key == "hyp:krw_fade@4320m" for h in res.hypotheses)       # ... but it is a ledger hypothesis


def test_scan_announcement_refresh_never_raises_and_is_throttled(tmp_path, monkeypatch):
    import botterter.data.announcements as A
    from botterter.scanners.runner import refresh_announcements

    def boom(*a, **k):
        raise OSError("network down")

    monkeypatch.setattr(A, "refresh", boom)
    assert refresh_announcements(tmp_path)["ok"] is False                   # no file yet -> tries, fails quietly
    A.path(tmp_path).parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(columns=A.COLS).to_parquet(A.path(tmp_path), index=False)
    r = refresh_announcements(tmp_path)
    assert r["ok"] and r["skipped"]                                         # fresh file: no fetch this scan


def test_long_horizon_sigma_comes_from_daily_returns_not_the_event_minute():
    """A pump minute makes 1m vol huge; for h > 1 day the predicted SD uses the last 30 daily changes instead."""
    from botterter.discovery.screen import LONG_SIGMA_MULT

    rng = np.random.default_rng(2)
    n = 40 * 1440
    lr = rng.normal(0, 0.03 / math.sqrt(1440), n)                         # random walk, 3 % daily SD
    lr[35 * 1440 - 30: 35 * 1440] += np.tile([0.01, -0.01], 15)            # a wild, flat 30 minutes before the event
    bars = _bars(n, 100 * np.exp(np.cumsum(lr)))
    ev = pd.DataFrame({"direction": [-1]}, index=bars.index[[35 * 1440]])
    m = markouts(bars, ev, [1440, 4320], "AAA").set_index("horizon")
    one_minute_rule_3d = m.loc[1440, "sigma"] * math.sqrt(3)               # what the 1m rule would say at 3 days
    assert m.loc[4320, "sigma"] < one_minute_rule_3d / 3
    assert m.loc[4320, "sigma"] == pytest.approx(300 * math.sqrt(3) * LONG_SIGMA_MULT, rel=0.35)


def test_skewed_null_with_underestimated_scale_stays_controlled():
    """Long-horizon sigma can still be too small at events (Upbit listings: ~1.6x). With 60 batches a skewed null
    (steady small gains, rare large losses) must rarely reach e >= 10 at 1.6x; it starts to break near 2x."""
    from botterter.discovery import estats

    rng = np.random.default_rng(3)
    hits = 0
    for _ in range(300):
        lot = np.where(rng.random(60) < 0.05, 300.0, -300.0 * 0.05 / 0.95)
        x = -lot * 69 / (300 * math.sqrt(0.05 * 0.95) / 0.95)
        f, d, _ = estats.evidence_path(x + 20.0, 20.0, 69.0 / 1.6, min_prior=5, inflation=1.15)
        hits += max(f.max(), d.max()) >= 10
    assert hits / 300 <= 0.03
