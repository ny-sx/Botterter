"""The manual of the GOLD EA lane's Discord channels (human request 2026-12-24): what arrives in each channel and what
a human can do there, in a channel of its own (DISCORD_CHANNEL_GOLD_MANUAL).

- The text is here. Who changes a channel, a button or a command changes it in the same commit:
  tests/test_fx_gold_manual.py compares the two. Limits and other settings that change are not repeated here: the panel
  and the posts show them.
- ops posts it once at its start. Later starts edit the same messages, and only when the text changed, so the channel
  holds the manual once and in order. Their ids are kept in state/gold_manual.json; no other message is ever touched.
- Channels are mentioned by id: Discord shows their real names. Where the posts of a channel that is not set go instead
  is asked from discord_bot.route.
"""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import discord

from ..config import PROJECT_ROOT
from ..fsutil import read_json, write_json
from .alerts import explain
from .discord_bot import route

log = logging.getLogger(__name__)
STATE = PROJECT_ROOT / "state" / "gold_manual.json"

# key of the bot's ch_ids: (the kind of event that goes there, its name while the channel is not set)
CHANNELS = {
    "gold": ("daily", "研究"),
    "gold_backtest": ("backtest", "バックテスト"),
    "gold_gate": ("gate", "ゲート"),
    "gold_forward": ("forward", "フォワード"),
    "gold_strategy": ("strategy", "モジュールの一覧"),
    "gold_approvals": ("gold_candidate", "承認"),
    "gold_ops": ("gold_live", "本番の操作"),
    "gold_results": ("gold_result", "本番の戦績"),
}

