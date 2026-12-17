import math

import numpy as np
import pandas as pd
import pytest

from botterter.scanners.base import Candidate, noise_floor, robust_z
from botterter.scanners.funding_oi import FundingDivergence
from botterter.scanners.runner import ALL_SCANNERS
from botterter.scanners.store import CandidateStore


def test_robust_z_ignores_outliers():
    hist = np.r_[np.zeros(100), 1000.0]          # one huge outlier must not mask a real anomaly
    assert robust_z(5.0, hist + np.random.default_rng(0).normal(0, 1, 101)) > 3
    assert math.isnan(robust_z(1.0, [1, 2, 3]))  # too little history


def test_robust_z_pinned_history_is_not_infinite():
    """HL funding pinned at its baseline: MAD = 0 and the std is float noise (~1e-18), which gave z = -3.2e18."""
    base = 0.0000125 * 24 * 365                   # 10.95 % APR, the hourly baseline in APR terms
    hist = pd.Series(np.full(168, 0.0000125)) * 24 * 365
    hist.iloc[::7] += 1e-17                       # float rounding residue, as r_h * APR leaves it
    assert math.isnan(robust_z(-0.5, hist))       # no variation to judge against
    assert math.isnan(robust_z(-0.5, np.full(50, base)))
    # mostly pinned but with real variation: MAD = 0 -> mean absolute deviation, finite and sane
    h2 = np.full(100, base)
    h2[:20] = base + np.linspace(-0.2, 0.2, 20)
    z = robust_z(base + 1.0, h2)
    assert np.isfinite(z) and 10 < z < 1e4
    # the floor wallet_markout uses on its markout sd: noise for identical markouts, a real spread passes
    assert 1e-18 <= noise_floor(12.5) and 0.01 > noise_floor(12.5)
    assert noise_floor(0.0) == 0.0 and noise_floor(float("nan")) == 0.0
    # ordinary history: unchanged MAD formula
    h3 = np.random.default_rng(1).normal(0, 1, 200)
    med = np.median(h3)
    assert robust_z(4.0, h3) == pytest.approx((4.0 - med) / (np.median(np.abs(h3 - med)) * 1.4826))


def test_store_cooldown_and_rescore(tmp_path):
    st = CandidateStore(tmp_path / "c.sqlite")
    c1 = Candidate("s", "f", "BTC", 3.0, "first", ts=1000.0)
    assert len(st.add([c1], cooldown_hours=6, rescore_ratio=1.5)) == 1
    weaker = Candidate("s", "f", "BTC", 4.0, "again", ts=1000.0 + 3600)
    assert st.add([weaker], 6, 1.5) == []        # in cooldown, not 1.5x stronger
    stronger = Candidate("s", "f", "BTC", 5.0, "much stronger", ts=1000.0 + 7200)
    assert len(st.add([stronger], 6, 1.5)) == 1
    later = Candidate("s", "f", "BTC", 1.0, "after cooldown", ts=1000.0 + 7 * 3600 + 7200)
    assert len(st.add([later], 6, 1.5)) == 1
    md = st.write_digest(tmp_path / "latest.md").read_text(encoding="utf-8")
    assert "after cooldown" in md and "| s |" in md


def test_funding_spread_history_uses_rate_in_force():
    hl = pd.DataFrame({"symbol": "X", "ts": [h * 3_600_000 for h in range(1, 17)], "r_h": [0.0002] * 16})
    # CEX settles every 8h; its rate applies until the next settlement
    ref = pd.DataFrame({"symbol": "X", "ts": [0, 8 * 3_600_000, 16 * 3_600_000], "r_h": [0.0001, 0.0, 0.0001]})
    s = FundingDivergence._spread_hist(hl, ref, "X").to_numpy() / (24 * 365)
    assert np.allclose(s[:7], 0.0001)            # hours 1-7 use the hour-0 CEX rate
    assert np.allclose(s[7:15], 0.0002)          # hours 8-15 use the hour-8 rate (0)


def test_scanner_names_unique():
    names = [s.NAME for s in ALL_SCANNERS]
    assert len(names) == len(set(names)) == 13
