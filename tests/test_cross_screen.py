"""Cross-sectional screen mode (discovery/cross.py, added 2026-12-09)."""
from __future__ import annotations

import textwrap

import numpy as np
import pandas as pd
import pytest

from botterter.data.bulk import SCHEMAS, write_month
from botterter.discovery import cross
from botterter.discovery.screen import DAY, MIN, HypothesisLedger, load_hypothesis, run_screen

NOW = 1_796_688_000_000          # 2026-12-08 00:00 UTC
N_DAYS = 70
COINS = [f"C{i:02d}" for i in range(12)]


def _write(data, coin, df):
    df = df.assign(symbol=coin)
    month = pd.to_datetime(df["ts"], unit="ms", utc=True).dt.strftime("%Y-%m")
    cols = [f.name for f in SCHEMAS["bn_klines"]]
    for m, part in df.groupby(month):
        write_month(data, "bn_klines", m, coin, part[cols].reset_index(drop=True), merge=False)


@pytest.fixture
def root(tmp_path):
    """12 coins, 1m bars. Planted effect: coins whose PREVIOUS day was weak bounce the next day (daily reversal)."""
    r = tmp_path / "root"
    (r / "config").mkdir(parents=True)
    (r / "hypotheses").mkdir()
    (r / "config" / "settings.yaml").write_text(
        "data_dir: data\nlog_dir: logs\nbulk:\n  confirm_days: 10\ndiscovery:\n  screen_alpha: 0.1\n", encoding="utf-8")
    (r / "config" / "gate.yaml").write_text(
        "fee_bps: 4.5\ndefault_slippage_bps: 5\nslippage_tiers_bps:\n  - [0, 1]\n", encoding="utf-8")
    rng = np.random.default_rng(1)
    ts = np.arange(NOW - N_DAYS * DAY, NOW, MIN, dtype=np.int64)
    days = (ts - ts[0]) // DAY
    shocks = rng.normal(0, 0.03, (N_DAYS + 1, len(COINS)))          # one shock per coin per day
    for j, c in enumerate(COINS + ["BTC"]):
        if c == "BTC":
            r1 = rng.normal(0, 3e-4, len(ts))
        else:
            # day d drifts by shock[d] - 0.5 * shock[d-1]: yesterday's losers recover half of it today
            drift = (shocks[days, j] - 0.5 * np.where(days > 0, shocks[np.maximum(days - 1, 0), j], 0)) / 1440
            r1 = drift + rng.normal(0, 2e-4, len(ts))
        px = 10 * np.exp(np.cumsum(r1))
        _write(r / "data", c, pd.DataFrame({"ts": ts, "open": px, "high": px, "low": px, "close": px, "volume": 1.0,
                                            "quote_volume": 1e6, "trades": 1, "taker_buy_volume": 0.5,
                                            "taker_buy_quote_volume": 5e5}))
    return r


def _hyp(root, name, body, confirm="None", extra=""):
    p = root / "hypotheses" / f"{name}.py"
    p.write_text(textwrap.dedent(f'''
        """Cross test: yesterday's losers beat yesterday's winners today; the other side chases momentum."""
        import numpy as np
        import pandas as pd
        NAME = "{name}"
        KIND = "cross"
        FAMILY = "other"
        BAR_MINUTES = 60
        HORIZONS = [1440]
        QUANTILE = 0.25
        MIN_COINS = 8
        WARMUP_DAYS = 10
        CONFIRM = {confirm}
        {extra}
        def scores(panel):
        ''') + textwrap.indent(textwrap.dedent(body), "    "), encoding="utf-8")
    return p


REVERSAL = """
close = panel["close"]
return close / close.shift(24) - 1
"""


def test_validate_rejects_bad_settings(root):
    p = _hyp(root, "bad_h", REVERSAL, extra="HORIZONS = [90]")
    with pytest.raises(ValueError, match="multiples"):
        load_hypothesis(p, root)
    p = _hyp(root, "bad_q", REVERSAL, extra="QUANTILE = 0.9")
    with pytest.raises(ValueError, match="QUANTILE"):
        load_hypothesis(p, root)


