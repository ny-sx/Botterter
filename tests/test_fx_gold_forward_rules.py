"""The forward demo's rules of 2026-12-25 (human decisions after the overall review of the lane): no early removal
while slots are free, t >= 1.5 for the trades no research run saw, a look every 10 business days instead of every
morning, days and closes of their own for slow passes, and at most 3 modules on the real account. Since 2026-12-28 (human
decision) a version may stay 364 days, with rarer looks after the days that were the limit before."""
from __future__ import annotations

import json
from datetime import date, timedelta
from types import SimpleNamespace

import pandas as pd
import pytest

from botterter.fx.gold import forward as FW
from botterter.fx.gold import live as L
from botterter.fx.gold.registry import GoldRegistry
from botterter.fx.gold.settings import _DEFAULTS, load_gold_settings
from botterter.ops import gold_panel as P
from botterter.ops.gold_watch import GoldWatch
from gold_helpers import gold_cfg, make_root
from test_fx_gold_forward_slots import _event, _press, _status
from test_fx_gold_lane import FakeBridge, _AcctBridge, _enter, _forward_data, _fwd_cfg, _passed, _srv_s

START = date(2026, 9, 1)                 # a Tuesday; _forward_data trades from the day after
G = {"forward": _DEFAULTS["forward"]}
OK = {"removed": False, "status": "forward", "gate_dd_r": -10.0, "dd_r": -3.0, "e_short": 1.0, "days": 20, "closes": 90,
      "cost_ratio": 1.0, "r": 4.0, "calendar_days": 28, "live_closes": 90, "live_r": 4.0, "unseen_t": 1.6,
      "need_t": 1.5}


@pytest.fixture
def root(tmp_path):
    return make_root(tmp_path)


def _state_row(root) -> dict:
    return json.loads(FW.forward_state_path(root).read_text(encoding="utf-8"))["rows"][0]


# ---------------------------------------------------------------- one look every 10 business days
def test_a_version_is_judged_when_its_days_are_there_and_then_every_ten():
    fw = G["forward"]
    assert [FW.look_due({**OK, "days": d}, fw) for d in (19, 20, 29, 30, 41)] == [None, 20, 20, 30, 40]
    assert [FW.look_due({**OK, "days": d, "look_day": 20}, fw) for d in (20, 29, 30, 33, 41)] == \
        [None, None, 30, 30, 40]
    assert FW.look_due({**OK, "unseen_t": None}, fw) is None                     # not graded yet: the look waits
    assert FW.decide(OK, G)[0] == "alarm"
    assert FW.decide({**OK, "days": 25, "look_day": 20}, G) == (None, "")        # good, but between two looks
    assert FW.decide({**OK, "days": 33, "look_day": 20}, G)[0] == "alarm"        # the PC was off on day 30: made up for
    assert FW.decide({**OK, "tier": "strong", "days": 20, "look_day": 10}, G)[0] == "alarm"     # strong: from day 10


OLD_MAX_DAYS = {False: 120, True: 180}                        # calendar days, until 2026-12-28


def _old_look_due(row: dict, fw: dict) -> int | None:
    """look_due as it was until 2026-12-28."""
    need, every, last, days = FW.tier_needs(row["tier"], fw)[0], fw["look_every_days"], row.get("look_day"), row["days"]
    due_from = need if last is None or last < need else last + every - (last - need) % every
    return None if days < due_from or row["unseen_t"] is None else days - (days - need) % every


@pytest.mark.parametrize("slow, end", [(False, 86), (True, 130)])
def test_the_looks_before_the_old_limits_are_the_old_ones(slow, end):
    """The 12 versions on the demo on 2026-12-28: nothing changes for them before the day the old rule removed them. For
    every tier and every last look, also missed ones."""
    fw, n = FW.rules_for(slow, G["forward"]), 0
    for first in (date(2026, 12, 21) + timedelta(days=k) for k in range(365)):     # `end` covers every day of entry
        assert len(FW.weekdays(first, first + timedelta(days=OLD_MAX_DAYS[slow]))) <= end
    for tier in (*FW.TIERS, None):
        for days in range(end + 1):
            for last in (None, *range(1, days + 1)):
                row = {"tier": tier, "days": days, "look_day": last, "unseen_t": 1.0}
                assert FW.look_due(row, fw) == _old_look_due(row, fw), row
                n += FW.look_due(row, fw) is not None
    assert n > 1000


