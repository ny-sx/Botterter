"""The weekly review: what it gets, and what of its answer is kept (2026-12-29, from the discussion the human asked for).
Two outputs: the NOTE, which the trader reads (slips in the procedure only, each seen at least three times in four
weeks), and the LEDGER, which only the next review reads (ideas about the market, slips still too rare). The program
checks the limits, the counts and that every record number exists; what does not fit goes to the ledger or is dropped."""
from __future__ import annotations

import re
from datetime import datetime

from . import book, clock

STR = {"type": "string"}
KINDS = {"misread": "数字の読み違い", "stale_price": "古い値段の見落とし", "rule": "決まり違反", "wrong_if": "自分で書いた間違いの条件の無視"}
JA = {"buy": "買い", "sell": "売り", "pass": "見送り", "hold": "続けた", "close": "閉じた", "tighten": "損切りを近づけた"}
# the note is about the procedure: a side, an hour, or a result does not belong there
FORBIDDEN = re.compile(r"買い|売り|ロング|ショート|東京時間|アジア時間|ロンドン|ニューヨーク|午前|午後|\d ?時(?!間)|勝ち|負け|勝率|利益|損益|\d ?R\b", re.ASCII)
NUMBERS_END = "## 入り方の例に対する今の位置"


def _item() -> dict:
    return {"type": "object", "properties": {"kind": {"type": "string", "enum": list(KINDS)}, "text": STR, "refs": {"type": "array", "items": {"type": "integer"}}},
            "required": ["kind", "text", "refs"], "additionalProperties": False}


SCHEMA = {"type": "object", "properties": {"keep": {"type": "array", "items": {"type": "integer"}}, "add": {"type": "array", "items": _item()},
                                           "mistakes": {"type": "array", "items": _item()}, "ideas": {"type": "array", "items": STR}, "changed": STR},
          "required": ["keep", "add", "mistakes", "ideas", "changed"], "additionalProperties": False}


def state(events: list[dict]) -> dict:
    """The note and the ledger as the last good review left them."""
    e = next((e for e in reversed(events) if e["type"] == "lessons" and not e["error"]), None)
    return {k: e[k] if e else [] for k in ("note", "mistakes", "ideas")}


def note_text(events: list[dict]) -> str:
    """What the trader reads."""
    return "\n".join(f"- {KINDS[i['kind']]}: {i['text']}" for i in state(events)["note"]) or "（まだありません）"


def key_numbers(text: str) -> str:
    """The short table of one decision, cut out of exactly what the trader was given: head, levels, last bars."""
    head = text.split(NUMBERS_END)[0].strip()
    rows, name = [], None
    for line in text.splitlines():
        if line.startswith("## "):
            name = line[3:].split("（")[0] if line.endswith("（古い順。最後の行は作りかけ）") else None
            if name:
                rows.append([name])
        elif name and line.strip():
            rows[-1].append(line)
    bars = [f"{r[0]}（{r[1]}）: " + " / ".join(r[2:][-2:]) for r in rows if len(r) > 2]
    return "\n".join([head, *bars])


def numbered(events: list[dict]) -> dict[int, dict]:
    """Record number -> slot line. The record only grows, so a number keeps its meaning."""
    return {n: e for n, e in enumerate(book.slots(events), 1)}


