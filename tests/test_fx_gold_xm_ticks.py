"""XM's own GOLD real ticks are kept on this PC (human decision 2026-12-20): XM's server holds only ~5 months."""
from __future__ import annotations

import os
import time
from datetime import date

import pytest

from gold_helpers import FakeLauncher, gold_cfg, make_root

from botterter.fx.gold import xm_ticks as X
from botterter.fx.gold.registry import GoldRegistry
from botterter.fx.gold import tester as T

NOW = time.mktime((2026, 12, 20, 12, 0, 0, 0, 0, -1))


@pytest.fixture
def root(tmp_path):
    return make_root(tmp_path)


def _setup(tmp_path, root):
    cfg, g = gold_cfg(tmp_path, root, gold={"symbol": "GOLD#", "history": {"xm_real_from": "2026-07-13"}})
    src = tmp_path / "MT5" / "Bases" / "XMTrading-MT5 3" / "ticks" / "GOLD#"
    src.mkdir(parents=True)
    return cfg, g, src


def _tkc(d, name, size, age_s):
    p = d / name
    p.write_bytes(b"t" * size)
    os.utime(p, (NOW - age_s, NOW - age_s))
    return p


def test_settled_months_are_copied_with_hashes_and_never_shrunk_or_deleted(tmp_path, root):
    cfg, g, src = _setup(tmp_path, root)
    _tkc(src, "202607.tkc", 100, 86400)
    _tkc(src, "202612.tkc", 50, 60)                       # still being written by the terminal
    msg = X.backup(g, root, now=NOW)
    dst = X.backup_dir(root)
    assert "copied 202607.tkc" in msg and not (dst / "202612.tkc").exists()
    assert X.read_sums(dst)["202607.tkc"] == X._sha(dst / "202607.tkc")
    _tkc(src, "202607.tkc", 40, 86400)                    # the terminal's copy shrank: the backup stays
    assert "copied" not in X.backup(g, root, now=NOW) and (dst / "202607.tkc").stat().st_size == 100
    (src / "202607.tkc").unlink()                         # XM dropped the month: the backup stays
    assert "1 month(s) (202607 .. 202607)" in X.backup(g, root, now=NOW)
    _tkc(src, "202612.tkc", 50, 3600)
    assert "copied 202612.tkc" in X.backup(g, root, now=NOW)


def test_a_growing_current_month_is_copied_again_at_most_weekly(tmp_path, root):
    cfg, g, src = _setup(tmp_path, root)
    _tkc(src, "202612.tkc", 50, 3600)
    X.backup(g, root, now=NOW)
    dst = X.backup_dir(root) / "202612.tkc"
    os.utime(dst, (NOW - 86400, NOW - 86400))
    _tkc(src, "202612.tkc", 80, 3600)
    assert "copied" not in X.backup(g, root, now=NOW)
    os.utime(dst, (NOW - 8 * 86400, NOW - 8 * 86400))
    assert "copied 202612.tkc" in X.backup(g, root, now=NOW) and dst.stat().st_size == 80
    _tkc(src, "202611.tkc", 60, 3600)                     # a past month that grew is copied at once
    X.backup(g, root, now=NOW)
    _tkc(src, "202611.tkc", 90, 3600)
    assert "copied 202611.tkc" in X.backup(g, root, now=NOW)


def test_the_previous_month_is_fetched_once_a_day_when_neither_place_has_it(tmp_path, root):
    cfg, g, src = _setup(tmp_path, root)
    assert X.month_to_fetch(g, root, date(2026, 12, 20)) == (date(2026, 11, 1), date(2026, 11, 30))
    assert X.month_to_fetch(g, root, date(2026, 7, 20)) is None          # before XM's first real tick
    _tkc(src, "202611.tkc", 10, 3600)
    assert X.month_to_fetch(g, root, date(2026, 12, 20)) is None
    (src / "202611.tkc").unlink()
    fl = FakeLauncher(root, tmp_path / "common")
    out = X.worker_step(cfg, g, root, launcher=fl, today=date(2026, 12, 20), now=NOW)
    assert out[0].startswith("fetched 2026-11 through probe") and fl.symbols[-1] == "GOLD#"
    with GoldRegistry(root=root) as reg:
        assert len(reg.runs(kind="probe")) == 1
    out = X.worker_step(cfg, g, root, launcher=fl, today=date(2026, 12, 20), now=NOW + 3600)
    assert len(out) == 1 and out[0].startswith("XM GOLD# ticks kept")      # tried today already


def test_a_busy_tester_does_not_count_as_a_try(tmp_path, root, monkeypatch):
    cfg, g, src = _setup(tmp_path, root)

    def busy(*a, **kw):
        raise T.TesterBusy("the tester terminal is open")
    monkeypatch.setattr(X, "fetch_month", busy)
    out = X.worker_step(cfg, g, root, today=date(2026, 12, 20), now=NOW)
    assert "fetch waits" in out[0]
    out = X.worker_step(cfg, g, root, today=date(2026, 12, 20), now=NOW + 900)
    assert "fetch waits" in out[0]
