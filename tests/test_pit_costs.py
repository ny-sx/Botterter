"""Point-in-time slippage (2026-12-09): a thin coin is charged its tier at the time, not today's spread."""
import numpy as np
import pandas as pd

from botterter.backtest.engine import CostModel, run_backtest
from botterter.backtest.gate import scaled_costs, tier_frame_bps

TIERS = [[50_000_000, 1], [10_000_000, 3], [2_000_000, 4], [0, 8]]


class _MD:
    venue = "hyperliquid"
    tf_ms = 3_600_000

    def __init__(self, close, volume):
        self._b = {"close": close, "volume": volume}

    def bars(self, venue=None):
        return self._b


def _panel(days=20):
    idx = pd.date_range("2026-01-01", periods=24 * days, freq="h", tz="UTC")
    close = pd.DataFrame({"NEW": 1.0, "BIG": 100.0}, index=idx)
    vol = pd.DataFrame({"NEW": 0.0, "BIG": 100_000.0}, index=idx)      # BIG: $10M per hour = $240M/day
    vol.loc[idx[: 24 * 10], "NEW"] = 1_000.0                             # NEW: $24k/day for 10 days ...
    vol.loc[idx[24 * 10:], "NEW"] = 3_000_000.0                          # ... then $72M/day
    close.loc[idx[:24], "NEW"] = np.nan                                  # listed on day 2
    return close, vol


def test_tier_frame_follows_trailing_volume():
    close, vol = _panel()
    f = tier_frame_bps(_MD(close, vol), TIERS)
    assert f["NEW"].iloc[:24].isna().all()                  # not listed yet
    assert f["NEW"].iloc[24 * 5] == 8                       # thin: worst tier
    assert f["NEW"].iloc[-1] == 1                           # liquid later: best tier
    assert (f["BIG"].iloc[24:] == 1).all()


def test_engine_charges_point_in_time_cost_and_falls_back():
    close, vol = _panel()
    close = close.fillna(1.0)
    w = pd.DataFrame(0.0, index=close.index, columns=close.columns)
    w.iloc[::2] = 0.5                                        # trade every bar
    static = CostModel(fee_bps=0.0, slippage_bps=5.0, slippage_by_symbol={"NEW": 1.0, "BIG": 1.0},
                       delay_bars=0, include_funding=False)
    frame = pd.DataFrame(np.nan, index=close.index, columns=close.columns)
    frame.loc[close.index[: 24 * 10], "NEW"] = 8.0
    pit = CostModel(**{**static.__dict__, "slippage_frame": frame})
    a = run_backtest(w, close, static).costs
    b = run_backtest(w, close, pit).costs
    early, late = close.index[: 24 * 10], close.index[24 * 10:]
    assert b[early].sum() > a[early].sum() * 3              # NEW charged 8 bps instead of 1 while thin
    assert np.allclose(b[late], a[late])                     # NaN -> static per-symbol cost


def test_scaled_costs_scales_the_frame():
    frame = pd.DataFrame({"X": [2.0, np.nan]})
    c = scaled_costs(CostModel(slippage_frame=frame), 2.0)
    assert c.slippage_frame["X"].iloc[0] == 4.0 and np.isnan(c.slippage_frame["X"].iloc[1])
