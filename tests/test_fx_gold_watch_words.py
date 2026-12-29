"""What the GOLD watch tells the human who is away with a phone (2026-12-25): in Japanese, true in every state, and also
when a fault is over. (The checks themselves: test_fx_gold_live.py, test_fx_gold_lane.py.)"""
from __future__ import annotations

import ast
import asyncio
import calendar
import inspect
import json
import os
import re
import time
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml

from gold_helpers import FakeLauncher, make_root
from test_fx_gold_live import _fwd_status, _live_cfg, _status

from botterter.agent import report as REP
from botterter.agent import research as RES
from botterter.fx.gold import cli
from botterter.fx.gold import control as C
from botterter.fx.gold import live as L
from botterter.fx.gold import rehearse as RH
from botterter.fx.gold.registry import GoldRegistry
from botterter.fx.gold.settings import paths
from botterter.ops import gold_watch_ja as W
from botterter.ops import pc_state
from botterter.ops.gold_app.text import REHEARSAL, sign
from botterter.ops.gold_watch import GoldWatch

NOW = 1_800_000_000.0
IN_HOURS, MAINTENANCE = C.in_hours, C.maintenance
JAPANESE = re.compile("[ぁ-んァ-ヶ一-龠]")


@pytest.fixture
def root(tmp_path, monkeypatch):
    for k in ("BOTTERTER_RESEARCH_CUTOFF_MS", "BOTTERTER_BULK_CUTOFF_MS", "BOTTERTER_GOLD_RUN"):
        monkeypatch.delenv(k, raising=False)
    return make_root(tmp_path)


@pytest.fixture(autouse=True)
def at_the_pc(monkeypatch):
    """No question to Windows: somebody is logged on, MT5 runs as it should. The market is open, XM at work."""
    monkeypatch.setattr(C, "maintenance", lambda g, now: False)
    monkeypatch.setattr(C, "in_hours", lambda limits, now: True)
    monkeypatch.setattr(pc_state, "user_logged_on", lambda: True)
    monkeypatch.setattr(pc_state, "boot_time", lambda now=None: NOW)
    monkeypatch.setattr(L, "nonportable_pids", lambda term: [])


def _watch(root: Path) -> GoldWatch:
    return GoldWatch(SimpleNamespace(), asyncio.Queue(), root=root)


def _drain(w: GoldWatch) -> list[dict]:
    return [w.events.get_nowait() for _ in range(w.events.qsize())]


# ---------------------------------------------------------------- the warnings of a research run
WARNINGS = [
    ("GOLD RECORDS WRITTEN DURING THE RESEARCH RUN REMOVED: 2 rows of forward_events (only the worker and the ops "
     "service write them)", "研究の間に書き込まれた GOLD の記録（フォワードの出入り）2 行を取り消しました。アプリと Discord での答えは残っています"),
    ("gold_answers.json is not JSON: Expecting value: line 1 column 1 (char 0)",
     "コメントへの回答の一覧を読めませんでした。コメントは未回答のまま残り、次の GOLD の研究が答えます"),
    ("research/gold_answers.json names unknown comment ids [99, 'x']", "研究が、存在しないコメント（99、x）に答えました。その分は記録していません"),
    ("コメント [12, 13] に回答していません（次の GOLD 研究で必ず回答する）", "コメント [12, 13] に回答していません（次の GOLD 研究で必ず回答する）"),
    ("TAINTED (a tester run botterter did not record; the gate refuses it): gold_a v0441ab: tester journal 1.log: a "
     "run of GoldTest_gold_a 2026.01.01 .. 2026.02.01 (RunId none) that botterter did not record",
     "`gold_a` v0441ab は無効になりました。記録のないテストが見つかったためです。フォワードのデモか本番の口座で動いていれば、そこからも外します"),
    ("tester journal scan failed: [WinError 32]", "記録のないテストがないかを調べられませんでした。PC の自動処理が、もう一度調べます"),
    ("gold_a@0441ab rejected by the independent reviewer (removed from the forward host): reports/reviews/gold-x.md",
     "`gold_a` v0441ab は独立レビューで却下されました。デモのフォワードでは動かしません。本番の取引には影響しません"),
    ("review of gold_a@0441ab failed: timeout", "`gold_a` v0441ab の独立レビューが終わりませんでした。判定は付いていません"),
    ("strategies/gold/gold_x.mqh was written but never run through `botterter fx gold test`",
     "strategies/gold/gold_x.mqh は作成されましたが、テスターで一度も試していません"),
    ("wiki page missing: wiki/fx_gold/gold_x.md", "wiki のページがありません: wiki/fx_gold/gold_x.md"),
    ("could not read gold_daily_report.md: [Errno 13]", "研究が書いた日報のファイルを読めませんでした。日報の本文が短いか、ないことがあります"),
    ("agent timed out and was killed", "研究エージェントが制限時間を超えたため停止しました"),
    ("agent exit=1 subtype=error_during_execution api_error=None", "研究エージェントがエラーで途中終了しました（終了コード 1）"),
    ("agent exit=1 subtype=success api_error=429", "研究エージェントが Claude の利用上限で途中終了しました（終了コード 1）"),
    ("Claude の利用上限に達したため、この回は途中で終了しました: You've hit your limit · resets 3pm。次の 4 時間の定時実行は自動でスキップします",
     "Claude の利用上限に達したため、この回は途中で終わりました。次の 4 時間の定時実行は見送ります"),
    ("PROTECTED FILES CHANGED (restored ['src/a.py', 'config/fx.yaml'], quarantined [])",
     "保護されたファイルが変更されていたため、元に戻しました（戻したもの: src/a.py、config/fx.yaml。よけたもの: なし）"),
    ("APPEND-ONLY RECORDS CHANGED (restored: state/fx/gold/registry.sqlite:gate_calls: 3 rows restored)",
     "追記専用の記録が変更されていたため、元に戻しました")]