def test_leg_weights():
    s = np.array([1.0, 2.0, 3.0, 4.0, np.nan, 5.0, 6.0, 7.0])
    w = cross.leg_weights(s, np.ones(8), 0.25, 4, "equal")
    assert w.sum() == pytest.approx(0) and np.abs(w).sum() == pytest.approx(1)
    assert w[7] == pytest.approx(0.5) and w[0] == pytest.approx(-0.5) and w[4] == 0   # k = floor(0.25*7) = 1
    assert not cross.leg_weights(s, np.ones(8), 0.25, 8, "equal").any()            # too few scored coins
    v = np.array([1.0, 2.0, 1, 1, 1, 1, 1.0, 2.0])
    w2 = cross.leg_weights(s, v, 0.3, 4, "inv_vol")                                  # k = 2: legs {7,6} / {0,1}
    assert w2[6] == pytest.approx(2 * w2[7]) and w2[0] == pytest.approx(2 * w2[1])


def test_explore_finds_the_planted_reversal(root):
    led = HypothesisLedger(root / "h.sqlite")
    res = run_screen(_hyp(root, "daily_reversal", REVERSAL), data_dir=root / "data", ledger=led, now_ms=NOW, root=root)
    assert not res.violations and res.mode == "explore"
    t = res.table.set_index("side")
    assert t.loc["fade", "mean_net"] > 0 > t.loc["follow", "mean_net"]
    assert t.loc["fade", "t_day"] > 3 and t.loc["fade", "e"] > 20
    assert t.loc["fade", "events"] >= 40                       # ~ one rebalance per day in the explore window
    assert "Cross-sectional" in res.report.read_text(encoding="utf-8")
    assert res.window[1] < NOW - 10 * DAY                      # never reads the confirm window


def test_lookahead_is_refused(root):
    led = HypothesisLedger(root / "h.sqlite")
    cheat = """
close = panel["close"]
return close.shift(-24) / close - 1
"""
    res = run_screen(_hyp(root, "cheat_x", cheat), data_dir=root / "data", ledger=led, now_ms=NOW, root=root)
    assert res.violations and res.table.empty


def test_confirm_once(root):
    led = HypothesisLedger(root / "h.sqlite")
    p = _hyp(root, "rev_c", REVERSAL, confirm='{"horizon": 1440, "side": "fade"}')
    res = run_screen(p, confirm=True, data_dir=root / "data", ledger=led, now_ms=NOW, root=root)
    assert res.confirm and res.confirm["side"] == "fade" and res.window[0] >= NOW - 11 * DAY
    with pytest.raises(PermissionError):
        run_screen(p, confirm=True, data_dir=root / "data", ledger=led, now_ms=NOW, root=root)


def test_template_loads():
    from botterter.config import PROJECT_ROOT

    mod = load_hypothesis.__globals__["ModuleType"]("t")
    src = (PROJECT_ROOT / "hypotheses" / "_template_cross.py").read_text(encoding="utf-8")
    exec(compile(src, "_template_cross.py", "exec"), mod.__dict__)
    assert cross.validate(mod) == [240, 1440, 4320]