def _looks(tier: str | None, slow: bool, until: int = 260, off: range = range(0)) -> list[int]:
    """The days on which a version is judged when it is evaluated every business day, but not on those of `off`."""
    fw, row, seen = FW.rules_for(slow, G["forward"]), {"tier": tier, "unseen_t": 0.0}, []
    for day in (d for d in range(1, until + 1) if d not in off):
        due = FW.look_due({**row, "days": day}, fw)
        if due is not None:
            row["look_day"] = due
            seen.append(day)
    return seen


@pytest.mark.parametrize("tier, slow, first", [
    ("strong", False, 10), ("standard", False, 20), (None, False, 20), ("weak", False, 40),
    ("strong", True, 20), ("standard", True, 40), ("weak", True, 60)])
def test_after_the_old_limit_a_look_comes_every_20_days(tier, slow, first):
    turn = 130 if slow else 80
    want = [*range(first, turn + 1, 10), *range(turn + 20, 261, 20)]
    assert _looks(tier, slow) == want
    fw = FW.rules_for(slow, G["forward"])
    assert [FW.next_look(d, tier, fw) for d in [None, *want[:-1]]] == want       # what the app and the post say


def test_a_missed_late_look_is_made_up_for_and_moves_no_other():
    assert _looks("weak", False, 145, off=range(98, 104)) == [40, 50, 60, 70, 80, 104, 120, 140]
    assert _looks("weak", False, 145, off=range(75, 91)) == [40, 50, 60, 70, 91, 100, 120, 140]     # over the turn
    fw = G["forward"]
    assert FW.look_due({**OK, "days": 100, "look_day": 80, "unseen_t": None}, fw) is None
    for tier in FW.TIERS:                                    # a change of the tier: neither an extra look nor a longer wait
        assert FW.look_due({**OK, "tier": tier, "days": 119, "look_day": 100}, fw) is None
        assert FW.look_due({**OK, "tier": tier, "days": 120, "look_day": 100}, fw) == 120
    late = {**OK, "days": 100, "calendar_days": 140, "look_day": 80}
    assert FW.decide(late, G)[0] == "alarm" and FW.decide({**late, "days": 90}, G) == (None, "")


def test_a_version_leaves_after_364_days_and_is_judged_on_the_last_one():
    late = {**OK, "days": 260, "look_day": 240, "calendar_days": 364}
    assert FW.decide(late, G)[0] == "alarm"                                         # the look comes before the removal
    for slow in (False, True):
        row = {**late, "slow": slow, "look_day": 250 if slow else 240, "unseen_t": 0.4}
        assert FW.decide({**row, "calendar_days": 363}, G) == (None, "")
        ev, why = FW.decide(row, G)
        assert ev == "removed" and why.startswith("364 日たっても本番候補になりませんでした")