@pytest.mark.parametrize("written, said", WARNINGS)
def test_a_warning_of_a_research_run_is_japanese_and_true(written, said):
    """A reject takes the version out of the demo, a failed review is not done again: nothing else is promised."""
    first, *rest = REP.warnings_ja([written])
    assert first == f"- {said}" and "取引には影響しません" not in said.replace("本番の取引には影響しません", "")
    detail = "".join(rest).removeprefix("詳細（英語）: ")
    assert detail in written and bool(detail) == (not written.startswith("コメント")) and not JAPANESE.search(detail)


def test_an_unknown_warning_still_begins_in_japanese():
    assert REP.warnings_ja(["something\nnew failed: x", "agent timed out and was killed"]) == [
        "- 説明を用意していない警告です。内容は英語の詳細にあります", "- 研究エージェントが制限時間を超えたため停止しました", "",
        "詳細（英語）: something new failed: x / agent timed out and was killed"]
    assert REP.warnings_ja([]) == []


def test_every_warning_the_runner_writes_has_its_words():
    """A new warning in agent/research.py without Japanese words is found here. (Those of the HL runs stay English.)"""
    told = 0
    for node in ast.walk(ast.parse(Path(RES.__file__).read_text(encoding="utf-8"))):
        if isinstance(node, ast.Call) and ast.unparse(node.func) == "rec.warnings.append":
            arg = node.args[0]
            parts = arg.values if isinstance(arg, ast.JoinedStr) else [arg] if isinstance(arg, ast.Constant) else []
            text = "".join(str(p.value) if isinstance(p, ast.Constant) else "x@1" for p in parts)
            if text and not text.startswith(("pre-run scan failed", "funnel update failed")):
                told += 1
                assert "説明を用意していない" not in REP.warnings_ja([text])[0], text
    assert told >= 18


async def test_a_run_with_warnings_is_one_post(root):
    """Until 2026-12-25 each warning was a post of its own: the phone rang five times for one run."""
    w = _watch(root)
    rec = {"run_id": "20261226-010000", "started": NOW, "finished": NOW + 1800, "strategies": [],
           "warnings": [WARNINGS[5][0], WARNINGS[11][0]]}
    (root / "state").mkdir(exist_ok=True)
    with open(root / "state" / "gold_agent_runs.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(rec) + "\n" + json.dumps({**rec, "warnings": []}) + "\n")
    await w.check_agent_runs()
    posts = [e for e in _drain(w) if e["kind"] == "daily"]
    assert [e["text"][0] for e in posts] == ["📓", "⚠", "📓"]
    assert posts[1]["text"] == ("⚠ GOLD の研究 `20261226-010000` の警告（2 件）\n"
                                f"- {WARNINGS[5][1]}\n- {WARNINGS[11][1]}\n\n"
                                "詳細（英語）: tester journal scan failed: [WinError 32] / agent timed out and was killed")
    assert posts[1]["run_id"] == rec["run_id"]


# ---------------------------------------------------------------- the lines of the worker
SAFE, NOT_LIVE, AT_PC = "損切りと利確は XM のサーバーで効いています", "本番の取引には影響しません", "PC での作業が要ります（スマホからはできません）"
LINES = [
    ("live terminal: FAILED the live terminal was not running and was started 3 times, but it does not run (C:\\x\\"
     "terminal64.exe /portable): start it by hand", ["本番の MT5", "3 回起動しても", "EA は止まっています", SAFE, "MT5 を再起動", AT_PC]),
    ("live terminal: FAILED TimeoutExpired(['powershell.exe'], 60)", ["本番の MT5 が動いているか", "監視が別に確かめています"]),
    ("live eval: FAILED gold_a, gold_b: not stopped on the live host yet: ControlBusy('x')",
     ["gold_a, gold_b を本番で止める指示", "2 分ごとにやり直します", SAFE]),
    ("live eval: FAILED KeyError('x')", ["本番の成績の判定", "2 分ごとに"]),
    ("live host: FAILED the live host does not compile (the old build keeps running): a.mq5(1,1): error",
     ["本番の EA を作れませんでした", "前の版のまま動き続けます", "昇格した版", AT_PC]),
    ("live host: FAILED the live host was not compiled (the old build keeps running, tried again every run): busy",
     ["本番の EA を作れませんでした", "前の版のまま動き続けます", "次の回にまたやり直します"]),
    ("live host: live host live-1 compiled with 2 modules; FAILED the live terminal did not close within 90 s "
     "(pid [7]): not restarted", ["EA はできました", "MT5 を再起動できませんでした", "MT5 を再起動」", "本番の監視"]),
    ("live host: live host live-1 compiled with 2 modules; FAILED the live terminal was not restarted: OSError('x')",
     ["EA はできました", "MT5 を再起動できませんでした", "本番の監視"]),
    ("live host: live host live-1 compiled with 2 modules; FAILED the live terminal was started 3 times and does not "
     "run (x /portable)", ["MT5 を閉じたあと", "3 回起動しても", "EA は止まっています", SAFE, "MT5 を再起動」", AT_PC]),
    ("live host: FAILED GoldRefused('x')", ["本番の EA の作り直し", "昇格した版"]),
    ("terminals: FAILED the forward terminal was not running and was started 3 times, but it does not run "
     "(x /portable): start it by hand", ["デモ（フォワード）用の MT5", "3 回起動しても", NOT_LIVE, "次の回にまた試します"]),
    ("terminals: FAILED the xm_std_demo (collector, calendar) terminal was not running and was started 3 times, but it "
     "does not run (x /portable): start it by hand", ["データと指標カレンダーを集める MT5", NOT_LIVE]),
    ("calendar: FAILED the releases are shifted by 2 h (12 of 30); tester runs wait until it is right",
     ["経済指標カレンダーの時刻", "ゲートと研究のテストは待ちます", NOT_LIVE]),
    ("early closes: FAILED config/fx_gold_risk_limits.yaml early_closes has no day of 2028: positions would be held "
     "over that year's early closes", ["2028 年の短縮取引の日", "持ち越す", AT_PC]),
    ("tester terminal: FAILED テスト用の MT5（C:\\T）が 5 時間、テストなしで開いたままです。使っていなければ、PC でその窓を閉じてください",
     ["テスト用の MT5（C:\\T）が 5 時間、テストなしで開いたままです", NOT_LIVE]),
    ("evidence: FAILED gold_a v0441ab: not graded: KeyError('x')", ["`gold_a` v0441ab の強さ", NOT_LIVE]),
    ("host: FAILED the forward host does not compile (the old build keeps running): x",
     ["フォワードの EA", "前の版のまま", NOT_LIVE]),
    ("host load: FAILED the forward EA still runs fwd-1 (9 modules), not fwd-2 (10 modules, built 0.6 h ago): in the "
     "terminal FWD remove GoldHostFwd from its GOLD# chart and attach it again (Navigator)",
     ["フォワードの EA", "新しい版を読み込んでいません", NOT_LIVE, AT_PC, "GoldHostFwd"]),
    ("host load: the forward EA did not run fwd-2 yet: FAILED the forward terminal did not close within 90 s "
     "(pid [7]): not restarted", ["デモ（フォワード）用の MT5 を再起動できず", NOT_LIVE, "次の回に"]),
    ("old years: FAILED gold_a v0441ab: no result on the old years (3 of 3): timeout",
     ["`gold_a` v0441ab の古い年", NOT_LIVE])]


@pytest.mark.parametrize("line, parts", LINES)
def test_a_failed_step_of_the_worker_is_told_in_japanese(line, parts):
    """What failed, what it means for the live account, and what helps the human who has only the phone."""
    ja, en = W.worker_ja(line)
    assert all(p in ja for p in parts), ja
    assert en == ("" if line.startswith("tester terminal") else line)
    assert "FAILED" not in ja and "terminal " not in ja and not ja.endswith("。")


def test_every_step_of_the_worker_has_its_words():
    """Any step can end in `FAILED <the error>`. A new step in fx/gold/cli.py without words is found here."""
    steps = re.findall(r'\("([a-z0-9 ]+)", lambda', inspect.getsource(cli.worker))
    assert len(steps) == 21
    live = {"live terminal", "live eval", "live host"}
    for step in steps:
        ja, en = W.worker_ja(f"{step}: FAILED OSError(13, 'x')")
        assert W.UNKNOWN not in ja and (NOT_LIVE in ja) == (step not in live), step
        assert en == f"{step}: FAILED OSError(13, 'x')"
    assert W.worker_ja("new step: FAILED OSError(13, 'x')")[0] == W.UNKNOWN


def _worker(root: Path, *lines: str, age_min: float = 0) -> None:
    p = paths(root).worker_status
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"ts": time.time() - age_min * 60, "lines": lines}), encoding="utf-8")


