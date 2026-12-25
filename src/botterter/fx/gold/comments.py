"""The human's comments in the GOLD Discord channel (human decision 2026-12-20) and in the GOLD app (2026-12-25).

The ops bot stores every message an admin writes in the GOLD channel (state/fx/gold/comments.sqlite, insert-only:
agent/integrity.py restores it after every research run), saves image attachments under
reports/fx_gold/comments/att/ (research agents can look at charts) and links a reply to a bot post with the research
run that wrote it (state/fx/gold/discord_posts.json); a comment from the app names its run itself
(ops/gold_app/actions.py). reports/fx_gold/comments.md lists the open comments and the
recent answers; the GOLD research run must answer every open comment in its 日報 and list the ids it answered in
research/gold_answers.json, which the research wrapper records here after the run.
"""
from __future__ import annotations

import json
import re
import sqlite3
import time
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .settings import paths

SCHEMA = """
create table if not exists comments (
  id integer primary key autoincrement, ts real, message_id text unique, channel_id text, author_id text,
  author text, content text, reply_to text, run_id text, attachments_json text);
create table if not exists answers (
  id integer primary key autoincrement, ts real, comment_id integer, run_id text, summary text,
  unique (comment_id, run_id));
"""
ANSWERS_FILE = "gold_answers.json"
JST = timezone(timedelta(hours=9))
MAX_ATTACHMENT_BYTES = 8 * 1024 * 1024
IMAGE_EXT = (".png", ".jpg", ".jpeg", ".gif", ".webp")


def connect(root: Path | None = None) -> sqlite3.Connection:
    p = paths(root).comments_db
    p.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(p, timeout=30)
    db.row_factory = sqlite3.Row
    db.executescript(SCHEMA)
    return db


@contextmanager
def _db(root: Path | None = None):
    db = connect(root)
    try:
        yield db
        db.commit()
    finally:
        db.close()


# ------------------------------------------------------------------ bot posts -> research runs
def posts_path(root: Path | None = None) -> Path:
    return paths(root).state / "discord_posts.json"


def record_post(message_id, run_id: str | None, kind: str, root: Path | None = None) -> None:
    p = posts_path(root)
    d = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    d[str(message_id)] = {"run_id": run_id, "kind": kind, "ts": time.time()}
    if len(d) > 5000:                                   # keep the newest
        d = dict(sorted(d.items(), key=lambda kv: kv[1]["ts"])[-5000:])
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(d), encoding="utf-8")
    tmp.replace(p)


def run_for_post(message_id, root: Path | None = None) -> str | None:
    p = posts_path(root)
    if not message_id or not p.exists():
        return None
    return (json.loads(p.read_text(encoding="utf-8")).get(str(message_id)) or {}).get("run_id")


# ------------------------------------------------------------------ ingestion (ops bot)
def safe_name(name: str) -> str:
    base = re.sub(r"[^A-Za-z0-9._-]+", "_", name or "file")[:80]
    return base or "file"


def attachment_path(message_id, n: int, filename: str, root: Path | None = None) -> Path | None:
    """Where an attachment is saved, or None for a file that is not an image."""
    if Path(filename or "").suffix.lower() not in IMAGE_EXT:
        return None
    return paths(root).reports / "comments" / "att" / f"{message_id}_{n}_{safe_name(filename)}"


def ingest(message_id, channel_id, author_id, author: str, content: str, reply_to=None,
           attachments: list[str] | None = None, ts: float | None = None, root: Path | None = None,
           run_id: str | None = None) -> int | None:
    """Store one comment (once per message id). Returns its id, or None when it was stored before. run_id: the research
    run it is about; else that of the post it replies to."""
    run_id = run_id or (run_for_post(reply_to, root) if reply_to else None)
    with _db(root) as db:
        try:
            cur = db.execute("insert into comments (ts, message_id, channel_id, author_id, author, content, reply_to, "
                             "run_id, attachments_json) values (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                             (ts or time.time(), str(message_id), str(channel_id), str(author_id), author,
                              content or "", str(reply_to) if reply_to else None, run_id,
                              json.dumps(attachments or [])))
        except sqlite3.IntegrityError:
            return None
        cid = int(cur.lastrowid)
    render(root)
    return cid


