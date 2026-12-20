"""basis_divergence: a no-trade bar's close (the last trade's price) is not a basis (auto-fix 2026-12-20, PNUT #2342)."""
import numpy as np
import pandas as pd

from botterter.scanners.market import BasisDivergence

CFG = {"window_minutes": 30, "min_abs_bps": 20, "min_z": 3.0}
N = 72 * 60


class _Ctx:
    def __init__(self, panels):
        self.panels = panels

    def close_1m(self, exchange, hours):
        return self.panels[exchange]


def _ctx(hl_vol):
    """HL tracks Binance (~1 bps basis noise), then its close freezes for the last 30 minutes while Binance drops 10 %."""
    idx = pd.date_range("2026-12-17", periods=N, freq="1min", tz="UTC")
    rng = np.random.default_rng(0)
    bn = 1.0 + 0.0002 * rng.standard_normal(N)
    hl = bn * (1 + 0.0001 * rng.standard_normal(N))
    bn[-30:] *= 0.9
    hl[-30:] = hl[-31]
    frame = lambda a: pd.DataFrame({"X": a}, index=idx)  # noqa: E731
    return _Ctx({"hyperliquid": (frame(hl), frame(hl_vol)), "binanceusdm": (frame(bn), frame(np.full(N, 100.0)))})


def test_stale_no_trade_bars_do_not_fire():
    vol = np.full(N, 50.0)
    vol[-30:] = 0.0                                       # no trades: the close repeats the last price
    assert BasisDivergence(CFG).scan(_ctx(vol)) == []


def test_a_traded_dislocation_still_fires():
    hits = BasisDivergence(CFG).scan(_ctx(np.full(N, 50.0)))  # same prices, but HL really traded there
    assert [h.symbol for h in hits] == ["X"] and hits[0].metrics["basis_bps"] > 1000