async def test_the_failed_steps_of_a_run_are_one_post_with_the_english_last(root):
    w = _watch(root)
    _worker(root, "gate: gate up to date", LINES[0][0], LINES[10][0])
    await w.check_worker()
    text, = [e["text"] for e in _drain(w)]
    head, one, two, empty, detail = text.split("\n")
    assert head == "⚠ GOLD の自動処理（ワーカー）で、うまくいかなかったことがあります" and empty == ""
    assert one == "- " + W.worker_ja(LINES[0][0])[0] and two == "- " + W.worker_ja(LINES[10][0])[0]
    assert detail == f"詳細（英語）: {LINES[0][0]} / {LINES[10][0]}"


async def test_many_failed_steps_do_not_fill_the_phone_with_english(root):
    w = _watch(root)
    steps = ("gate", "host", "taints", "history", "forward", "screen", "comments", "evidence")
    _worker(root, *(f"{step}: FAILED OSError('{'x' * 400}')" for step in steps))
    await w.check_worker()
    ja, en = _drain(w)[0]["text"].split("\n\n詳細（英語）: ")
    assert ja.count("\n- ") == 8 and len(en) == 1500


async def test_a_terminal_started_again_is_told_in_japanese(root):
    w = _watch(root)
    _worker(root, *(f"{what}: NOTICE the {name} terminal was not running (a crash, reboot or logon): started it (x)"
                    for what, name in (("live terminal", "live"), ("terminals", "forward"),
                                       ("terminals", "xm_std_demo (collector, calendar)"))))
    await w.check_worker()
    live, fwd, data = _drain(w)
    assert live["kind"] == "gold_live" and live["text"].startswith("ℹ GOLD 本番の MT5 が動いていなかったので、ワーカーが起動しました")
    assert fwd["text"].startswith("ℹ GOLD のデモ（フォワード）用の MT5 が動いていなかったので、ワーカーが起動しました。" + NOT_LIVE)
    assert data["text"].startswith("ℹ GOLD のデータと指標カレンダーを集める MT5 が動いていなかったので")
    assert all("\n詳細（英語）: " in e["text"] for e in (live, fwd, data)) and fwd["kind"] == data["kind"] == "alert"


# ---------------------------------------------------------------- records with an English reason
async def test_an_english_reason_of_the_records_is_told_in_japanese(root):
    w = _watch(root)
    with GoldRegistry(root=root) as reg:
        reg.forward_event("gold_a", "0441ab", "alarm", {"why": "標準: 21 days, 33 closes, +2.0 R, cost 1.05 x the "
                          "tester's, drawdown -3.1 R (gate -9.2 R), e(far below) 0.50"})
        reg.forward_event("gold_a", "0441ab", "removed", {"reason": "declined by a human on Discord"})
        reg.taint("gold_b", "0123ab", "tester journal 1.log: a run of GoldTest_gold_b that botterter did not record")
    await w.check_forward()
    await w.check_taints()
    alarm, removed, taint = (e["text"] for e in _drain(w))
    assert "条件を満たしました: 標準: 21 営業日・決済 33 回・+2.0 R" in alarm and "closes" not in alarm
    assert removed.endswith("をフォワードから外します: 見送りと答えました")
    assert taint == ("🚫 GOLD `gold_b` v0123ab は無効になりました。記録のないテストが見つかったためです。ゲートには出せません。"
                     "フォワードのデモか本番の口座で動いていれば、そこからも外します。\n詳細（英語）: tester journal 1.log: a run "
                     "of GoldTest_gold_b that botterter did not record")