# One Discord message each. A line that ends with a backslash goes on in the next one.
PAGES = ("""
# 📖 GOLD EA の説明書
GOLD の自動売買について、チャンネルごとに **何が届くか** と **何ができるか** をまとめています。\
仕組みが変わると、bot がこの説明も書き換えます。

**売買ルールが本番に出るまで**
1. **研究**: AI が売買ルール（モジュール。「戦略」とも書きます）を考え、過去の値動きで試します → {gold}\
（テスト 1 回ごとの結果は {gold_backtest}）
2. **ゲート**: 研究に見せていない期間も使って、合否を機械的に決めます → {gold_gate}
3. **フォワード**: 合格したものを、デモ口座で今の相場に出します → {gold_forward}
4. **承認**: デモでも条件を満たしたものを本番に出すか、あなたが決めます → {gold_approvals}
5. **本番**: 実際のお金で取引します → 操作と警報は {gold_ops}、成績は {gold_results}

モジュールごとの今の段階は {gold_strategy} に出ます。

**あなたが操作するのは 3 か所**
- {gold}: 意見や質問を書く。判断待ちに答える
- {gold_approvals}: 本番に出すかを決める
- {gold_ops}: 本番を止める・再開する・休ませる

同じことは、あなた専用の GOLD アプリ（iPhone・PC）からもできます。

-# ボタン・コマンド・{gold} への書き込みが効くのは、bot に登録した管理者だけです。
""", """
## 🧠 {gold}
**届くもの**
- 📓 研究の日報。研究は毎日 1 時・13 時・19 時に始まり、30〜60 分ほどで届きます。本文は添付ファイルです
- ▶ ⏹ デモ口座に入ったモジュールと、外れたモジュール
- ⚠ 🚫 研究やデモ口座の不具合、無効になったモジュール（本番の不具合は {gold_ops}）
- 🔧 プログラムの自動修正の提案
- ❓ あなたの判断待ち

**できること**
- **意見や質問を書く**: このチャンネルにふつうに書き込みます。✅ が付けば受け付け済みです。次の研究が、日報の\
「コメントへの回答」で答えます。ある日報について書くときは、その投稿に返信してください。チャートなどの画像も\
送れます（png・jpg・gif・webp、8 MB まで）
- **🔧 のボタン**: 「Merge」で修正を取り込みます（テストは合格済み。必要な再起動も自動）。「Discard」で捨てます。\
研究の実行中は取り込めないので、終わってから押し直してください
- **❓ のボタン**: 選択肢を 1 つ押します。合うものがなければ「その他（答えを書く）」、答える必要がなければ「不要」。\
選択肢のない質問は「解決済み」で閉じます。答えは次の研究と自動修正が読みます

⚠ ここに「止めて」と書いても、取引は止まりません。止めるときは `/gold_stop` です。
""", """
## ✅ {gold_approvals}
**届くもの**
- 🔔 デモ口座で条件を満たしたモジュールを、本番に出すかどうかの質問。デモの成績、1 回のリスク、試用期間のルールも\
書いてあります。条件は、必要な日数に達した日と、その後 10 営業日ごと（長く続いているものは 20 営業日ごと）に調べます

- 🔔 本番の控えが定期点検でプラスに戻ったとき、本番に戻すかどうかの質問

**できること**
- **「本番に戻す」**: 控えを、ゲートなしで本番に戻します。押さなければ控えのままです
- **「本番に昇格」**: 15 分おきの自動処理が、本番の EA に組み込みます。本番に建玉がある間は、決済されるまで\
待ちます。組み込まれると {gold_ops} に 🟢 が届きます
- **「見送り」**: 本番に出さず、デモからも外します。戻すにはゲートからやり直しです

**知っておくこと**
- 押すまで、本番には何も起きません。デモはその間も続きます（成績が大きく崩れると、デモから外れて質問も無効になります）
- 本番で同時に動かすのは 3 本までです（組み込み待ちも数えます）。4 本目を昇格するときは、先に 1 本外します
- 本番のモジュールと取引がほぼ同じものは、昇格できません。入れ替えるなら、先に本番のほうを外します
- 昇格をやめるときは、{gold_ops} の「モジュールを外す」です。組み込みを待っている間でも外せます
- リハーサル中に押した昇格は、リハーサルが終わってから本番に入ります
""", """
## 🕹 {gold_ops}
**届くもの**
- 📌 操作パネル。ピン留めした 1 つの投稿で、2 分ごとに新しくなります（状態、残高、損失の上限まで、建玉、\
モジュール、次の指標）
- ⛔ ⚠ 本番の警報（自動停止、MT5 の停止や切断、閉じられない建玉など）。直ったときも知らせます
- 🟢 ⏹ 本番に入ったモジュールと、外れたモジュール（成績が基準を割ると、自動で外れます）
- 🔁 定期点検の結果。本番に入ってから 20 営業日ごとに、デモの直近 13 週を合計します。マイナスなら本番から外れて控えに\
回り、デモは続きます

**パネルのボタン**
- 「本番を全停止」: 全部決済して、新規も止めます。**確認なしで、すぐ EA に指示を出します**
- 「再開」: 止まっている理由を見て「再開する」を押します。全停止・自動停止・新規の停止・休みをまとめて解除します
- 「新規だけ止める」: 今の建玉は残します。戻すときは「新規の停止を解除」
- 「イベントを登録」: 日本時間の日時（`12/26 23:30`）、前後の分（`30/60` なら 30 分前から 60 分後まで）、名前を\
入れます。その間は建玉も新規もなし
- 「MT5 を再起動」: 本番の MT5 を起動し直します。PC にログオンしている間だけ動きます

**パネルの選択欄**
- 「今すぐ決済して休む」: 1 時間・4 時間・翌営業日まで。時刻が来ると自動で再開します。市場が閉まっていれば、開いたときに\
決済します
- 「モジュールを外す」: 確認のあと、その 1 本だけ決済して止めます。戻すにはゲートからやり直しです（リハーサル中は、\
リハーサルから外れるだけです）
- 「予定・休みを取り消す」: 登録したイベントや休みをやめます

**コマンド**（どのチャンネルでも使えます）
- `/gold_stop`: 「本番を全停止」と同じです。**確認なしです**
- `/gold`: 操作パネルを出し直します
- `/gold_app`: GOLD アプリ用のコードを出します（10 分間有効）。端末の登録と、暗証番号の変更に使います。アプリの\
アドレスも出ます。スマホをなくしたら、`remove_all` を True にして全部の端末を解除します

**通知に付くボタン**
- 自動停止の通知: 「再開」
- 組み込みの通知: 「このモジュールを外す」（**確認なし**）と「本番を全停止」

操作が EA に効いたかどうかは、60 秒以内に返信します（MT5 の再起動は数分）。🧪 が付いている間はリハーサル\
（デモ口座での練習）で、本番のお金は動きません。
""", """
## 👀 見るだけのチャンネル
### {gold_backtest}
研究が試したテストの結果が、1 回ごとにグラフと明細つきで届きます。🟢 プラス、🔴 マイナス、🟡 円と R で符号が違う、\
⚪ 取引なし、⚠ 実行できず。ここでプラスでも、まだ採用ではありません。
### {gold_gate}
ゲートの合否と、その理由が届きます。✅ なら自動でデモ口座に入り、❌ ならそこで終わりです。合格には「強い合格」「標準」\
「弱い合格」があり、強いほど短い期間で本番候補になれます。
🙏 手動テストの依頼が来たときだけ、操作があります。投稿にある PC のフォルダの手順（README.md）でテストし、\
PC の `C:\\claude\\botterter` で `.venv\\Scripts\\botterter.exe fx gold import <ジョブ番号>` を実行してください。
### {gold_forward}
デモ口座の成績が、研究が終わるたびに届きます。モジュールごとの損益と決済の回数、次に本番候補かどうかを調べる日です。\
候補の条件と、外れる条件は、投稿の最後にあります。
「短期枠」は、今の相場に合わせて作り、デモだけで最長 13 週動かすモジュールです（5 本まで）。本番には出ません。組み込み・4 週ごとの\
点検・終了は {gold} に届き、いまの様子は GOLD アプリの「フォワード」で見られます。
### {gold_strategy}
ゲートに送ったモジュールの一覧と今の段階が、研究が終わるたびに届きます。不合格や終了したものは本数だけです。
### {gold_results}
本番の成績です。朝の投稿は 7 時ごろ（夏は 6 時ごろ）です。
- 📊 日報: 取引日の翌朝。金曜の分は土曜の朝
- 📈 週報: 土曜の朝。グラフと全取引の表つき
- 🗓 月報: 月の最後の取引日の翌朝。グラフと全取引の表つき

「リハーサル（デモ口座）」とあるものは練習の成績です。
-# R は、損切りになったときの損失を 1 とした単位です。+2R は、その 2 倍の利益です。
""", """
## ⚡ こんなときは
- **とにかく止めたい** → `/gold_stop`（どのチャンネルでも）
- **「まだ効いていません」と返ってきた** → 返信にある理由を見ます。建玉が残っていれば、スマホの MT5 アプリで EA が取引\
している口座（リハーサル中は 2 つ目のデモ口座）を開き、「トレード」で建玉を左にスワイプして決済します
- **自動停止になった** → 原因を見てから、{gold_ops} の「再開」。損失の上限は、再開した時点から数え直します
- **要人の発言などに備えたい** → {gold_ops} の「イベントを登録」。急ぐなら「今すぐ決済して休む」
- **1 本だけ止めたい** → {gold_ops} の「モジュールを外す」
- **操作パネルが見つからない** → `/gold`
- **出金したい** → 「本番を全停止」→ 建玉 0 件を確かめる → 出金 → パネルの残高が減ったのを確かめる → 「再開」。\
止めずに出金すると、損失と見分けられずに自動停止することがあります
- **PC が再起動した** → PC にログオンします。MT5 は 15 分以内に自動で起動します
- **Healthchecks.io から知らせが来た** → PC・回線・bot・MT5 のどれかが止まっています。建玉があればスマホの MT5 アプリで\
（リハーサル中は 2 つ目のデモ口座を開いて）確かめ、PC に行けたらログオンします
- **研究に頼みたい・聞きたい** → {gold} に書き込みます

**GOLD には効かないコマンド**
- `/kill` `/resume` `/status` `/registry` `/live_test`: Hyperliquid 用
- `/eq_status` `/eq_kill` `/eq_resume`: 株用

-# 入金・出金・PC の再起動・リハーサルのくわしい手順: PC の wiki/markets/gold_live_runbook.md
""")


