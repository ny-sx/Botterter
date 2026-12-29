"""Texts as the app shows them: without emoji (the human's wish of 2026-12-25: the pages speak in words and line icons),
and in a notification also without Markdown. What goes to Discord keeps its pictures."""
from __future__ import annotations

import re

# emoji and the signs that phones draw as pictures; not arrows, ○ ● ■ ▲ ▼, ✓ ✗ or ★ ☆, which are type
_PICTURE = ("(?:[\U0001F000-\U0001FAFF\u2600-\u2604\u2607-\u2712\u2714-\u2716\u2718-\u27BF\u231A\u231B\u2328\u23CF"
            "\u23E9-\u23FA\u25AA\u25AB\u25B6\u25C0\u25FB-\u25FE\u2B05-\u2B07\u2B1B\u2B1C\u2B50\u2B55\u203C\u2049\u2139"
            "\u3030\u303D\u3297\u3299][\uFE0E\uFE0F\u200D\u20E3]*)+")
_FIRST = re.compile(rf"^([ \t>#*・-]*){_PICTURE}[ \t　]*")
_CELL = {"✅": "✓", "☑": "✓", "✔": "✓", "❌": "✗", "✖": "✗", "⭕": "○"}      # what is said by the sign alone
_MARK = re.compile("([✅☑✔❌✖⭕])\uFE0F?")
_R = re.compile(r"(?<=\d)R(?![A-Za-z0-9])")
_MINUTES = re.compile(r"(\d+)\.\d分")
_REST = re.compile(rf"{_PICTURE}[ \t　]*|[\uFE0E\uFE0F\u20E3]")
# What a post says to a reader on Discord -> what is there in the app (2026-12-26). Only the app's copy is changed.
IN_APP = (
    ("下のボタンで選んでください（どれでもなければ「その他」で答えを書けます）", "下のボタンで選んでください（どれでもなければ「ほかの答えを書く」）"),
    ("下のボタンで閉じてください（答えを残すときは「その他」）", "「解決済みにする」で閉じてください（答えを残すときは「ほかの答えを書く」）"),
    ("この投稿に返信すると、", "日報の画面でコメントを書くと、"),
    ("GOLD 本番の操作パネルを更新できていません", "Discord の操作パネルを更新できていません"),
    ("内容を確認して Merge / Discard を押してください", "取り込むかどうかを選んでください"),
    ("を main にマージしました", "を取り込みました"),
    ("マージできませんでした", "取り込めませんでした"),
    ("マージしていません。", "取り込んでいません。"),
    ("マージを中止しました", "取り込みを中止しました"),
    ("を破棄しました", "は取り込みません"),
    ("☑ 判断項目 ", "☑ 質問 "),
)
# our own posts and answers call a strategy a module; what an AI wrote is left alone, so only those go through this
_MODULE = ("モジュール", "戦略")
_ASKED = re.compile(r"^❓ 人間の判断待ち `[^`]*` \[[^\]]*\]\n")          # the question itself is the next line
REHEARSAL = "🧪 リハーサル: "        # in front of what is told about the live account while a rehearsal runs


class Exact(str):
    """A text that goes out as it is: the diff that is about to be merged, the key of the notifications."""


def sign(text: str) -> str:
    """The picture a post begins with, which says how serious it is ("": none), also behind 「リハーサル: 」."""
    m = re.match(_PICTURE, text.removeprefix(REHEARSAL))
    return m[0].rstrip("\uFE0E\uFE0F\u200D\u20E3") if m else ""


def in_app(text: str, ours: bool = False) -> str:
    """A post or an answer in the app's own words, before it is kept. ours: no word of it is an AI's."""
    text = _ASKED.sub("❓ ", text)
    if ours:
        text = text.replace(*_MODULE)
    for there, here in IN_APP:
        text = text.replace(there, here)
    return text


def level(text: str) -> str | None:
    """How serious a post is, for the colour of its mark: stop, fault or nothing."""
    return "stop" if sign(text) in ("🛑", "⛔") else "fault" if sign(text) in ("⚠", "🚫", "📵") else None


def words(text: str) -> str:
    """Without emoji. The one that a text begins with goes with the space behind it: its line says the same in words.
    After that ✅ and ❌ become ✓ and ✗, which are not pictures: in a table, and in a list, where the sign alone says
    which condition failed (2026-12-25). A figure stands apart from its R, and minutes have no decimals: the posts
    and the records write both without a space."""
    text = _FIRST.sub(r"\1", text)
    text = _MINUTES.sub(r"\1 分", _R.sub(" R", text))
    return _REST.sub("", _MARK.sub(lambda m: _CELL[m[1]], text))


def plain(text: str) -> str:
    """A post's text for a notification: neither emoji nor Markdown."""
    text = re.sub(r"^\s*(?:-#|#{1,6}|>)\s*", "", words(text), flags=re.M)
    text = re.sub(r"\*\*|`", "", text)          # of a fence only the ``` goes: the word behind it can be the reason
    return re.sub(r"\n{2,}", "\n", re.sub(r"[ \t　]+", " ", text)).strip()
