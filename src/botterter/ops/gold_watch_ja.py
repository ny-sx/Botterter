"""What ops/gold_watch.py tells the human, who may be away with a phone only (2026-12-25), in Japanese: a fault and its
end (TOLD), and the lines of the GOLD worker (fx/gold/cli.py, "step: FAILED ..." / "step: NOTICE ..."). A fault says
what it means for the live account and what helps now; it must be true in a rehearsal and in a closed market, too."""
from __future__ import annotations

import logging
import time
from datetime import datetime
from pathlib import Path

from ..agent.report import in_japanese
from ..fx.gold import control as C
from ..fx.gold.settings import LIMITS_FILE, load_gold_limits, load_gold_settings
from ..fx.settings import SETTINGS_FILE
from .alerts import clean_text

log = logging.getLogger(__name__)

AT_PC = "PC での作業が要ります（スマホからはできません）"
SAFE = "建玉の損切りと利確は XM のサーバーで効いています。"
NOT_LIVE = "本番の取引には影響しません。"
RESTART = "「MT5 を再起動」（アプリか操作パネル）"
UNKNOWN = "自動処理の一部がうまくいきませんでした。内容は英語の詳細にあります"

_NO_RATE = ("が、損切りのときの損失額を円に換算できません（ドル円のレートが無い）。ロットを決められないので、新規エントリーを見送って"
            "います。")
_SHOW_RATE = f"続くときは、{AT_PC}: {{0}}の MT5 の「気配値表示」に USDJPY を表示します。"
# what GoldWatch keeps under this key while it lasts: (what is told once, what is told when it is over)
TOLD = {
    "live_portable": (
        "⚠ GOLD 本番の MT5 が /portable なしで起動されています（pid {pids}）。作った本番の EA がこの MT5 には届かないので、EA は動いて"
        f"いないか、古いままです。{SAFE}{RESTART}で起動し直せます。そのあとログインが切れていたら、{AT_PC}: "
        "`\"{exe}\" /portable` で起動し、ログインします（パスワードを保存）。",
        "✅ GOLD 本番: /portable なしの MT5 は、もう動いていません"),
    "live_load": (
        f"⚠ GOLD 本番の EA が、新しい版をまだ読み込んでいません。前の版のまま動いています。{SAFE}{RESTART}で読み込めます。変わらなければ、"
        f"{AT_PC}: 本番の MT5 で GoldHostLive をチャートから外して付け直します（ナビゲーター > エキスパートアドバイザ > Botterter > "
        "Gold）。\n詳細（英語）: {detail}",
        "✅ GOLD 本番の EA が、新しい版を読み込みました"),
    "live_stale": ("⚠ GOLD 本番の EA の{what}。{why}", "✅ GOLD 本番の EA が戻りました"),
    "live_algo": (
        f"⚠ GOLD 本番の MT5 で自動売買（アルゴリズム取引）がオフです: EA は注文も決済も出せません。{SAFE}オンに戻すには、{AT_PC}。{C.PHONE}",
        "✅ GOLD 本番の MT5 の自動売買がオンに戻りました"),
    "live_conn": (
        f"⚠ GOLD 本番の MT5 がサーバーに接続していません。つながるまで、EA は注文も決済も出せません。{SAFE}つながれば自動で続きます。"
        f"長く続くときは、{RESTART}を試してください。",
        "✅ GOLD 本番の MT5 がサーバーにつながりました"),
    "live_news": (
        "⚠ GOLD 本番の EA が経済指標カレンダーを読めないため、新規エントリーを止めています。指標の前の自動決済も、動かないことがあります。"
        f"{SAFE}読めるようになれば自動で再開します。大事な指標の前は、「イベントを登録」で時間帯を足せます。",
        "✅ GOLD 本番の EA がカレンダーを読めるようになりました（この理由での新規の停止は終わりです）"),
    "live_price": (f"⚠ GOLD 本番の EA {_NO_RATE}{SAFE}{_SHOW_RATE.format('本番')}",
                   "✅ GOLD 本番の EA が損失額を円に換算できるようになりました（この理由での新規の停止は終わりです）"),
    "live_demo": ("ℹ GOLD 本番ホスト EA がデモ口座（{login}）で動いています", "ℹ GOLD 本番ホスト EA がリアル口座で動いています"),
    "fwd_stale": (f"⚠ GOLD フォワード用ホスト EA の{{what}}。フォワードの取引は止まっています（営業日は数え続けます）。{NOT_LIVE}{{why}}",
                  "✅ GOLD フォワード用ホスト EA が、また動いています"),
    "fwd_algo": (f"⚠ GOLD フォワード用の MT5 で自動売買（アルゴリズム取引）がオフです。フォワードの EA は発注できません。"
                 f"{NOT_LIVE}オンに戻すには、{AT_PC}。",
                 "✅ GOLD フォワード用の MT5 の自動売買がオンに戻りました"),
    "fwd_conn": (f"⚠ GOLD フォワード用の MT5 がサーバーに接続していません。つながるまで、フォワードの EA は発注できません。{NOT_LIVE}"
                 "つながれば自動で続きます。",
                 "✅ GOLD フォワード用の MT5 がサーバーにつながりました"),
    "fwd_news": (f"⚠ GOLD フォワード用の EA が経済指標カレンダーを読めないため、新規エントリーを止めています。{NOT_LIVE}"
                 "読めるようになれば自動で再開します。",
                 "✅ GOLD フォワード用の EA がカレンダーを読めるようになりました（この理由での新規の停止は終わりです）"),
    "fwd_price": (f"⚠ GOLD フォワード用の EA {_NO_RATE}{NOT_LIVE}{_SHOW_RATE.format('フォワード用')}",
                  "✅ GOLD フォワード用の EA が損失額を円に換算できるようになりました（この理由での新規の停止は終わりです）"),
    "settings": ("⚠ GOLD の設定ファイル config/{file} を読めません。本番の EA には影響しません。{go_on}"
                 f"ほかの操作と自動処理は、直るまで動かないことがあります。直すには、{AT_PC}。\n詳細（英語）: {{detail}}",
                 "✅ GOLD の設定ファイルを読めるようになりました"),
    "heartbeat": (f"⚠ GOLD 本番の死活監視が働いていません: healthchecks.io に、設定した URL（HEALTHCHECK_URL_GOLD）のチェックが"
                  f"ありません。PC が落ちても知らせが届かない状態です。{NOT_LIVE}直すには、{AT_PC}。",
                  "✅ GOLD 本番の死活監視が働くようになりました"),
    "worker": ("⚠ GOLD の自動処理（ワーカー）が {age:.0f} 分動いていません。ゲート、デモの成績の判定、昇格した版の本番への組み込み、"
               "落ちた MT5 の起動し直しが止まっています。{why}",
               "✅ GOLD の自動処理（ワーカー）が、また動いています"),
}
# what helps when it stands still although somebody is logged on
HELPS = {
    "worker": f"本番の EA は、ワーカーなしでも動きます。直すには、{AT_PC}: タスク botterter-fx-gold-worker を確かめます。",
    "fwd_stale": f"MT5 が落ちただけなら、ワーカーが次の回に起動し直します。戻らなければ、{AT_PC}: フォワード用の MT5 で、GoldHostFwd を"
                 "チャートに付け直します。",
    "live_stale": f"{SAFE}指標前の決済は動きません。{RESTART}で戻せます。MT5 が落ちただけなら、ワーカーも次の回に起動し直します。"
                  f"戻らなければ、{AT_PC}。",
}

