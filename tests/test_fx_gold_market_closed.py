"""GOLD framework, 2026-12-24: a "market closed" refusal (10018) stops every order and stop change for
BG_CLOSED_WAIT_S instead of one refused request a tick (tester logs held 5,768 refused trailing-stop changes in one
run), and a failed trailing-stop change waits BG_RETRY_S like a failed close (MQL5 text checks)."""
from __future__ import annotations

import re
from pathlib import Path

FW = Path(__file__).resolve().parents[1] / "mql5" / "Include" / "Botterter" / "Gold" / "Framework.mqh"


def _fw() -> str:
    return FW.read_text(encoding="utf-8")


def _body(text: str, signature: str) -> str:
    start = text.index(signature)
    nxt = re.search(r"\n   (?:bool|void|int|double|string|datetime|long)\s+\w+\(", text[start + len(signature):])
    return text[start: start + len(signature) + (nxt.start() if nxt else len(text))]


def test_the_wait_is_defined_and_starts_only_on_market_closed():
    fw = _fw()
    m = re.search(r"#define BG_CLOSED_WAIT_S (\d+)", fw)
    assert m and 30 <= int(m.group(1)) <= 300
    note = _body(fw, "void              NoteClosed(uint retcode)")
    assert "TRADE_RETCODE_MARKET_CLOSED" in note and "m_closed_until = TimeCurrent() + BG_CLOSED_WAIT_S" in note


def test_send_sends_nothing_while_the_market_is_closed_and_notes_a_refusal():
    may = _body(_fw(), "bool              MaySend(MqlTradeResult &res)")
    wait = may.index("if(MarketClosed())")
    assert "res.retcode = TRADE_RETCODE_MARKET_CLOSED;\n         return false;" in may[wait:]
    assert may.index("if(!CanSend())") < wait
    send = _body(_fw(), "bool              Send(MqlTradeRequest &req, MqlTradeResult &res)")
    assert send.index("if(!MaySend(res))\n         return false;") < send.index("OrderSend(req, res)")
    assert "NoteClosed(res.retcode)" in send
    # (2026-12-24) an entry on a chart goes through the same checks; its refusal comes to Transaction
    entry = _body(_fw(), "bool              SendAsync(MqlTradeRequest &req, MqlTradeResult &res)")
    assert entry.index("if(!MaySend(res))\n         return false;") < entry.index("OrderSendAsync(req, res)")
    assert "NoteClosed(code);" in _body(_fw(), "void              Transaction(const MqlTradeTransaction &trans, "
                                              "const MqlTradeRequest &request,")


def test_the_trailing_stop_waits_after_a_failure_and_while_closed():
    trail = _body(_fw(), "void              Trail(CGoldSlot *s, double bid, double ask)")
    guard = trail.index("if(MarketClosed() || (s.trail_failed != 0 && TimeCurrent() - s.trail_failed < BG_RETRY_S))")
    assert guard < trail.index("OrderSend(req, res)")
    after = trail[trail.index("OrderSend(req, res)"):]
    assert "s.trail_failed = TimeCurrent();" in after and "NoteClosed(res.retcode);" in after
    assert "s.trail_failed = 0;" in after


def test_the_slot_and_the_framework_reset_their_state():
    fw = _fw()
    assert "trail_failed = 0;\n      final_since = 0;" in fw
    assert "m_send_failed = 0;\n      m_closed_until = 0;" in fw
