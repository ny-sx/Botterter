import json

import pytest

from botterter.ops.discord_bot import chunks
from botterter.ops.paper import PaperLedger, simulate_taker_fill
from botterter.ops.protected import KillSwitch, load_secrets


def test_taker_fill_walks_book():
    bids = [(99.0, 1.0), (98.0, 5.0)]
    asks = [(101.0, 1.0), (102.0, 5.0)]
    f = simulate_taker_fill(2.0, bids, asks)
    assert f.px == pytest.approx(101.5)
    assert f.mid == 100.0
    assert f.slip_bps == pytest.approx(150.0)
    s = simulate_taker_fill(-1.0, bids, asks)
    assert s.px == 99.0 and s.slip_bps == pytest.approx(100.0)
    # deeper than visible book: remainder at last level
    assert simulate_taker_fill(10.0, bids, asks).px == pytest.approx((101 + 9 * 102) / 10)
    assert simulate_taker_fill(1.0, [], asks) is None


def test_ledger_round_trip(tmp_path):
    led = PaperLedger(tmp_path / "p.sqlite")
    led.book("s", 1000.0, {})
    led.apply_fill("s", "BTC", simulate_taker_fill(0.01, [(99_990, 1)], [(100_010, 1)]), fee_rate=4.5e-4)
    eq, gross = led.mark("s", {"BTC": 100_000.0})
    # bought 0.01 @ 100010 (+fee 0.45006), marked at 100000
    assert eq == pytest.approx(1000 - 0.1 - 0.010 * 100_010 * 4.5e-4)
    assert gross == pytest.approx(1000.0)
    led.apply_funding("s", "BTC", 0.5)
    led.apply_fill("s", "BTC", simulate_taker_fill(-0.01, [(100_000, 1)], [(100_020, 1)]), fee_rate=4.5e-4)
    assert led.positions("s") == {}
    st = led.stats("s")
    assert st["fills"] == 2 and st["funding_paid"] == 0.5


def test_kill_switch_and_fail_safe(tmp_path):
    k = KillSwitch(tmp_path / "kill.json")
    assert not k.engaged
    k.engage("test", "pytest")
    assert k.engaged and k.state()["reason"] == "test"
    k.release("pytest")
    assert not k.engaged
    (tmp_path / "kill.json").write_text("{broken", encoding="utf-8")
    assert k.engaged  # unreadable state must fail safe


def test_load_secrets(tmp_path):
    p = tmp_path / "x.env"
    p.write_text("# c\nA=1\nB = 'two'\n\nC=\n", encoding="utf-8")
    assert load_secrets(p) == {"A": "1", "B": "two", "C": ""}


def test_chunks():
    text = "\n".join("x" * 100 for _ in range(50))
    parts = chunks(text, 1000)
    assert all(len(p) <= 1000 for p in parts)
    assert "".join(parts) == text


def test_supervise_restarts_a_crashed_task_and_alerts():
    import asyncio

    from botterter.ops.app import supervise

    runs = []

    async def flaky():
        runs.append(1)
        if len(runs) < 3:
            raise RuntimeError("boom")
        await asyncio.sleep(10)

    async def main():
        q = asyncio.Queue()
        t = asyncio.create_task(supervise("flaky", flaky, q, base_delay=0.01, max_delay=0.02))
        await asyncio.sleep(0.2)
        t.cancel()
        return [q.get_nowait() for _ in range(q.qsize())]

    alerts = asyncio.run(main())
    assert len(runs) == 3                                  # restarted twice, then kept running
    assert len(alerts) == 2 and all("flaky" in a["text"] and "boom" in a["text"] for a in alerts)


@pytest.mark.parametrize("name", ["jp225_watch", "majors_watch", "ai_trader_watch"])
def test_a_crash_of_a_watch_that_posts_with_gold_is_told_there(name):
    import asyncio

    from botterter.ops.app import supervise

    async def crash():
        raise RuntimeError("boom")

    async def main():
        q = asyncio.Queue()
        t = asyncio.create_task(supervise(name, crash, q, base_delay=60))
        told = await q.get()
        t.cancel()
        return told
    ev = asyncio.run(asyncio.wait_for(main(), 5))
    assert ev["domain"] == "gold" and "boom" in ev["text"]


@pytest.mark.parametrize("name, stops", [("autofix_watch", "マージのあとの push と再起動"), ("discord", "Discord の通知とボタン"),
                                         ("monitor", "バックアップ")])
def test_a_crash_that_the_gold_lane_feels_is_told_there_too(name, stops):
    """Found 2026-12-25: these went to the HL alerts channel alone, which nobody reads while HL is stopped."""
    import asyncio

    from botterter.ops.app import supervise

    async def crash():
        raise RuntimeError("boom")

    async def main():
        q = asyncio.Queue()
        t = asyncio.create_task(supervise(name, crash, q, base_delay=60))
        told = [await q.get(), await q.get()]
        t.cancel()
        return told

    hl, gold = asyncio.run(asyncio.wait_for(main(), 5))
    assert "domain" not in hl and gold["domain"] == "gold" and gold["kind"] == "alert"
    assert gold["text"].startswith(hl["text"]) and "boom" in gold["text"]
    assert stops in gold["text"] and "本番の EA と建玉には影響しません" in gold["text"]