@pytest.mark.parametrize("rehearsal", [False, True])
async def test_a_removal_by_the_rule_says_what_it_means_for_the_records(root, monkeypatch, rehearsal):
    """A rehearsal has its own books (2026-12-26): the version stays on the demo, with its gate pass."""
    w = _watch(root)
    w.state["rehearsal"] = "r1" if rehearsal else None
    monkeypatch.setattr(RH, "running", lambda root=None: {"modules": []} if rehearsal else None)
    row = {"name": "gold_a", "version": "0441ab", "magic": 7, "r": -9.0, "trades": 9, "net": -9000.0,
           "why": "通算の R が最高点から 9.0R 下がり、外す基準の 6.0R に達しました"}
    rows = [row]
    monkeypatch.setattr(L, "judge_live", lambda g, root: rows)
    monkeypatch.setattr(L, "stop_due", lambda g, rows: None)
    monkeypatch.setattr(C, "read_control", lambda g: {"id": 5})
    monkeypatch.setattr(C, "wait_effect", lambda *a: C.Effect(True, "本番の EA が 3 秒で反映しました。"))
    await w._removals({})
    text, = [e["text"] for e in _drain(w)]
    where = "リハーサル" if rehearsal else "本番"
    assert f"⛔ GOLD `gold_a` を{where}から外します: 通算の R" in text and "建玉を閉じ、新規も止めます。" in text
    assert ("ゲートからやり直しです。" in text) != rehearsal
    assert ("外れるのはリハーサルの中だけで、本物の記録は変わりません。" in text) == rehearsal
    rows[:] = [{**row, "version": "beef00"}, {**row, "version": "cafe00", "why": None}]    # another one of that name
    await w._removals({})
    text, = [e["text"] for e in _drain(w)]
    assert f"⛔ GOLD `gold_a`（版 beef） を{where}から外します: 通算の R" in text


@pytest.mark.parametrize("rehearsal", [False, True])
async def test_a_removal_that_the_worker_found_says_out_of_what(root, monkeypatch, rehearsal):
    """(2026-12-26) One that left the forward demo leaves the account too; in a rehearsal it said 本番 as well."""
    w = _watch(root)
    monkeypatch.setattr(RH, "running", lambda root=None: {"modules": []} if rehearsal else None)
    with GoldRegistry(root=root) as reg:
        reg.forward_event("gold_a", "0441ab", "live_retired", {"reason": "left the forward demo"})
    await w.check_forward()
    text, = [e["text"] for e in _drain(w)]
    assert f"⏹ GOLD `gold_a` を{'リハーサル' if rehearsal else '本番'}から外します: " in text


@pytest.mark.parametrize("cpu, idle", [((100.0, 112.3), None), ((100.0,), 180.0)])
async def test_a_run_left_out_says_why_in_japanese(root, monkeypatch, cpu, idle):
    """The reason is written in English for the log (agent/research.py user_busy)."""
    monkeypatch.setattr(RES, "_cli_claude_cpu_seconds", iter(cpu).__next__)
    monkeypatch.setattr(RES, "_seconds_since_input", lambda: idle)
    w = _watch(root)
    f = root / "state" / "gold_agent_skips.jsonl"
    f.parent.mkdir(exist_ok=True)
    reasons = [RES.user_busy(sample_seconds=0), "Claude の利用上限の回復待ち（あと約 3.2 時間）"]
    f.write_text("".join(json.dumps({"scheduled": NOW, "reason": x}) + "\n" for x in reasons), encoding="utf-8")
    await w.check_agent_skips()
    busy, limit = (e["text"] for e in _drain(w))
    assert busy.endswith("の回をスキップしました（PC で Claude Code が使われていたため）。") and "CLI" not in busy
    assert limit.endswith("の回をスキップしました（Claude の利用上限の回復待ち（あと約 3.2 時間））。")


async def test_a_test_by_hand_says_that_the_phone_cannot_do_it(root, tmp_path):
    w = _watch(root)
    with GoldRegistry(root=root) as reg:
        jid = reg.request_gate("gold_y", "aaaaaaaaaaaa", "gold_other", 1, None)
        reg.update_job(jid, "manual", {"manual_reason": "two tester timeouts (x)", "manual_dir": str(tmp_path)})
    await w.check_manual()
    text, = [e["text"] for e in _drain(w)]
    assert AT_PC in text and "急ぎません" in text and "本番にもデモにも影響しません" in text
    assert text.endswith("\n詳細（英語）: two tester timeouts (x)") and f"botterter fx gold import {jid}" in text


# ---------------------------------------------------------------- a fault and its end
T0 = 1_798_086_000            # a server clock


def _hosts(tmp_path: Path, root: Path) -> tuple[dict, GoldWatch, str]:
    """(settings, a watch, the id of the live build) with a live and a forward host that were built."""
    (tmp_path / "FWD").mkdir()
    _, g = _live_cfg(tmp_path, root)
    g["forward_bridge"] = "xm_gold_fwd"
    L.update_live_host(g, root, launcher=FakeLauncher(root, tmp_path / "common"), force=True)
    (paths(root).state / "host_fwd.json").write_text(json.dumps({"build_id": "fwd-x", "modules": []}), encoding="utf-8")
    w = _watch(root)
    w._gold_settings = lambda: g
    return g, w, L.live_state(root)["build_id"]


