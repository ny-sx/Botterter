"""The words humans read about a verdict match the verdict (2026-12-23)."""
from __future__ import annotations

import asyncio
from types import SimpleNamespace

ERR = {"name": "s", "passed": False, "failed_checks": ["error: MemoryError: x"], "oos_return": float("nan"),
       "dsr": float("nan"), "ts": 1.0}


def test_a_reference_only_check_is_not_shown_as_passed():
    from botterter.backtest.report import check_mark

    assert check_mark(True, "reference only (FAIL): binance") == "参考"
    assert check_mark(True, "0.6 > 0.5") == "✅" and check_mark(False, "0.4 > 0.5") == "❌"


def test_a_revalidation_error_is_not_reported_as_a_lost_edge(tmp_path):
    from botterter.ops.eq_monitor import revalidation_text
    from botterter.ops.live_monitor import LiveMonitor

    text, failed = revalidation_text("s", ERR)
    assert not failed and "判定できていません" in text and "MemoryError" in text and "不合格" not in text
    text, failed = revalidation_text("s", {**ERR, "failed_checks": ["holdout"]})
    assert failed and "不合格" in text and "holdout" in text

    sent = []

    async def emit(kind, text, **kw):
        sent.append((kind, text))

    mon = LiveMonitor(SimpleNamespace(emit=emit), cfg=SimpleNamespace(), state_path=tmp_path / "m.json")
    asyncio.run(mon.report_revalidation("s", ERR))
    asyncio.run(mon.report_revalidation("s", {**ERR, "failed_checks": ["holdout"], "oos_return": -0.01, "dsr": 0.1}))
    asyncio.run(mon.report_revalidation("s", {**ERR, "passed": True, "failed_checks": [], "oos_return": 0.1, "dsr": 0.9}))
    assert [k for k, _ in sent] == ["alert", "review", "daily"]
    assert "不合格" not in sent[0][1] and "nan" not in sent[0][1]


def _promoted(tmp_path):
    from botterter.agent.research import RunRecord
    from botterter.pipeline.registry import Registry

    reg = Registry(tmp_path / "r.sqlite")
    reg.db.execute("insert into strategies (name, family, path, status, params_json, created, updated) "
                   "values ('s', 'other', 'strategies/s.py', 'paper', '{}', 1, 1)")
    s = {"name": "s", "path": "strategies/s.py", "from": None, "to": "paper", "report": None, "family": "other"}
    return reg, RunRecord(run_id="R", started=1.8e9, finished=1.8e9 + 60, strategies=[s]), s


def test_a_revalidation_error_is_tried_again_and_a_second_pass_counts(tmp_path):
    from botterter.agent.research import _revalidate_promotion

    reg, rec, s = _promoted(tmp_path)
    calls = []

    def flaky(name, path):
        calls.append(name)
        if len(calls) == 1:
            raise MemoryError("x")
        return {"name": name, "passed": True, "failed_checks": []}

    _revalidate_promotion(reg, rec, s, flaky)
    assert len(calls) == 2 and reg.get("s")["status"] == "paper" and s["to"] == "paper" and not rec.warnings


def test_two_revalidation_errors_leave_it_not_judged_and_not_trading(tmp_path):
    from botterter.agent.report import write_daily_report
    from botterter.agent.research import _revalidate_promotion

    reg, rec, s = _promoted(tmp_path)
    calls = []

    def boom(name, path):
        calls.append(name)
        raise MemoryError("x")

    _revalidate_promotion(reg, rec, s, boom)
    assert len(calls) == 2 and reg.get("s")["status"] == "rejected" and reg.not_judged("s")
    for domain in ("hl", "eq"):
        text = write_daily_report(rec, tmp_path / domain, domain=domain).read_text(encoding="utf-8")
        assert "再検証がエラーで未判定（要再実行）" in text and "s=エラー（未判定）" in text and "s=FAIL" not in text
    assert "再検証が2回ともエラーで未判定です" in text


def test_a_judged_revalidation_failure_is_still_a_rejection_without_a_retry(tmp_path):
    from botterter.agent.research import _revalidate_promotion

    reg, rec, s = _promoted(tmp_path)
    calls = []

    def fail(name, path):
        calls.append(name)
        return {"name": name, "passed": False, "failed_checks": ["holdout"]}

    _revalidate_promotion(reg, rec, s, fail)
    assert len(calls) == 1 and reg.get("s")["status"] == "rejected" and not reg.not_judged("s")
    assert "FAILED re-validation" in rec.warnings[0]