def test_the_daily_evaluation_keeps_the_looks(tmp_path, root, monkeypatch):
    cfg, g = _fwd_cfg(tmp_path, root)
    m = _passed(root, summary={"unseen": {"n": 60, "r": 0.0}})
    magic = _enter(root, m, _srv_s(START, 6) - 3 * 3600)

    def evaluate(days: int, r_mean: float) -> dict:
        """On the morning when `days` business days are complete (the first is the day it entered)."""
        deals, trades = _forward_data(START, days - 1, magic, r_mean, seed=1)
        monkeypatch.setattr(FW, "host_trades", lambda g: trades)
        end = pd.bdate_range(START, periods=days + 1)[-1].date()
        FW.evaluate_forward(cfg, g, root, bridge=FakeBridge(deals), now_s=_srv_s(end, 1))
        row = _state_row(root)
        assert row["days"] == days
        return row

    assert evaluate(19, 1.0)["look_day"] is None and _status(root, m) == ["forward"]
    assert evaluate(20, 0.1)["look_day"] == 20 and _status(root, m) == ["forward"]     # the first look: t < 1.5
    row = evaluate(25, 1.0)
    assert row["unseen_t"] > 1.5 and row["look_day"] == 20 and _status(root, m) == ["forward"]
    text = FW.forward_status_text(cfg, g, root, bridge=_AcctBridge([]), now_s=_srv_s(date(2026, 10, 6), 1))
    assert "次の判定は 5 営業日後・決済" in text
    assert evaluate(31, 1.0)["look_day"] == 30 and _status(root, m) == ["candidate"]   # day 30 was missed


def test_the_status_post_says_when_a_version_is_judged_first(tmp_path, root):
    cfg, g = _fwd_cfg(tmp_path, root)
    m = _passed(root)
    _enter(root, m, _srv_s(START, 6))

    def text(day: date) -> str:
        return FW.forward_status_text(cfg, g, root, bridge=_AcctBridge([]), now_s=_srv_s(day, 1))
    assert "最初の判定まで 7/20 営業日・決済 0/30 回" in text(date(2026, 9, 10))
    assert "次の判定は明朝・決済 0/30 回" in text(date(2026, 9, 29))               # 20 days, not judged yet


# ---------------------------------------------------------------- the host is full
@pytest.mark.parametrize("slots, status", [(1, "removed"), (2, "forward")])
def test_a_losing_version_stays_while_slots_are_free(tmp_path, root, monkeypatch, slots, status):
    cfg, g = _fwd_cfg(tmp_path, root)
    g["forward"]["max_modules"] = slots
    m = _passed(root)
    magic = _enter(root, m, _srv_s(START, 6) - 3 * 3600)
    deals, trades = _forward_data(START, 25, magic, -0.05, seed=2)
    trades["r"] -= trades["r"].mean() + 0.02                                       # a small loss, no large drawdown
    monkeypatch.setattr(FW, "host_trades", lambda g: trades)
    out = FW.evaluate_forward(cfg, g, root, bridge=FakeBridge(deals), now_s=_srv_s(START + timedelta(days=35)))
    row = _state_row(root)
    assert row["r"] < 0 and row["dd_r"] > -10 and row["days"] >= 20 and _status(root, m) == [status], out


# ---------------------------------------------------------------- slow passes
def test_a_slow_pass_has_days_and_closes_of_its_own():
    slow = FW.rules_for(True, G["forward"])
    assert [FW.tier_needs(t, slow) for t in FW.TIERS] == [(20, 8), (40, 12), (60, 18)]
    assert [FW.tier_needs(t, FW.rules_for(False, G["forward"])) for t in FW.TIERS] == [(10, 20), (20, 30), (40, 60)]
    row = {**OK, "slow": True, "days": 40, "closes": 12, "live_closes": 12, "calendar_days": 56}
    ev, why = FW.decide(row, G)
    assert ev == "alarm" and why.startswith("標準・取引が少ない戦略: 40 営業日・決済 12 回")
    assert FW.decide({**row, "slow": False}, G) == (None, "")                      # 30 closes for the others
    assert FW.decide({**row, "closes": 11}, G) == FW.decide({**row, "days": 39}, G) == (None, "")
    weak = {**row, "tier": "weak", "days": 60, "closes": 18, "live_closes": 18}
    assert FW.decide(weak, G)[0] == "alarm" and FW.decide({**weak, "days": 59}, G) == (None, "")