FAULTS = [
    ("fwd_algo", {"terminal_trade_allowed": "0"}, [NOT_LIVE, AT_PC], "自動売買がオンに戻りました"),
    ("fwd_conn", {"connected": "0"}, [NOT_LIVE, "つながれば自動で続きます"], "サーバーにつながりました"),
    ("fwd_news", {"news_ok": "0"}, [NOT_LIVE, "読めるようになれば自動で再開します"], "カレンダーを読めるようになりました"),
    ("fwd_price", {"price_ok": "0"}, [NOT_LIVE, AT_PC, "USDJPY"], "円に換算できるようになりました"),
    ("fwd_stale", {"ts_utc": "1790000000"}, [NOT_LIVE, AT_PC, "ワーカー"], "また動いています"),
    ("live_algo", {"ea_trade_allowed": "0"}, [SAFE, AT_PC, "スマホの MT5 アプリ"], "自動売買がオンに戻りました"),
    ("live_conn", {"connected": "0"}, [SAFE, "つながれば自動で続きます", "「MT5 を再起動」"], "サーバーにつながりました"),
    ("live_news", {"news_ok": "0"}, [SAFE, "読めるようになれば自動で再開します", "「イベントを登録」"], "カレンダーを読めるように"),
    ("live_price", {"price_ok": "0"}, [SAFE, AT_PC, "USDJPY"], "円に換算できるようになりました"),
    ("live_stale", {"ts_utc": "1790000000"}, [SAFE, "「MT5 を再起動」", AT_PC], "本番の EA が戻りました"),
    ("live_load", {"build": "live-old"}, [SAFE, "前の版のまま動いています", "「MT5 を再起動」", AT_PC], "新しい版を読み込みました")]


@pytest.mark.parametrize("key, bad, parts, over", FAULTS, ids=[f[0] for f in FAULTS])
def test_a_fault_and_its_end_are_told_once_each(tmp_path, root, key, bad, parts, over):
    """Until 2026-12-25 nobody heard that a fault of the worker or the demo was over, nor what helps from a phone."""
    g, w, build = _hosts(tmp_path, root)
    st = json.loads(L.live_state_path(root).read_text(encoding="utf-8"))
    L.live_state_path(root).write_text(json.dumps({**st, "ts": time.time() - 86400}), encoding="utf-8")   # no grace
    live, n = key.startswith("live"), [0]

    def told(**kw) -> list[dict]:
        n[0] += 1
        _status(g, **{"build": build, "server_time": str(T0 + 120 * n[0]), **(kw if live else {})})
        _fwd_status(g, **{"server_time": str(T0 + 120 * n[0]), **({} if live else kw)})
        for since in w.state.get("since", {}):
            w.state["since"][since] -= 120                             # two minutes between two checks
        asyncio.run(w.tick())
        return _drain(w)
    assert told() == []
    first = told(**bad) + told(**bad)
    assert len(first) == 1 and first[0]["kind"] == ("gold_live" if live else "alert") and first[0]["once"]
    assert all(p in first[0]["text"] for p in parts), first[0]["text"]
    assert key in w.state["alerted"] and told(**bad) == []
    end = told()
    assert len(end) == 1 and end[0]["text"].startswith("✅ GOLD") and over in end[0]["text"]
    assert end[0]["kind"] == first[0]["kind"] and key not in w.state["alerted"] and told() == []


@pytest.mark.parametrize("host", ["live", "fwd"])
@pytest.mark.parametrize("told_before", [False, True])
def test_xms_weekly_maintenance_is_no_lost_connection(tmp_path, root, monkeypatch, host, told_before):
    """(2026-12-26, human decision) Every Saturday XM's servers are down until about 17:35 JST. Told only when the
    connection is still missing after 17:40; one that was lost and told before is not said to be back."""
    g, w, build = _hosts(tmp_path, root)
    g["server_time"] = "eet"
    monkeypatch.setattr(C, "maintenance", MAINTENANCE)

    def told(hour: int, minute: int, connected: str) -> list[str]:
        now = calendar.timegm((2027, 1, 2, hour - 9, minute, 0))               # a Saturday, JST
        monkeypatch.setattr(time, "time", lambda: float(now))
        for name, status in (("live", lambda **kw: _status(g, build=build, **kw)),
                             ("fwd", lambda **kw: _fwd_status(g, **kw))):
            status(ts_utc=str(now), connected=connected if name == host else "1")
        asyncio.run(w._host_answers(g, host, next(iter(L.read_statuses(g, "live" if host == "live" else "forward"))),
                                    10.0, "alert", lambda: ""))
        return [e["text"] for e in _drain(w)]
    if told_before:
        assert told(17, 0, "0") == [] and len(told(17, 2, "0")) == 1
    for minute in (6, 20, 22, 38):
        assert told(17, minute, "0") == []
    if told_before:
        assert ["つながりました" in t for t in told(17, 39, "1")] == [True]
        return
    assert told(17, 40, "0") == []
    assert ["接続していません" in t for t in told(17, 42, "0")] == [True]
    assert ["つながりました" in t for t in told(17, 44, "1")] == [True]


@pytest.mark.parametrize("utc, during", [
    ((2026, 12, 26, 8, 4), False), ((2026, 12, 26, 8, 5), True), ((2026, 12, 26, 8, 39), True),
    ((2026, 12, 26, 8, 40), False), ((2026, 12, 25, 8, 20), False), ((2026, 12, 27, 8, 20), False),
    ((2027, 7, 3, 7, 5), True), ((2027, 7, 3, 8, 20), False)])                 # summer: an hour earlier in Japan
def test_the_hours_of_xms_weekly_maintenance(utc, during):
    assert MAINTENANCE({"server_time": "eet"}, calendar.timegm((*utc, 0))) == during


