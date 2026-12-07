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


def _hyp(root, name: str, body: str, confirm: str = "None") -> "Path":  # noqa: F821
    p = root / "hypotheses" / f"{name}.py"
    p.write_text(textwrap.dedent(f'''
        """Test hypothesis: volume spikes are followed by a move up; the other side is a slow seller."""
        import numpy as np
        import pandas as pd
        NAME = "{name}"
        FAMILY = "listing_event"
        HORIZONS = [5, 15]
        REFRACTORY_MINUTES = 30
        WARMUP_DAYS = 1
        CONFIRM = {confirm}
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