def test_funding_is_charged_to_the_book():
    """Flat prices; coin A (top score, long) pays 1 bp per hourly settlement, coin B (short) receives 1 bp."""
    from types import SimpleNamespace

    idx = pd.date_range("2026-01-01", periods=24 * 12, freq="60min", tz="UTC")
    coins = ["A", "B"]
    flat = pd.DataFrame(10.0, index=idx, columns=coins)
    panel = {f: flat.copy() for f in cross.PANEL_FIELDS}
    panel["quote_volume"] = flat * 1e6
    nmin = pd.DataFrame(60, index=idx, columns=coins)
    fund = pd.DataFrame({"A": 1e-4, "B": 1e-4}, index=idx)
    mod = SimpleNamespace(BAR_MINUTES=60, QUANTILE=0.5, MIN_COINS=2, WEIGHTING="equal",
                          scores=lambda p: pd.DataFrame({"A": 1.0, "B": 0.0}, index=p["close"].index))
    lo = int(idx[24 * 8].value // 1_000_000)
    hi = int(idx[-1].value // 1_000_000)
    p = cross.periods(mod, panel, flat, nmin, [1440], lo, hi, {"A": 2.0, "B": 2.0}, fund, 1.5)
    assert len(p) >= 2
    # long 0.5 x 24 settlements x 1 bp paid, short 0.5 x 24 x 1 bp received: net zero; A rate 2 bp -> pays 12 bp
    assert p["funding"].abs().max() == pytest.approx(0.0, abs=1e-9)
    fund["A"] = 2e-4
    p2 = cross.periods(mod, panel, flat, nmin, [1440], lo, hi, {"A": 2.0, "B": 2.0}, fund, 1.5)
    assert p2["funding"].iloc[0] == pytest.approx(-12.0) and p2["gross"].iloc[0] == pytest.approx(-12.0)
    assert p2["cost_maker"].iloc[0] == pytest.approx(1.0 * 1.5) and p2["cost"].iloc[0] == pytest.approx(1.0)


def test_factor_sweep_finds_the_planted_reversal(root, monkeypatch):
    from botterter.discovery import factors as F

    monkeypatch.setattr(F, "MIN_COINS", 8)
    monkeypatch.setattr(F, "FACTORS", {k: F.FACTORS[k] for k in ("mom_1d", "low_vol")})
    led = HypothesisLedger(root / "h.sqlite")
    out = F.run(data_dir=root / "data", root=root, now_ms=NOW, ledger=led)
    r = {(x["factor"], x["side"], x["horizon"]): x for x in out["rows"] if x["kind"] == "single"}
    assert r[("mom_1d", "fade", 1440)]["t_day"] > 3 > r[("mom_1d", "follow", 1440)]["t_day"]
    assert (root / "reports" / "factors.md").exists() and led.explore_count("factor:mom_1d") == 1


def test_factor_sweep_counts_only_coins_priced_in_the_window(root, monkeypatch):
    """auto-fix 2026-12-23: a coin whose bulk history starts after the explore window (inside the hidden confirm days)
    is in the coin list but not in the sweep, so the report must not count it."""
    from botterter.discovery import factors as F
    from botterter.discovery.screen import bulk_coins

    ts = np.arange(NOW - 5 * DAY, NOW, MIN, dtype=np.int64)         # confirm_days is 10 in the fixture
    _write(root / "data", "LATE", pd.DataFrame({"ts": ts, "open": 1.0, "high": 1.0, "low": 1.0, "close": 1.0,
                                                "volume": 1.0, "quote_volume": 1e6, "trades": 1,
                                                "taker_buy_volume": 0.5, "taker_buy_quote_volume": 5e5}))
    monkeypatch.setattr(F, "MIN_COINS", 8)
    monkeypatch.setattr(F, "FACTORS", {"mom_1d": F.FACTORS["mom_1d"]})
    out = F.run(data_dir=root / "data", root=root, now_ms=NOW, ledger=HypothesisLedger(root / "h.sqlite"))
    assert "LATE" in bulk_coins(root / "data")
    assert out["coins"] == len(COINS) + 1                           # + BTC, without LATE
    assert f", {len(COINS) + 1} coins, " in (root / "reports" / "factors.md").read_text(encoding="utf-8")


def test_factor_sweep_conditional_timing_and_bh(root, monkeypatch):
    """Since 2026-12-17: conditional pairs and BTC timing cells join the sweep, BH q over every cell decides the
    candidates, and conditional / timing cells are logged once per run, not per cell."""
    from botterter.discovery import factors as F

    monkeypatch.setattr(F, "MIN_COINS", 8)
    monkeypatch.setattr(F, "FACTORS", {k: F.FACTORS[k] for k in ("mom_1d", "low_vol")})
    led = HypothesisLedger(root / "h.sqlite")
    out = F.run(data_dir=root / "data", root=root, now_ms=NOW, ledger=led)
    kinds = {x["kind"] for x in out["rows"]}
    assert kinds == {"single", "conditional", "timing"} and out["cells"] == len(out["rows"])
    cond = [x for x in out["rows"] if x["kind"] == "conditional"]
    assert {x["condition"] for x in cond} == {"calm high half", "calm low half"}      # low_vol is the "calm" split
    assert all(x["factor"] == "mom_1d" for x in cond)                                 # never split by itself
    assert all(x["asset"] == "BTC" for x in out["rows"] if x["kind"] == "timing")     # the fixture has no ETH
    q = np.array([x["q"] for x in out["rows"]])
    p = np.array([F.p_one_sided(x["t_day"]) for x in out["rows"]])
    assert ((q >= p - 1e-12) & (q <= 1)).all()
    assert out["rows"][[i for i, x in enumerate(out["rows"]) if (x["kind"], x["factor"], x["side"], x["horizon"])
                        == ("single", "mom_1d", "fade", 1440)][0]]["q"] < 0.05
    assert all(x["candidate"] == F.is_candidate(x) for x in out["rows"])
    assert led.explore_count("factor:_conditional") == 1 and led.explore_count("factor:_timing") == 1
    md = (root / "reports" / "factors.md").read_text(encoding="utf-8")
    assert "## Conditional pairs" in md and "## BTC / ETH timing" in md and "Benjamini-Hochberg" in md