@pytest.mark.parametrize("host", ["live", "fwd"])
def test_two_starts_without_a_connection_are_no_lost_connection(tmp_path, root, host):
    """MT5 is not connected for the first seconds after a start; what it wrote before it closed is no first read."""
    g, w, build = _hosts(tmp_path, root)

    def told(**kw) -> list[str]:
        _status(g, build=build, **(kw if host == "live" else {}))
        _fwd_status(g, **(kw if host == "fwd" else {}))
        for since in w.state.get("since", {}):
            w.state["since"][since] -= 120
        asyncio.run(w.tick())
        return [e["text"] for e in _drain(w)]
    off = {"connected": "0"}
    assert told(**off) == [] and len(told(ts_utc="1790000000")) == 1
    assert [t[0] for t in told(**off)] == ["✅"]                                  # it is back, and just started
    assert ["接続していません" in t for t in told(**off)] == [True]
    assert len(told(ts_utc="1790000000")) == 1                                    # and a start while that was told:
    assert ["つながりました" in t for t in told(**off)] == [False]                  # it is still not connected
    assert ["つながりました" in t for t in told()] == [True]


def test_a_worker_that_stands_still_and_runs_again(root, monkeypatch):
    w = _watch(root)
    _worker(root, age_min=90)
    asyncio.run(w.check_worker())
    asyncio.run(w.check_worker())
    text, = [e["text"] for e in _drain(w)]
    assert "90 分動いていません" in text and "本番の EA は、ワーカーなしでも動きます" in text and AT_PC in text
    _worker(root)
    asyncio.run(w.check_worker())
    asyncio.run(w.check_worker())
    assert [e["text"] for e in _drain(w)] == ["✅ GOLD の自動処理（ワーカー）が、また動いています"] and w.state["alerted"] == {}
    monkeypatch.setattr(pc_state, "user_logged_on", lambda: False)               # it runs in the user's session only
    _worker(root, age_min=90)
    asyncio.run(w.check_worker())
    text, = [e["text"] for e in _drain(w)]
    assert "PC に誰もログオンしていません。ログオンすると、15 分ほどで動き始めます。" + AT_PC in text
    assert "ワーカーなしでも" not in text                                         # MT5 needs the user's session, too


def test_a_silent_live_ea_is_only_restarted_from_the_phone_while_somebody_is_logged_on(monkeypatch):
    """MT5 runs in the user's session: after a reboot that nobody logged on after 「MT5 を再起動」 cannot start it."""
    s = {"ts_utc": str(NOW - 600)}
    on = W.why_silent(s, NOW)
    assert "「MT5 を再起動」" in on and SAFE in on and AT_PC in on
    monkeypatch.setattr(pc_state, "user_logged_on", lambda: False)
    off = W.why_silent(s, NOW)
    assert "に再起動しましたが、PC に誰もログオンしていません" in off and SAFE in off and off.endswith(f"{AT_PC}。")
    assert "「MT5 を再起動」" not in off


def test_a_broken_status_of_the_worker_does_not_hide_that_it_stands_still(root):
    w = _watch(root)
    _worker(root)
    p = paths(root).worker_status
    p.write_text('{"ts": 17', encoding="utf-8")
    asyncio.run(w.check_worker())
    assert _drain(w) == []                                                       # it is being written
    os.utime(p, (time.time() - 90 * 60,) * 2)
    asyncio.run(w.check_worker())
    assert ["90 分動いていません" in e["text"] for e in _drain(w)] == [True]
    w.state["alerted"].clear()
    _worker(root, LINES[0][0], age_min=50)
    asyncio.run(w.check_worker())
    assert len(_drain(w)) == 1
    p.write_text('{"ts": 17', encoding="utf-8")                                  # says nothing about the failed step
    asyncio.run(w.check_worker())
    _worker(root, LINES[0][0])
    asyncio.run(w.check_worker())
    assert _drain(w) == []


def test_a_live_terminal_without_portable_and_its_end(tmp_path, root, monkeypatch):
    g, w, build = _hosts(tmp_path, root)
    _fwd_status(g)

    def told(pids) -> list[str]:
        def query(term):
            if isinstance(pids, Exception):
                raise pids
            return pids
        monkeypatch.setattr(L, "nonportable_pids", query)
        _status(g, build=build)
        asyncio.run(w.tick())
        return [e["text"] for e in _drain(w)]
    first, = told([22772])
    assert "/portable" in first and "22772" in first and SAFE in first and "「MT5 を再起動」" in first and AT_PC in first
    assert told([22772]) == [] and told(OSError("no answer")) == []              # a failed query is not its end
    assert told([]) == ["✅ GOLD 本番: /portable なしの MT5 は、もう動いていません"] and told([]) == []


def test_the_state_the_app_reads_is_replaced_as_a_whole(root, monkeypatch):
    """The GOLD app reads `alerted` while the watch writes it."""
    w = _watch(root)
    w._save()

    def refused(src, dst, **kw):
        raise PermissionError(13, "in use")
    monkeypatch.setattr("botterter.fsutil.replace_atomic", refused)
    w.state["alerted"]["worker"] = 1.0
    with pytest.raises(PermissionError):
        w._save()
    assert json.loads(w.state_path.read_text(encoding="utf-8"))["alerted"] == {}


async def test_the_app_finds_the_sign_of_a_post_behind_the_mark_of_a_rehearsal(root):
    w = _watch(root)
    w.state["rehearsal"] = {"started": 1.0}
    await w.emit("⚠ x", kind="gold_live")
    text, = [e["text"] for e in _drain(w)]
    assert text == REHEARSAL + "⚠ x" and sign(text) == "⚠"


# ---------------------------------------------------------------- the day's loss limit
def _server(*ymdhm: int) -> int:
    return calendar.timegm((*ymdhm, 0))


def _limit_told(g: dict, w: GoldWatch, build: str, clock: int, **kw) -> list[dict]:
    _status(g, **{"build": build, "server_time": str(clock), "day_start_equity": "100000", "equity": "94880",
                  "balance": "94880", "day_halted": "1", **kw})
    asyncio.run(w.tick())
    return [e for e in _drain(w) if "1 日の損失" in e["text"]]