_DOWN = f"EA は止まっています。{SAFE}{RESTART}で、もう一度試せます。ワーカーも次の回にまた試します。それでも動かなければ、{AT_PC}。"
_OLD_LIVE = "前の版のまま動き続けます。昇格した版は、直るまで本番に入りません。"
_WORKER_JA = (
    (r"live terminal: NOTICE .*", "GOLD 本番の MT5 が動いていなかったので、ワーカーが起動しました（再起動・ログオン・クラッシュの後）。"
                                  "ログインと自動売買の状態は、このあとの本番の監視が確認します"),
    (r"live terminal: FAILED the live terminal .* was started (\d+) times, but it does not run .*",
     f"本番の MT5 が落ちていて、{{0}} 回起動しても動きませんでした。{_DOWN}"),
    (r"live terminal: .*", "本番の MT5 が動いているかを確かめられませんでした。EA の動きは、監視が別に確かめています"),
    (r"live eval: FAILED (.*): not stopped on the live host yet: .*",
     f"{{0}} を本番で止める指示を、まだ EA に渡せていません（外す基準に達した版です）。監視が 2 分ごとにやり直します。{SAFE}"),
    (r"live eval: .*", "本番の成績の判定を記録できませんでした。外す基準に達していないかは、監視が 2 分ごとに確かめています"),
    (r"live host: FAILED the live host does not compile .*",
     f"新しい本番の EA を作れませんでした（コンパイルのエラー）。{_OLD_LIVE}{AT_PC}。"),
    (r"live host: FAILED the live host was not compiled .*",
     f"新しい本番の EA を作れませんでした。{_OLD_LIVE}ワーカーが次の回にまたやり直します。"),
    (r"live host: .* was started (\d+) times and does not run .*",
     f"新しい本番の EA を作って MT5 を閉じたあと、{{0}} 回起動しても動きませんでした。{_DOWN}"),
    (r"live host: .* compiled with .*FAILED .*",
     f"新しい本番の EA はできましたが、MT5 を再起動できませんでした。{RESTART}で読み込めます。EA が動いているかは、本番の監視が確かめています"),
    (r"live host: .*", "本番の EA の作り直しが途中で止まりました。昇格した版は、直るまで本番に入りません"),
    (r"terminals: NOTICE the (?:\S+ )?(forward|\(collector, calendar\)|\S+) terminal was not running .*",
     f"GOLD の{{0}} MT5 が動いていなかったので、ワーカーが起動しました。{NOT_LIVE}"),
    (r"terminals: FAILED the (?:\S+ )?(forward|\(collector, calendar\)|\S+) terminal .* started (\d+) times, but .*",
     f"{{0}} MT5 が落ちていて、{{1}} 回起動しても動きませんでした。{NOT_LIVE}ワーカーが次の回にまた試します"),
    (r"terminals: .*", f"デモ用とデータ用の MT5 が動いているかを確かめられませんでした。{NOT_LIVE}"),
    (r"calendar: FAILED .* tester runs wait until it is right",
     "集めた経済指標カレンダーの時刻が合っていません。直るまで、ゲートと研究のテストは待ちます。本番の EA は自分の MT5 のカレンダーを"
     f"使うので、{NOT_LIVE}"),
    (r"calendar: .*", f"集めた経済指標カレンダーを確かめられませんでした。{NOT_LIVE}"),
    (r"early closes: FAILED .* has no day of (\d+): .*",
     f"{{0}} 年の短縮取引の日（早く閉まる日）が、規則の表にありません。足すまで、EA がその日に建玉を持ち越すおそれがあります。{AT_PC}。"),
    (r"early closes: .*", f"短縮取引の日の表を確かめられませんでした。いまの{NOT_LIVE}"),
    (r"tester terminal: FAILED(?P<en>) (テスト用の.*)", f"{{1}}。{NOT_LIVE}"),
    (r"tester terminal: .*", f"テスト用の MT5 の様子を確かめられませんでした。{NOT_LIVE}"),
    (r"taints: .*", f"記録のないテストがないかを調べられませんでした。{NOT_LIVE}"),
    (r"history: .*", f"過去のティックデータを取り込めませんでした。{NOT_LIVE}"),
    (r"m1 bars: .*", f"1 分足を更新できませんでした。{NOT_LIVE}"),
    (r"xm ticks: .*", f"XM のティックデータを保存できませんでした。{NOT_LIVE}"),
    (r"old bars: .*", f"古い年の 1 分足を取り込めませんでした。{NOT_LIVE}"),
    (r"gate: .*", f"ゲートの処理が途中で止まりました。{NOT_LIVE}"),
    (r"evidence: FAILED (\S+) v(\S+): not graded: .*", f"`{{0}}` v{{1}} の強さを判定できませんでした。{NOT_LIVE}"),
    (r"evidence: .*", f"ゲートに合格した版の強さを判定できませんでした。{NOT_LIVE}"),
    (r"host: FAILED the forward host .* \(the old build keeps running.*",
     f"新しいフォワードの EA を作れませんでした。前の版のまま動き続けます。{NOT_LIVE}"),
    (r"host: .*", f"フォワードの EA の作り直しが途中で止まりました。{NOT_LIVE}"),
    (r"host load: FAILED the forward EA still runs .*",
     f"フォワードの EA が、新しい版を読み込んでいません。{NOT_LIVE}{AT_PC}: フォワード用の MT5 で、GoldHostFwd をチャートから外して"
     "付け直します"),
    (r"host load: the forward EA did not run .*",
     f"デモ（フォワード）用の MT5 を再起動できず、EA が新しい版をまだ読み込んでいません。{NOT_LIVE}ワーカーが次の回に、もう一度確かめます"),
    (r"host load: .*", f"フォワードの EA が新しい版を読み込んだかを確かめられませんでした。{NOT_LIVE}"),
    (r"forward: .*", f"デモの成績の判定ができませんでした。{NOT_LIVE}"),
    (r"comments: .*", f"研究に渡すコメントの一覧を書けませんでした。{NOT_LIVE}"),
    (r"screen: .*", f"1 日 1 回の売買条件の下調べができませんでした。{NOT_LIVE}"),
    (r"old years: FAILED (\S+) v(\S+): no result on the old years .*",
     f"`{{0}}` v{{1}} の古い年の成績を測れませんでした。{NOT_LIVE}"),
    (r"short: .*", f"短期枠の点検ができませんでした。次の回にもう一度試します。{NOT_LIVE}"),
    (r"old years: .*", f"古い年の成績を測れませんでした。{NOT_LIVE}"),
)
_TERMINALS_JA = {"forward": "デモ（フォワード）用の", "(collector, calendar)": "データと指標カレンダーを集める"}


