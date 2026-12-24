"""Forward trades that a human had closed do not count in the forward record (human request 2026-12-24): only positions
that the kill switch closed, never one that the module or its stop closed, and the money stays in the balance."""
from __future__ import annotations

import asyncio
from datetime import date
from types import SimpleNamespace

import pytest

from botterter.fx.gold import cli
from botterter.fx.gold import forward as FW
from botterter.fx.gold.excluded import exclude, excluded_positions
from botterter.fx.gold.gate import GoldRefused
from botterter.fx.gold.registry import GoldRegistry
from botterter.fx.gold.settings import paths
from gold_helpers import make_root
from test_fx_gold_lane import _AcctBridge, _enter, _forward_data, _fwd_cfg, _passed, _srv_s

START = date(2026, 9, 1)
LAST = 1014                              # _forward_data: 5 days x 3 trades, here with the position ids 1000 .. 1014


@pytest.fixture
def root(tmp_path):
    return make_root(tmp_path)


def _book(tmp_path, root, monkeypatch) -> tuple:
    """One forward version with 15 closed trades; the kill switch closed the last one, the module the others."""
    cfg, g = _fwd_cfg(tmp_path, root)
    m = _passed(root)
    magic = _enter(root, m, _srv_s(START, 6) - 3 * 3600)
    deals, log = _forward_data(START, 5, magic, 0.5)
    for i, d in enumerate(deals):
        d["position_id"] = 1000 + i // 2
    log = log.assign(position_id=range(1000, 1015), module=m.name, version=m.version, close_reason="sl")
    log.loc[log.index[-1], "close_reason"] = "kill"
    monkeypatch.setattr(FW, "host_trades", lambda g: log)
    return cfg, g, m, deals, log


def _row(root, g, deals, log) -> dict:
    with GoldRegistry(root=root) as reg:
        return FW.evaluate_versions(reg, FW.deals_frame(deals), log, g, date(2026, 9, 30))[0]


def _events(root) -> list[str]:
    with GoldRegistry(root=root) as reg:
        return [e["event"] for e in reg.forward_events()]


def test_only_a_trade_that_a_human_closed_can_be_left_out(tmp_path, root, monkeypatch):
    _, g, m, _, _ = _book(tmp_path, root, monkeypatch)
    for spec, why in (("x", "is needed"), ("77", "0 closed trades"), ("1003", "closed by `sl`"),
                      (f"{LAST},1003", "closed by `sl`")):              # all of them or none
        with pytest.raises(GoldRefused, match=why):
            exclude(spec, g, root)
    lock = paths(root).research_lock
    lock.write_text("run", encoding="utf-8")
    with pytest.raises(GoldRefused, match="research run"):
        exclude(str(LAST), g, root)
    lock.unlink()
    assert _events(root) == ["entered"]
    assert "no longer counts" in exclude(str(LAST), g, root)
    with pytest.raises(GoldRefused, match="already"):
        exclude(str(LAST), g, root)
    with GoldRegistry(root=root) as reg:
        assert list(excluded_positions(reg)) == [LAST] and reg.status(m.name, m.version) == "forward"


def test_the_trade_leaves_the_record_and_its_money_stays_in_the_balance(tmp_path, root, monkeypatch):
    _, g, _, deals, log = _book(tmp_path, root, monkeypatch)
    seen, real = [], FW._start_balances
    monkeypatch.setattr(FW, "_start_balances", lambda daily, *a: seen.append(float(daily.sum())) or real(daily, *a))
    before = _row(root, g, deals, log)
    exclude(str(LAST), g, root)
    after = _row(root, g, deals, log)
    last = log.iloc[-1]
    assert (before["closes"], after["closes"], before["excluded"], after["excluded"]) == (15, 14, 0, 1)
    assert after["r"] == pytest.approx(before["r"] - last["r"]) and after["log_trades"] == before["log_trades"] - 1
    assert after["net"] == pytest.approx(before["net"] - last["net"])
    assert seen[0] == seen[1] == pytest.approx(log["net"].sum())        # the account really lost or won it


def test_the_posts_say_what_was_left_out(tmp_path, root, monkeypatch):
    cfg, g, m, deals, log = _book(tmp_path, root, monkeypatch)
    now = max(d["time"] for d in deals) + 3600

    def text() -> str:
        return FW.forward_status_text(cfg, g, root, bridge=_AcctBridge(deals), now_s=now)

    assert "決済 15 回" in text() and "強制決済" not in text()
    exclude(str(LAST), g, root)
    hand = f"、ほかに強制決済 1 回（集計外、{log.iloc[-1]['net']:+,.0f} 円）。最初の判定まで"
    assert "決済 14 回" in text() and "決済 15 回" not in text() and hand in text()
    report = FW.write_forward_report([_row(root, g, deals, log)], g, root).read_text(encoding="utf-8")
    assert f"（`fx gold exclude`）: {m.name} 1 回" in report


def test_the_command_is_for_the_operating_pc_and_the_bot_stays_quiet(tmp_path, root, monkeypatch):
    from botterter.ops import gold_watch

    _, g, _, _, _ = _book(tmp_path, root, monkeypatch)
    assert "exclude" in cli.ACTIONS and "exclude" in cli.OPERATING_ONLY     # not for research sessions
    events: asyncio.Queue = asyncio.Queue()
    w = gold_watch.GoldWatch(SimpleNamespace(), events, root=root)
    exclude(str(LAST), g, root)
    asyncio.run(w.check_forward())
    assert events.empty()
