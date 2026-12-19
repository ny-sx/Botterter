"""Portfolio tests of the FX sweep (design review C, human decision 2026-12-19): a rule weak on each instrument but
consistent across many is a lead only as a basket (its own BH family), and the demo lab trades such a cell as one
multi-symbol BasketRule file."""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from botterter.fx import lab as L
from botterter.fx import sweep as S
from botterter.fx.history import FxHistory
from botterter.fx.servertime import utc_to_server_ms
from botterter.fx.settings import load_fx_settings
from botterter.fx.strategy import FxBars, load
from test_fx_gate import _duka, utc

PAIRS = ["EURUSD", "GBPUSD", "AUDUSD", "NZDUSD", "USDCAD", "USDCHF", "EURGBP", "EURJPY", "GBPJPY", "AUDJPY",
         "EURCHF", "CADJPY"]


def _cfg(root):
    (root / "config").mkdir(parents=True, exist_ok=True)
    inst = ", ".join(f"{p}: 100000" for p in PAIRS)
    (root / "config" / "fx.yaml").write_text(
        "bridges:\n  b1: {terminal: 'C:/MT5/b1/terminal64.exe', port: 18901}\n"
        "  b2: {terminal: 'C:/MT5/b2/terminal64.exe', port: 18902}\nserver_time: ny_close\n"
        "engine: {bridge: b1, cov_bars: 300}\nlab: {bridge: b2, sweep_top_n: 5}\n"
        f"dukascopy: {{instruments: {{{inst}}}}}\n", encoding="utf-8")
    return load_fx_settings(root)


def _plant_tuesday(data, sym, seed, drift_day=0.002):
    """H1 candles with a small rise on every server Tuesday: t ~ 1 .. 2.6 per instrument over four years."""
    df = _duka(data, sym, "2019-01-01", "2023-06-01", seed=seed, vol=0.002)
    srv_wd = (utc_to_server_ms(df["ts"].to_numpy(dtype="int64"), "ny_close") // 86_400_000 + 3) % 7
    drift = np.where(srv_wd == 1, drift_day / 24, 0.0)
    close = df["bid_close"].to_numpy() * np.exp(np.cumsum(drift))
    df["bid_close"], df["ask_close"] = close, close + 0.00005
    df["bid_open"] = np.r_[close[0], close[:-1]]
    df["bid_high"] = np.maximum(df["bid_open"], close) * 1.0005
    df["bid_low"] = np.minimum(df["bid_open"], close) * 0.9995
    month = pd.to_datetime(df["ts"], unit="ms").dt.strftime("%Y-%m")
    for m, part in df.groupby(month):
        part.to_parquet(data / "fx_duka" / "tf=H1" / f"symbol={sym}" / f"{m}.parquet", index=False)


def test_a_weak_common_effect_is_a_lead_only_as_a_basket(tmp_path, monkeypatch):
    monkeypatch.setattr(S, "TFS", {"H4": (1, 6), "D1": (1, 5)})
    monkeypatch.setattr(S, "PORT_TFS", {"D1": (1, 5)})
    cfg = _cfg(tmp_path)
    for i, p in enumerate(PAIRS):
        _plant_tuesday(tmp_path / "data", p, seed=100 + i)
    hist = FxHistory.load(cfg, tmp_path / "data", respect_cutoff=False)
    res = S.sweep(cfg, hist, utc(2023, 6, 1))
    single, port = res[res["kind"] == "single"], res[res["kind"] == "portfolio"]
    tue = (single["rule"] == "weekday_tue_long") & (single["h"] == 1)
    assert tue.sum() == len(PAIRS) and not single.loc[tue, "lead"].any()          # weak on each instrument
    hit = port[(port["rule"] == "weekday_tue_long") & (port["h"] == 1)]
    assert set(hit["symbol"]) == {"basket:forex", "basket:all"} and hit["lead"].all()
    assert hit["t"].min() > 2 * single.loc[tue, "t"].abs().median()
    assert hit["members"].iloc[0].split(",") == sorted(PAIRS)
    assert {"tsmom_21", "tsmom_252"} <= set(port["rule"]) and {1, 5} <= set(port.loc[port["rule"] == "tsmom_63", "h"])
    # (h = 21: about 52 non-overlapping samples in 4.4 years, under MIN_SAMPLES; real D1 history starts ~2007)
    # separate BH families: the portfolio q values come from the portfolio p values alone
    from botterter.discovery.factors import bh
    assert np.allclose(port.sort_index()["q"], bh(port.sort_index()["p"].tolist()))
    p = S.write_report(res, utc(2023, 6, 1), tmp_path / "fx_factors.md")
    text = p.read_text(encoding="utf-8")
    assert "## Portfolio tests (" in text and "basket:forex" in text and "|t| needed for q <= 0.1" in text
    # the lab picks the basket cell and trades it as one multi-symbol file
    picked = [c for c in L.pick_cells(res, cfg) if c["source"].startswith("basket:")]
    assert picked and picked[0]["rule"] == "weekday_tue_long"
    L.sync_sweep(res, cfg, tmp_path, now_ms=utc(2023, 6, 2))
    f = tmp_path / "strategies" / "fx" / "lab" / f"{picked[0]['name']}.py"
    strat = load(f).strategy
    assert strat.SYMBOLS == sorted(PAIRS) and type(strat).__mro__[1].__name__ == "BasketRule"
    bars = FxBars.from_rows("D1", {s: hist.symbol_bars(s, "D1") for s in PAIRS})
    w = strat.weights(bars)
    g = w.abs().sum(axis=1)
    assert ((g - 1).abs() < 1e-9)[g > 0].all() and (g > 0).mean() == pytest.approx(0.2, abs=0.05)   # Tuesdays only
    assert (np.sign(w[g > 0]) >= 0).all().all()