def test_the_days_loss_limit_is_told_once_a_server_day(tmp_path, root):
    """The EA closes everything and starts again by itself the next day: until 2026-12-25 only the panel said so."""
    g, w, build = _hosts(tmp_path, root)
    _fwd_status(g)
    monday = _server(2026, 12, 28, 15, 0)
    assert _limit_told(g, w, build, monday, day_halted="0") == []
    ev, = _limit_told(g, w, build, monday)
    assert ev["kind"] == "gold_live" and ev["text"] == (
        "⛔ GOLD 本番: 1 日の損失が上限に達しました（-5,120 円、-5.1%）。EA が建玉をすべて決済しました。新規は 12/29（火）07:00 まで"
        "止めています。この停止は自動で解けるので、することはありません。")
    assert _limit_told(g, w, build, monday + 7200) == []
    again = _watch(root)                                                          # ops starts again
    again._gold_settings = w._gold_settings
    assert _limit_told(g, again, build, monday + 7320) == []
    assert _limit_told(g, w, build, monday + 86400, day_halted="0") == []
    ev, = _limit_told(g, w, build, _server(2027, 1, 1, 15, 0), positions="2", day_start_equity="0")
    assert "上限に達しました。EA が建玉をすべて決済しています（残り 2 件）。新規は 1/4（月）07:00 まで" in ev["text"]
    assert ev["text"].endswith("この停止は自動で解けます。")                          # a position is left: no all-clear


def test_the_days_loss_limit_does_not_hide_that_the_account_is_stopped(tmp_path, root):
    """A halt of the week or 全停止 does not end by itself: that was told, and the day's limit must not say it does."""
    g, w, build = _hosts(tmp_path, root)
    _fwd_status(g)
    monday = _server(2026, 12, 28, 15, 0)
    for stopped in ({"halt": "week_loss: x"}, {"killed": "1"}):
        assert _limit_told(g, w, build, monday, **stopped) == []
    assert len(_limit_told(g, w, build, monday + 600)) == 1                       # 再開 on the same day: the limit holds


def test_the_morning_after_the_days_loss_limit_is_no_second_one(tmp_path, root, monkeypatch):
    """(2026-12-26) The currencies quote an hour before gold and move the server's clock past midnight; the EA begins
    its day with gold's first tick. A second alert came at 07:05, with an end that was a day too late."""
    monkeypatch.setattr(C, "in_hours", IN_HOURS)
    g, w, build = _hosts(tmp_path, root)
    _fwd_status(g)
    ev, = _limit_told(g, w, build, _server(2026, 12, 29, 15, 0))
    assert "新規は 12/30（水）07:00 まで止めています" in ev["text"]
    morning = _server(2026, 12, 30, 0, 20)
    assert _limit_told(g, w, build, morning) == []
    late = _watch(root)                                                          # ops was off that evening
    late._gold_settings, late.state["day_limit"] = w._gold_settings, None
    ev, = _limit_told(g, late, build, morning)
    assert "市場が開くと、新規も再開します。" in ev["text"] and "まで止めています" not in ev["text"]
    assert len(_limit_told(g, w, build, _server(2026, 12, 30, 15, 0))) == 1       # reached again the next day


# ---------------------------------------------------------------- the hour before gold opens
def _stand(monkeypatch, *utc: int) -> int:
    """It is that time (y, m, d, h, min in UTC) on this PC, in the real hours of the market."""
    t = _server(*utc)
    monkeypatch.setattr(C, "in_hours", IN_HOURS)
    monkeypatch.setattr(time, "time", lambda: float(t))
    return t


@pytest.mark.parametrize("bad, words", [({"news_ok": "0"}, "カレンダーを読めない"), ({"price_ok": "0"}, "円に換算でき")])
def test_the_hour_before_gold_opens_confirms_no_fault(tmp_path, root, monkeypatch, bad, words):
    """(2026-12-26) On a Monday the server's clock runs again with the currencies, an hour before gold. The EA reads the
    calendar at gold's first tick, and what it read on Friday is too old by then: both hosts were told as faulty."""
    _stand(monkeypatch, 2026, 12, 27, 22, 4)
    g, w, build = _hosts(tmp_path, root)
    g["server_time"] = "eet"

    def told(h: int, mi: int, **kw) -> list[str]:
        t = _stand(monkeypatch, 2026, 12, 27, h, mi)
        clock = {"ts_utc": str(t), "server_time": str(C.server_now(g, t))}
        _status(g, build=build, **clock, **kw)
        _fwd_status(g, **clock, **kw)
        asyncio.run(w.tick())
        return [e["text"] for e in _drain(w)]
    assert told(22, 6, **bad) + told(22, 8, **bad) + told(23, 4, **bad) == []     # Monday 07:06 to 08:04 in Japan
    first = told(23, 6, **bad) + told(23, 8, **bad)                                # it lasts in an open market: a fault
    assert len(first) == 2 and all(words in x for x in first) and told(23, 10, **bad) == []
    assert [x[0] for x in told(23, 12)] == ["✅", "✅"]


ONE = {"positions": "1", "pos": "78001:buy:0.01:2650.10:2643.00:2664.00:120.00:1"}


def test_a_rest_before_the_opening_is_no_delay_until_gold_trades(tmp_path, root, monkeypatch):
    """(2026-12-26) 休む at 07:30 with a position that may stay over the night: the alarm came two minutes later, with the
    advice to close it by phone, which cannot work in a closed market."""
    _stand(monkeypatch, 2026, 12, 29, 22, 30)                                    # Wednesday 07:30 in Japan
    g, w, build = _hosts(tmp_path, root)
    g["server_time"] = "eet"
    C.rest(g, time.time() + 4 * 3600)

    def told(h: int, mi: int) -> list[str]:
        t = _stand(monkeypatch, 2026, 12, 29, h, mi)
        clock = {"ts_utc": str(t), "server_time": str(C.server_now(g, t))}
        _status(g, build=build, **clock, **ONE, manual_window="1", control=str(C.read_control(g)["id"]))
        _fwd_status(g, **clock)
        asyncio.run(w.tick())
        return [e["text"] for e in _drain(w) if "残っています" in e["text"]]
    assert told(22, 33) == told(23, 4) == told(23, 6) == []
    text, = told(23, 8)                                                          # three minutes after the opening
    assert "休み（決済して休む）に入って" in text and "出し直しています" in text


