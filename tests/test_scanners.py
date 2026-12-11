import math

import numpy as np
import pandas as pd

from botterter.scanners.base import Candidate, robust_z
from botterter.scanners.funding_oi import FundingDivergence
from botterter.scanners.runner import ALL_SCANNERS
from botterter.scanners.store import CandidateStore


def test_robust_z_ignores_outliers():
    hist = np.r_[np.zeros(100), 1000.0]          # one huge outlier must not mask a real anomaly
    assert robust_z(5.0, hist + np.random.default_rng(0).normal(0, 1, 101)) > 3
    assert math.isnan(robust_z(1.0, [1, 2, 3]))  # too little history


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
    assert len(names) == len(set(names)) == 10