# ------------------------------------------------------------------ answers (research wrapper)
def open_comments(root: Path | None = None) -> list[sqlite3.Row]:
    with _db(root) as db:
        return db.execute("select * from comments where id not in (select comment_id from answers) order by id"
                          ).fetchall()


def record_answers(run_id: str, root: Path | None = None) -> dict:
    """Record the ids the research run says it answered (research/gold_answers.json), then remove the file.
    Accepts {"answered": [ids]} or {"answered": [{"id": n, "summary": "..."}]} or a bare list."""
    p = paths(root).root / "research" / ANSWERS_FILE
    out = {"recorded": [], "unknown": [], "error": None}
    if not p.exists():
        return out
    try:
        raw = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        out["error"] = f"{ANSWERS_FILE} is not JSON: {e}"
        return out
    items = raw.get("answered", []) if isinstance(raw, dict) else raw
    with _db(root) as db:
        known = {int(r[0]) for r in db.execute("select id from comments")}
        for it in items if isinstance(items, list) else []:
            cid, summary = (it.get("id"), it.get("summary", "")) if isinstance(it, dict) else (it, "")
            try:
                cid = int(cid)
            except (TypeError, ValueError):
                out["unknown"].append(cid)
                continue
            if cid not in known:
                out["unknown"].append(cid)
                continue
            try:
                db.execute("insert into answers (ts, comment_id, run_id, summary) values (?, ?, ?, ?)",
                           (time.time(), cid, run_id, str(summary)[:500]))
                out["recorded"].append(cid)
            except sqlite3.IntegrityError:
                pass
    p.unlink(missing_ok=True)
    render(root)
    return out


# ------------------------------------------------------------------ comments.md
def _jst(ts: float) -> str:
    return datetime.fromtimestamp(ts, tz=JST).strftime("%Y-%m-%d %H:%M")


def render(root: Path | None = None, recent_days: int = 14) -> Path:
    with _db(root) as db:
        rows = db.execute("select * from comments order by id").fetchall()
        ans: dict[int, list[sqlite3.Row]] = {}
        for a in db.execute("select * from answers order by id"):
            ans.setdefault(int(a["comment_id"]), []).append(a)
    since = time.time() - recent_days * 86400
    open_, done = [r for r in rows if int(r["id"]) not in ans], [r for r in rows if int(r["id"]) in ans]
    lines = ["# GOLD チャンネルのコメント", "",
             "人間が Discord の GOLD チャンネルか GOLD アプリで書いたコメントです（ボットが記録。研究エージェントは書き換えられません）。"
             "GOLD 研究は **未回答のすべて** に日報の「コメントへの回答」で答え、答えた id を `research/gold_answers.json` に"
             '`{"answered": [{"id": 12, "summary": "一行の要約"}]}` の形で書きます。', "",
             f"## 未回答（{len(open_)} 件）", ""]

    def block(r, answered: list | None = None) -> list[str]:
        head = f"### #{r['id']} {_jst(r['ts'])} {r['author']}"
        if r["run_id"]:
            head += f"（研究 {r['run_id']} への返信）"
        out = [head, "", *(f"> {ln}" if ln else ">" for ln in (r["content"] or "").splitlines() or [""])]
        for a in json.loads(r["attachments_json"] or "[]"):
            out.append(f"- 添付: `{a}`")
        for a in answered or []:
            out.append(f"- 回答: 研究 {a['run_id']}（{_jst(a['ts'])}）{a['summary'] or ''}")
        return out + [""]

    for r in open_:
        lines += block(r)
    if not open_:
        lines += ["(なし)", ""]
    recent = [r for r in done if max(a["ts"] for a in ans[int(r["id"])]) >= since]
    lines += [f"## 最近の回答済み（{recent_days} 日以内、{len(recent)} 件）", ""]
    for r in recent:
        lines += block(r, ans[int(r["id"])])
    p = paths(root).reports / "comments.md"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return p
