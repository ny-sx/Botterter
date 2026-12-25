"""What the GOLD watch tells the human who is away with a phone (2026-12-25): in Japanese, true in every state, and also
when a fault is over. (The checks themselves: test_fx_gold_live.py, test_fx_gold_lane.py.)"""
from __future__ import annotations

import ast
import asyncio
import inspect
import json
import re
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from gold_helpers import make_root

from botterter.agent import report as REP
from botterter.agent import research as RES
from botterter.fx.gold import cli
from botterter.fx.gold.registry import GoldRegistry
from botterter.fx.gold.settings import paths
from botterter.ops import gold_watch_ja as W
from botterter.ops.gold_watch import GoldWatch

NOW = 1_800_000_000.0
JAPANESE = re.compile("[ぁ-んァ-ヶ一-龠]")


@pytest.fixture
def root(tmp_path):
    return make_root(tmp_path)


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
     "`gold_a` v0441ab は無効になりました。記録のないテストが見つかったためです。デモか本番で動いていれば、そこからも外します"),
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
    ("agent exit=1 subtype=success api_error=429", "研究エージェントがClaude の利用上限で途中終了しました（終了コード 1）"),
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
    ("host: FAILED the forward host does not compile (the old build keeps running): x", ["デモの EA", "前の版のまま", NOT_LIVE]),
    ("host load: FAILED the forward EA still runs fwd-1 (9 modules), not fwd-2 (10 modules, built 0.6 h ago): in the "
     "terminal FWD remove GoldHostFwd from its GOLD# chart and attach it again (Navigator)",
     ["デモの EA", "新しい版を読み込んでいません", NOT_LIVE, AT_PC, "GoldHostFwd"]),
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
    assert "FAILED" not in ja and "terminal " not in ja and "だけで" not in ja


def test_every_step_of_the_worker_has_its_words():
    """Any step can end in `FAILED <the error>`. A new step in fx/gold/cli.py without words is found here."""
    steps = re.findall(r'\("([a-z0-9 ]+)", lambda', inspect.getsource(cli.worker))
    assert len(steps) == 20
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
                     "デモか本番で動いていれば、そこからも外します。\n詳細（英語）: tester journal 1.log: a run of GoldTest_gold_b "
                     "that botterter did not record")


async def test_a_test_by_hand_says_that_the_phone_cannot_do_it(root, tmp_path):
    w = _watch(root)
    with GoldRegistry(root=root) as reg:
        jid = reg.request_gate("gold_y", "aaaaaaaaaaaa", "gold_other", 1, None)
        reg.update_job(jid, "manual", {"manual_reason": "two tester timeouts (x)", "manual_dir": str(tmp_path)})
    await w.check_manual()
    text, = [e["text"] for e in _drain(w)]
    assert AT_PC in text and "急ぎません" in text and "本番にもデモにも影響しません" in text
    assert text.endswith("\n詳細（英語）: two tester timeouts (x)") and f"botterter fx gold import {jid}" in text