def worker_ja(line: str) -> tuple[str, str]:
    """(a FAILED or NOTICE line of the worker in Japanese, the English to show behind it)."""
    ja, en = in_japanese(line, _WORKER_JA, _TERMINALS_JA) or (UNKNOWN, line)
    return ja.removesuffix("。"), en


def day_limit_ja(g: dict, s: dict, limits: dict | None) -> str:
    """The live EA closed everything because of the day's loss limit, which ends with the EA's day."""
    start, n = float(s.get("day_start_equity") or 0), C.position_count(s)
    loss = float(s.get("equity") or 0) - start
    clock = int(s.get("server_time") or 0) or C.server_now(g)
    end = C.day_end_utc_s(g, limits, clock)
    then = (f"新規は {C.jst_day_text(end)} まで止めています。" if end > C.utc_of(g, clock) else
            "市場が開くと、新規も再開します。")
    return ("⛔ GOLD 本番: 1 日の損失が上限に達しました" + (f"（{loss:+,.0f} 円、{loss / start:+.1%}）" if start > 0 else "")
            + f"。EA が建玉をすべて決済{f'しています（残り {n} 件）' if n else 'しました'}。{then}"
            f"この停止は自動で解け{'ます' if n else 'るので、することはありません'}。")


def broken_settings(root: Path) -> dict[str, str] | None:
    """The settings file that cannot be read now, in the words of TOLD["settings"]; None: all can. No file, and none
    that was ever read, is a PC without FX."""
    from .gold_panel import kept_settings

    for file, load in ((SETTINGS_FILE, load_gold_settings), (LIMITS_FILE, load_gold_limits)):
        try:
            load(root=root)
        except Exception as e:              # noqa: BLE001 - whatever is wrong in it
            kept = kept_settings(root) is not None
            if file == SETTINGS_FILE and not kept and isinstance(e, FileNotFoundError):
                return None
            return {"file": file, "detail": clean_text(f"{type(e).__name__}: {e}"),
                    "go_on": "監視は続きます。「全停止」も使えます。" if file == LIMITS_FILE else
                    "監視は、最後に読めた設定で続きます。「全停止」も使えます。" if kept else
                    f"監視も「全停止」も、直るまで動きません。{C.PHONE}"}
    return None