def review_text(events: list[dict], now_ms: int, cut, given) -> tuple[str, set[int]] | None:
    """(what the review reads, the numbers of this week it may name), or None with nothing to review.
    cut: shortens outside text; given(slot): what the trader was given then, or None."""
    when = lambda ms: f"{datetime.fromtimestamp(ms / 1000, clock.JST):%m-%d %H:%M}"
    num = numbered(events)
    of_slot = {e["slot"]: n for n, e in num.items()}
    week = [e for e in book.closed(events) if now_ms - e["exit_ts"] < 7 * clock.DAY_MS]
    seen = {n: e for n, e in num.items() if now_ms - e["slot"] < 7 * clock.DAY_MS and e.get("answer") and e["outcome"] in (*book.ANSWERED, "invalid")}
    if not week and not seen:
        return None
    s = state(events)
    refs = lambda i: "、".join(f"#{r}" for r in i["refs"])
    out = ["## 今のノート", *([f"{k}. {KINDS[i['kind']]}: {i['text']}（{refs(i)}）" for k, i in enumerate(s["note"], 1)] or ["（まだありません）"]),
           "## 今の台帳: 間違い", *([f"- {i['kind']}: {i['text']}（{refs(i)}）" for i in s["mistakes"]] or ["（まだありません）"]),
           "## 今の台帳: 仮説", *([f"- {i}" for i in s["ideas"]] or ["（まだありません）"]), "## 今週終わった取引"]
    for e in week:
        a = num[of_slot[e["id"]]]["answer"]
        out.append(f"- #{of_slot[e['id']]} {when(e['entry_ts'])} {'買い' if e['side'] > 0 else '売り'} {e['entry']:.2f}、損切り {e['stop']:.2f}、利確 {e['target']:.2f}、自信 {a['confidence']}\n"
                   f"  理由: {cut(a['reason'], 300)}\n  間違いと決めた条件: {cut(a['wrong_if'], 200)}\n"
                   f"  結果: {when(e['exit_ts'])} に {e['exit']:.2f}（{e['why']}）、{e['r']:+.2f}R。途中の最高 {e['best_r']:+.2f}R、最低 {e['worst_r']:+.2f}R")
    out.append("## 今週の全部の判断（値段は、その時に渡された値段と、その古さ）")
    for n, e in seen.items():
        a = e["answer"]
        what = JA.get(a.get("action"), "?") + (f"（無効: {cut(e['why'], 120)}）" if e["outcome"] == "invalid" else "")
        extra = "".join([f"、新しい損切り {a['new_stop']}" if a.get("new_stop") else "", f"、根拠 {a['close_basis']}" if a.get("close_basis") else ""])
        out.append(f"- #{n} {when(e['slot'])} {what}{extra}、値段 {e['price']:.2f}（{e['price_age_s'] / 60:.0f} 分前）、主役 {a.get('driver')}: {cut(a['reason'], 200)}")
    out.append("## その時の主な数字（入った回と、自分で閉じた回だけ）")
    for n, e in seen.items():
        if e["outcome"] in ("entry", "close") and (text := given(e["slot"])):
            out.append(f"### #{n}\n{key_numbers(text)}")
    return "\n".join(out), {*seen, *(of_slot[e["id"]] for e in week)}


def settle_review(a: dict, events: list[dict], this_week: set[int], now_ms: int, c: dict) -> dict:
    """{"note", "mistakes", "ideas", "dropped"}: the part of the answer that keeps the rules, and why the rest does not.
    A number counts when it was shown this week, or stood before in the note or the ledger under the same kind."""
    lim, old, num = c["lessons"], state(events), numbered(events)
    recent = {n for n, e in num.items() if now_ms - e["slot"] < lim["window_days"] * clock.DAY_MS}
    known = {k: {r for i in (*old["note"], *old["mistakes"]) if i["kind"] == k for r in i["refs"]} for k in KINDS}
    dropped: list[str] = []

    def clean(i: dict) -> dict:
        may = (this_week | known[i["kind"]]) & recent
        refs = sorted(set(i["refs"]) & may)
        if len(refs) < len(i["refs"]):
            dropped.append(f"{len(i['refs']) - len(refs)} record numbers that do not exist, are too old or are named twice")
        return {"kind": i["kind"], "text": " ".join(i["text"].split()), "refs": refs}

    note = [i for k, i in enumerate(old["note"], 1) if k in a["keep"]]
    texts, back, added = {i["text"] for i in note}, [], 0
    for i in map(clean, a["add"]):
        why = (f"fewer than {lim['min_count']} records" if len(i["refs"]) < lim["min_count"] else
               f"more than {lim['add_per_week']} new items" if added >= lim["add_per_week"] else
               f"more than {lim['note_items']} items" if len(note) >= lim["note_items"] else
               "too long" if len(i["text"]) > lim["item_chars"] else
               "a side, an hour or a result in the text" if FORBIDDEN.search(i["text"]) else
               "already in the note" if i["text"] in texts else None)
        if why:
            dropped.append(f"note item: {why}")
            back.append(i)
            continue
        note.append(i)
        texts.add(i["text"])
        added += 1
    mistakes = []
    for i in [*back, *map(clean, a["mistakes"])]:
        if i["refs"] and i["text"] not in texts and i["text"] not in {m["text"] for m in mistakes}:
            mistakes.append({**i, "text": i["text"][:lim["item_chars"]]})
    ideas = [" ".join(x.split())[:lim["idea_chars"]] for x in a["ideas"] if x.strip()]
    for name, got, most in (("mistakes", mistakes, lim["ledger_mistakes"]), ("ideas", ideas, lim["ledger_ideas"])):
        if len(got) > most:
            dropped.append(f"{len(got) - most} {name} over the limit")
    return {"note": note, "mistakes": mistakes[:lim["ledger_mistakes"]], "ideas": ideas[:lim["ledger_ideas"]], "dropped": dropped}