def test_a_slow_pass_is_never_removed_early():
    row = {**OK, "slow": True, "days": 85, "closes": 5, "live_closes": 5, "r": -2.0, "live_r": -2.0, "unseen_t": 0.4}
    for days in (120, 180, 363):                                                    # 120 and 180: the limits until 2026-12-28
        assert FW.decide({**row, "calendar_days": days}, G, full=True) == (None, "")
        assert FW.decide({**row, "slow": False, "calendar_days": days}, G) == (None, "")
        assert FW.decide({**row, "slow": False, "calendar_days": days}, G, full=True)[0] == "removed"
    assert FW.decide({**row, "calendar_days": 364}, G)[0] == "removed"
    assert FW.decide({**row, "dd_r": -21.0}, G)[0] == "removed"                    # a large drawdown counts for all


def test_the_gate_says_which_pass_is_slow(tmp_path, root, monkeypatch):
    cfg, g = _fwd_cfg(tmp_path, root)
    weak = {"oos_r": -1.0, "oos_net": -1.0, "dsr": 0.1}
    ms = [_passed(root, n, summary=s) for n, s in (("gold_slow_aa", {"slow": True, **weak}),
                                                   ("gold_quick_bb", {"slow": False}), ("gold_before_cc", None))]
    for m in ms:
        _enter(root, m, _srv_s(START, 6))
    monkeypatch.setattr(FW, "host_trades", lambda g: pd.DataFrame())
    now = _srv_s(date(2026, 9, 10), 1)
    FW.evaluate_forward(cfg, g, root, bridge=FakeBridge([]), now_s=now)
    rows = json.loads(FW.forward_state_path(root).read_text(encoding="utf-8"))["rows"]
    assert [r["slow"] for r in rows] == [True, False, False]                       # passes from before have no mark
    report = (root / "reports" / "fx_gold" / "forward.md").read_text(encoding="utf-8")
    assert "| 弱い合格・取引が少ない戦略 |" in report and report.count("・取引が少ない戦略 |") == 1
    text = FW.forward_status_text(cfg, g, root, bridge=_AcctBridge([]), now_s=now)
    assert "`gold_slow_aa`（取引が少ない戦略）：" in text and "最初の判定まで 7/60 営業日・決済 0/18 回" in text
    for x in (report, text):                                                       # both say the same rules
        assert "- 営業日と決済の回数: 強い合格 10 日・20 回、標準 20 日・30 回、弱い合格 40 日・60 回\n" in x
        assert "15〜49 回）: 強い合格 20 日・8 回、標準 40 日・12 回、弱い合格 60 日・18 回\n" in x
        assert "強さ t が 1.5 以上" in x and "その後 10 営業日ごと" in x
        assert "85 営業日（取引が少ない戦略は 130 営業日）を過ぎたら 20 営業日ごと\n" in x
        assert "- 364 日たっても候補にならない\n" in x and "枠が満員の間だけ: 20 営業日" in x


# ---------------------------------------------------------------- at most 3 modules on the real account
def _four(tmp_path, root, monkeypatch):
    cfg, g = _fwd_cfg(tmp_path, root)
    ms = [_passed(root, f"gold_live_{x}{x}") for x in "abcd"]
    for m in ms:
        _enter(root, m, _srv_s(START, 0))
        _event(root, m, "alarm")
    monkeypatch.setattr(FW, "host_trades", lambda g, prefix="fwd-": pd.DataFrame())
    return cfg, g, ms


def test_a_fourth_module_is_not_promoted(tmp_path, root, monkeypatch):
    cfg, g, ms = _four(tmp_path, root, monkeypatch)
    assert g["live"]["max_modules"] == 3
    for m in ms[:3]:
        assert "✅" in _press(root, monkeypatch, g, "goldcand", m)
    _event(root, ms[0], "live_entered")                                            # live and approved ones count
    text = _press(root, monkeypatch, g, "goldcand", ms[3])
    assert "昇格していません" in text and "3 本まで" in text and "先に 1 本を本番から外して" in text
    assert all(f"`{m.name}`" in text for m in ms)
    assert _status(root, *ms) == ["live", "approved", "approved", "candidate"]
    assert L.retire_by_human(ms[0].name, ms[0].version, 42, "x", root) == "retired"
    assert "✅" in _press(root, monkeypatch, g, "goldcand", ms[3]) and _status(root, ms[3]) == ["approved"]