def logged_off(last_s: float, now: float) -> tuple[str, bool | None]:
    """(That nobody is logged on, "" = somebody is, whether anybody is: None = not known). MT5 and the worker run only
    while somebody is, and after a reboot nobody may be. last_s: their last sign of life (UTC s)."""
    from .pc_state import boot_time, user_logged_on

    try:
        logged_on, boot = user_logged_on(), boot_time(now)
    except Exception:                       # noqa: BLE001 - the alert goes out without the reason
        log.warning("gold watch: the PC's state was not read", exc_info=True)
        logged_on, boot = None, None
    if logged_on is not False:
        return "", logged_on
    since = ""
    if boot is not None and boot > last_s:
        t = datetime.fromtimestamp(boot)
        since = f"PC が {t.month}/{t.day} {t:%H:%M} に再起動しましたが、"
    return f"{since}PC に誰もログオンしていません。", False


def silence(s: dict | None, now: float) -> tuple[str, bool | None]:
    """(What keeps the live EA silent, whether anybody is logged on: None = not known)."""
    nobody, logged_on = logged_off(float((s or {}).get("ts_utc") or 0), now)
    if nobody:
        return (f"{nobody}ログオンすると、15 分以内に GOLD ワーカーが本番の MT5 を起動します。"
                "それまで EA は動きませんが、建玉の損切りと利確は XM のサーバーで効いています（指標前の決済は動きません）。",
                False)
    return "MT5 が落ちているか、GoldHostLive がチャートから外れています。", logged_on


def why_silent(s: dict | None, now: float) -> str:
    """The same for an alert, with what helps."""
    why, logged_on = silence(s, now)
    return why + (f"{AT_PC}。" if logged_on is False else HELPS["live_stale"])


def why_down(key: str, last_s: float) -> str:
    """The same for the worker and the forward demo."""
    nobody, _ = logged_off(last_s, time.time())
    return f"{nobody}ログオンすると、15 分ほどで動き始めます。{AT_PC}。" if nobody else HELPS[key]


def skipped_ja(reason: str) -> str:
    """Why a scheduled research run was left out: agent/research.py user_busy says it in English, for the log."""
    return "PC で Claude Code が使われていたため" if reason.startswith("Claude Code CLI") else reason
