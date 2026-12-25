"""What ops/gold_watch.py tells the human, who may be away with a phone only (2026-12-25), in Japanese: the lines of the
GOLD worker (fx/gold/cli.py, "step: FAILED ..." / "step: NOTICE ..."). A fault says what it means for the live account and
what helps now, and that is true in a rehearsal and while the market is closed, too."""
from __future__ import annotations

from ..agent.report import in_japanese

AT_PC = "PC での作業が要ります（スマホからはできません）"
SAFE = "建玉の損切りと利確は XM のサーバーで効いています。"
NOT_LIVE = "本番の取引には影響しません。"
RESTART = "「MT5 を再起動」（アプリか操作パネル）"
UNKNOWN = "自動処理の一部がうまくいきませんでした。内容は英語の詳細にあります"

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
     f"新しいデモの EA を作れませんでした。前の版のまま動き続けます。{NOT_LIVE}"),
    (r"host: .*", f"デモの EA の作り直しが途中で止まりました。{NOT_LIVE}"),
    (r"host load: FAILED the forward EA still runs .*",
     f"デモの EA が、新しい版を読み込んでいません。{NOT_LIVE}{AT_PC}: フォワード用の MT5 で、GoldHostFwd をチャートから外して付け直します"),
    (r"host load: the forward EA did not run .*",
     f"デモ（フォワード）用の MT5 を再起動できず、EA が新しい版をまだ読み込んでいません。{NOT_LIVE}ワーカーが次の回に、もう一度確かめます"),
    (r"host load: .*", f"デモの EA が新しい版を読み込んだかを確かめられませんでした。{NOT_LIVE}"),
    (r"forward: .*", f"デモの成績の判定ができませんでした。{NOT_LIVE}"),
    (r"comments: .*", f"研究に渡すコメントの一覧を書けませんでした。{NOT_LIVE}"),
    (r"screen: .*", f"1 日 1 回の売買条件の下調べができませんでした。{NOT_LIVE}"),
    (r"old years: FAILED (\S+) v(\S+): no result on the old years .*",
     f"`{{0}}` v{{1}} の古い年の成績を測れませんでした。{NOT_LIVE}"),
    (r"old years: .*", f"古い年の成績を測れませんでした。{NOT_LIVE}"),
)
_TERMINALS_JA = {"forward": "デモ（フォワード）用の", "(collector, calendar)": "データと指標カレンダーを集める"}


def worker_ja(line: str) -> tuple[str, str]:
    """(a FAILED or NOTICE line of the worker in Japanese, the English to show behind it)."""
    return in_japanese(line, _WORKER_JA, _TERMINALS_JA) or (UNKNOWN, line)