def place(key: str, ch_ids: dict[str, int]) -> str:
    """The channel of these posts. While it is not set: its name and where the posts go now."""
    kind, name = CHANNELS[key]
    to = route({"domain": "gold", "kind": kind}, ch_ids)
    if to == key:
        return f"<#{ch_ids[key]}>"
    return f"{name}（専用チャンネルは未設定。" + (f"<#{ch_ids[to]}> に届きます）" if to else "投稿されません）")


def pages(ch_ids: dict[str, int]) -> list[str]:
    at = {key: place(key, ch_ids) for key in CHANNELS}
    return [p.strip().format(**at) for p in PAGES]


async def show(bot: Any, path: Path = STATE) -> None:
    """Bring the manual's messages up to date: a changed page is edited, a missing one (new, or deleted by somebody) is
    made up for at the end, a page too many is deleted."""
    cid = bot.ch_ids["gold_manual"]
    ch = bot.get_channel(cid) or await bot.fetch_channel(cid)
    rec, posted = read_json(path), []
    for message_id in rec.get("messages", []) if rec.get("channel") == cid else []:
        try:
            posted.append(await ch.fetch_message(message_id))
        except discord.NotFound:
            log.info("gold manual: message %s was deleted", message_id)

    def save() -> None:
        write_json(path, {"channel": cid, "messages": [m.id for m in posted]})
    want = pages(bot.ch_ids)
    for i, text in enumerate(want):
        if i == len(posted):
            posted.append(await ch.send(text, silent=True))
            save()                                      # at once: a fault in the next page must not post this one again
        elif posted[i].content != text:
            await posted[i].edit(content=text)
    while len(posted) > len(want):
        await posted[-1].delete()
        posted.pop()
        save()


async def keep(bot: Any) -> None:
    """Once per start of ops. Nothing trades here: a manual that cannot be posted is told, and ops goes on."""
    await bot.wait_until_ready()
    try:
        await show(bot)
    except Exception as e:  # noqa: BLE001 - see above
        log.exception("gold manual not posted")
        await bot.events.put({
            "kind": "alert", "domain": "gold", "once": True,
            "text": f"⚠ GOLD の説明書を <#{bot.ch_ids['gold_manual']}> に投稿できませんでした: {explain(e)}\n"
                    "取引には影響ありません。DISCORD_CHANNEL_GOLD_MANUAL の ID と、bot の権限（チャンネルを見る・"
                    "メッセージを送信・メッセージ履歴を読む）を確かめてください。ops の次の起動でもう一度投稿します。"})
