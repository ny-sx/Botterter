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
