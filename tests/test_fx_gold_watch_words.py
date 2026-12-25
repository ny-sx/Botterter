"""What the GOLD watch tells the human who is away with a phone (2026-12-25): in Japanese, true in every state, and also
when a fault is over. (The checks themselves: test_fx_gold_live.py, test_fx_gold_lane.py.)"""
from __future__ import annotations

import ast
import asyncio
import json
import re
from pathlib import Path
from types import SimpleNamespace

import pytest

from gold_helpers import make_root

from botterter.agent import report as REP
from botterter.agent import research as RES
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
    ("TAINTED (a tester run botterter did not record; the gate refuses it): gold_a v0441ab: tester journal 1.log: a run of "
     "GoldTest_gold_a 2026.01.01 .. 2026.02.01 (RunId none) that botterter did not record",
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
    """A new warning in agent/research.py without Japanese words is found here. (The two of the HL runs stay English.)"""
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