@pytest.mark.parametrize("by", ["全停止", "自動停止"])
def test_a_position_that_stays_open_under_a_stop_is_told(tmp_path, root, monkeypatch, by):
    """(2026-12-26) Only a rest and a release window were looked at. Under a stop nobody heard of it, and the alert of
    an automatic one said that everything was closed."""
    monkeypatch.setattr(C, "opened", lambda limits, now: 0.0)           # long ago, also when the tests run at 08:06
    g, w, build = _hosts(tmp_path, root)

    def tick(**kw) -> list[str]:
        clock = {"server_time": str(C.server_now(g))}
        _status(g, build=build, killed="1", **clock, **kw)
        _fwd_status(g, **clock)
        asyncio.run(w.tick())
        return [e["text"] for e in _drain(w)]
    p = L.live_kill_path(g) if by == "全停止" else L.host_dir(g) / "halt_123.txt"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("week_loss: -8100 this week (-8.1% of 100000)\t2026.12.24 13:31:00\n", encoding="utf-8")
    first = tick(**ONE)                                                          # it is being closed
    assert not any("残っています" in x for x in first)
    if by == "自動停止":
        assert any("建玉をすべて閉じています（残り 1 件）。新規も止めています。" in x for x in first)
    began = time.time() - 330
    os.utime(p, (began, began))
    text, = tick(**ONE)
    assert text.startswith(f"🛑 GOLD 本番: {by}してから 5 分たちましたが、建玉 1 件が残っています") and "出し直しています" in text
    assert tick(**ONE) == [] and tick() == ["✅ GOLD 本番: 残っていた建玉は閉じました"]


def test_an_automatic_stop_that_closed_everything_says_so(tmp_path, root):
    g, w, build = _hosts(tmp_path, root)
    _fwd_status(g)
    halt = "week_loss: -8100 this week (-8.1% of 100000)"
    _status(g, build=build, killed="1", halt=halt)                                # its file comes a moment later
    asyncio.run(w.tick())
    text, = [e["text"] for e in _drain(w)]
    assert "自動停止しました: 今週の損失が上限を超えました" in text and "\n建玉をすべて閉じ、新規も止めています。" in text
    (L.host_dir(g) / "halt_123.txt").write_text(f"{halt}\t2026.12.24 13:31:00\n", encoding="utf-8")
    asyncio.run(w.tick())
    assert _drain(w) == []                                                        # the same one


# ---------------------------------------------------------------- a broken settings file
@pytest.fixture
def configured(tmp_path, root) -> dict:
    """The settings of a PC with a live account whose EA runs; config/fx.yaml is there."""
    cfg, g = _live_cfg(tmp_path, root)
    cfg["bridges"] = {"xm_demo": {"terminal": str(tmp_path / "STD" / "terminal64.exe"), "port": 2001}}
    (root / "config" / "fx.yaml").write_text(yaml.safe_dump(cfg), encoding="utf-8")
    L.update_live_host(g, root, launcher=FakeLauncher(root, tmp_path / "common"), force=True)
    _status(g, build=L.live_state(root)["build_id"])
    return g


def _tick(w: GoldWatch) -> list[str]:
    for since in w.state.get("since", {}):
        w.state["since"][since] -= 120
    asyncio.run(w.tick())
    return [e["text"] for e in _drain(w)]


def test_a_broken_settings_file_does_not_end_the_watch(root, configured):
    """2026-12-25: a typo in config/fx.yaml switched off every check of the live account without a word."""
    w, p = _watch(root), root / "config" / "fx.yaml"
    good = p.read_text(encoding="utf-8")
    assert _tick(w) == [] and w._gold_settings()["live"]["terminal"] == configured["live"]["terminal"]
    p.write_text("gold: [", encoding="utf-8")
    assert _tick(w) == []                                                        # it may be written just now
    text, = _tick(w)
    assert text.startswith("⚠ GOLD の設定ファイル config/fx.yaml を読めません。本番の EA には影響しません。")
    assert "監視は、最後に読めた設定で続きます。「全停止」も使えます。" in text and AT_PC in text
    assert "詳細（英語）: ParserError" in text
    w = _watch(root)                                                             # also when ops starts now
    _status(configured, ts_utc="1790000000")
    text, = _tick(w)
    assert "本番の EA の状態が" in text and _tick(w) == []
    assert not [k for k, inc in w.failures.by_key.items() if inc.start]          # no check fails for the same reason
    p.write_text(good, encoding="utf-8")
    assert _tick(w) == ["✅ GOLD の設定ファイルを読めるようになりました"] and _tick(w) == []


def test_a_broken_settings_file_without_an_earlier_one_says_that_nothing_is_watched(root):
    w, p = _watch(root), root / "config" / "fx.yaml"
    assert _tick(w) + _tick(w) == []                                             # a PC without FX
    p.write_text("gold: [", encoding="utf-8")
    text, = _tick(w) + _tick(w)
    assert "監視も「全停止」も、直るまで動きません" in text and "スマホの MT5 アプリ" in text


def test_a_broken_limits_file_is_told_and_the_watch_goes_on(root, configured):
    w, p = _watch(root), root / "config" / "fx_gold_risk_limits.yaml"
    assert _tick(w) == []
    p.write_text("risk_per_trade_pct: 1.0", encoding="utf-8")
    text, = _tick(w) + _tick(w)
    assert "config/fx_gold_risk_limits.yaml を読めません" in text and "監視は続きます。「全停止」も使えます。" in text
    assert not [k for k, inc in w.failures.by_key.items() if inc.start]
    _status(configured, ts_utc="1790000000")
    text, = _tick(w)
    assert "本番の EA の状態が" in text