def test_a_full_live_account_does_not_stop_a_pass_over(tmp_path, root, monkeypatch):
    cfg, g, ms = _four(tmp_path, root, monkeypatch)
    g["live"]["max_modules"] = 1
    assert "✅" in _press(root, monkeypatch, g, "goldcand", ms[0])
    with pytest.raises(P.GoldRefused, match="1 本まで"):
        with monkeypatch.context() as mp:
            mp.setattr("botterter.fx.gold.settings.PROJECT_ROOT", root)
            P.decide(g, f"{ms[1].name}@{ms[1].version}", True, "discord:42", root)
    assert "⏭" in _press(root, monkeypatch, g, "goldskip", ms[1]) and _status(root, ms[1]) == ["declined"]


def test_the_question_says_how_many_may_be_live(tmp_path, root, monkeypatch):
    cfg, g, ms = _four(tmp_path, root, monkeypatch)
    w = GoldWatch(SimpleNamespace(), None, root=root)
    w._gold_settings = lambda: g
    assert "本番は今 0 本です（上限 3 本）。1 本にすると" in w._live_fit_text(ms[3].name, ms[3].version)
    with GoldRegistry(root=root) as reg:
        for m in ms[:3]:
            reg.approve(m.name, m.version, "approve", 42, m.sha256)
    text = w._live_fit_text(ms[3].name, ms[3].version)
    assert "上限の 3 本に達しています" in text and "先に 1 本を本番から外して" in text and "回ほど起きる" not in text


# ---------------------------------------------------------------- settings
def test_the_slow_block_keeps_what_the_config_does_not_say(tmp_path, root):
    cfg, _ = gold_cfg(tmp_path, root)
    cfg["gold"]["forward"] = {**cfg["gold"]["forward"], "slow": {"min_trades": 10}}
    slow = load_gold_settings(cfg, root)["forward"]["slow"]
    assert slow == {**_DEFAULTS["forward"]["slow"], "min_trades": 10}
    for bad, match in (({"min_closes": 9}, "gold.forward.slow: unknown keys"), ({"min_days": 0}, "forward.slow"),
                       ({"early_remove_days": -1}, "early_remove_days"), ([1], "gold.forward.slow must be a mapping")):
        cfg["gold"]["forward"]["slow"] = bad
        with pytest.raises(ValueError, match=match):
            load_gold_settings(cfg, root)


@pytest.mark.parametrize("bad, match", [
    ({"late_look_every_days": 5}, "late_look_every_days"), ({"late_look_every_days": 0}, "late_look_every_days"),
    ({"late_from_days": 8}, "gold.forward.late_from_days"), ({"weak_min_days": 90}, "gold.forward.late_from_days"),
    ({"slow": {"late_from_days": 59}}, "gold.forward.slow.late_from_days"), ({"max_days": 0}, "gold.forward.max_days"),
    ({"slow": {"max_days": 0}}, "gold.forward.slow"), ({"late_looks": 20}, "unknown keys")])
def test_the_late_looks_are_checked(tmp_path, root, bad, match):
    with pytest.raises(ValueError, match=match):
        gold_cfg(tmp_path, root, gold={"forward": bad})


def test_the_limits_of_the_forward_are_those_the_human_chose():
    fw = load_gold_settings()["forward"]
    assert [(f["max_days"], f["late_from_days"], f["late_look_every_days"]) for f in (fw, FW.rules_for(True, fw))] == \
        [(364, 85, 20), (364, 130, 20)]


@pytest.mark.parametrize("section, key", [("forward", "look_every_days"), ("live", "max_modules")])
def test_the_new_counts_must_be_positive(tmp_path, root, section, key):
    with pytest.raises(ValueError, match=key):
        gold_cfg(tmp_path, root, gold={section: {key: 0}})
