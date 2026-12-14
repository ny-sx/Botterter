"""Japanese Discord trade reports: environment, P&L and balance in every message (2026-12-15)."""
import asyncio

from botterter.ops import protected
from botterter.ops import report_text as R


def test_trade_report_layout():
    t = R.trade_report("testnet", "自動売買：注文 2/2件が約定", -1.234, "前回の売買から", 998.77, start=1000,
                       extra=["保有: 1銘柄"])
    lines = t.splitlines()
    assert lines[0].startswith("🧪 テストネット") and "自動売買" in lines[0]
    assert lines[1] == "損益: -$1.23（前回の売買から）"
    assert lines[2] == "残高: $998.77（開始時 $1,000 から -$1.23、-0.12%）"
    assert lines[3] == "保有: 1銘柄"
    assert R.trade_report("mainnet", "x", None, "", 5.0).splitlines()[:2] == ["💰 本番（実際のお金）｜x", "損益: —"]
    assert R.env_label("paper").startswith("📝 ペーパー")


def test_previous_balance_is_remembered_per_key(tmp_path, monkeypatch):
    monkeypatch.setattr(protected, "RUNTIME_DIR", tmp_path)
    assert R.previous_balance("paper:a", 100.0) is None
    assert R.previous_balance("paper:b", 50.0) is None
    assert R.previous_balance("paper:a", 101.5) == 100.0
    assert R.previous_balance("paper:a", 99.0) == 101.5


def test_event_close_message_is_japanese_with_balance(tmp_path):
    from test_event_runtime import NOW, SETTINGS, _cand, _Kill

    from botterter.ops import events as E

    E.detect_once(SETTINGS, NOW, tmp_path, lambda names: [_cand("HYPE", 1, NOW)], costs=lambda s: {})
    q = asyncio.Queue()

    async def book(sym):
        return [(99.99, 1e6)], [(100.01, 1e6)]

    ep = E.EventPaper(SETTINGS, q, book, _Kill(), db_path=tmp_path / "ep.sqlite")
    asyncio.run(ep.step(NOW + 30_000, tmp_path))
    asyncio.run(ep.step(NOW + 30_000 + 15 * 60_000, tmp_path))
    msgs = []
    while not q.empty():
        msgs.append(q.get_nowait()["text"])
    m = next(x for x in msgs if "f15" in x)
    assert m.startswith("📝 ペーパー") and "HYPE を15分ロング → 決済" in m
    assert "損益: -$0.02" in m and "残高: $999.98（開始時 $1,000 から -$0.02" in m
