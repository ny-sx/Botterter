"""Auto-fix proposals and the decision queue on Discord (2026-12-19, human decision).

The research wrapper's fixer (agent/fixer.py) records each run in state/autofix/proposals.jsonl. This watch, inside
the ops service, posts it to the domain's channel (HL: approvals, equity / FX: their own channel):

- a tested branch: its diff (computed here from the commit, not taken from the agent) with Merge / Discard buttons.
  The commit is pinned when it is posted (secrets/runtime/autofix_pins.json, which the agent cannot write), so a
  later change to the branch cannot slip into the merge. Merge runs `git merge --no-ff <pinned sha>` in the main
  checkout only when no research run holds the lock, after checking the file policy again. Nothing merges unasked.
- a failed branch (tests, policy, error): a notice, no buttons.
- new questions for the human (decision queue): one message each with a button per option ((a), (b), ...), その他
  (a free-text answer) and 不要; a question without options gets 解決済み instead of option buttons (2026-12-20,
  human request: the choice is recorded and shown under 最近の決定 in reports/decisions.md).

After a merge (2026-12-20, human request) ops pushes main and restarts the processes that keep old code
(ops/post_merge.py: push through the user's scheduled task, NSSM services, MT5 resident tasks, ops itself at a quiet
minute); the results are posted to the same domain's channel.

Outcomes go to state/autofix/outcomes.jsonl, which the next fixer reads (pending / merged / discarded, closed
questions).
"""
from __future__ import annotations

import asyncio
import json
import logging
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path

from ..agent import fixer
from ..config import PROJECT_ROOT, Settings
from . import post_merge

log = logging.getLogger(__name__)

DOMAIN_TAG = {"hl": None, "eq": "moomoo", "fx": "mt5", "gold": "gold", "jp225": "gold", "majors": "gold"}
DOMAIN_JA = {"hl": "HL", "eq": "株", "fx": "FX", "gold": "GOLD", "jp225": "日経225", "majors": "主要通貨"}
APP_DOMAINS = frozenset(k for k, tag in DOMAIN_TAG.items() if tag == "gold")     # answered in the GOLD app too
RESULT_JA = {"tests_failed": "テストに通りませんでした", "rejected_policy": "触れてはいけないファイルを変えていました",
             "error": "途中でエラーになりました"}
LOCK = PROJECT_ROOT / "state" / "agent.lock"
LOCK_MAX_AGE_H = 6
STORE_LOCK = threading.RLock()            # the Merge / Discard buttons run in threads, the watch in the event loop
MERGING = threading.Lock()                # one merge at a time, and no restart of ops in the middle of it


def _runtime_dir() -> Path:
    from .protected import RUNTIME_DIR

    try:
        RUNTIME_DIR.mkdir(parents=True, exist_ok=True)
        probe = RUNTIME_DIR / ".autofix_probe"
        probe.write_text("x", encoding="utf-8")
        probe.unlink()
        return RUNTIME_DIR
    except OSError:                       # not the service (tests, a normal shell): state/ instead
        d = PROJECT_ROOT / "state" / "autofix" / "ops"
        d.mkdir(parents=True, exist_ok=True)
        return d


def _git(args: list[str], timeout: float = 120) -> subprocess.CompletedProcess:
    from ..agent.gitlog import git_exe

    git = git_exe()
    if not git:
        raise RuntimeError("git not found")
    # the ops service runs as LocalSystem: the checkout belongs to the user, so name it safe explicitly
    base = [git, "-c", f"safe.directory={PROJECT_ROOT.as_posix()}", "-c", "user.name=botterter-ops",
            "-c", "user.email=ops@botterter.local"]
    return subprocess.run(base + args, cwd=PROJECT_ROOT, capture_output=True, timeout=timeout)


def _out(r: subprocess.CompletedProcess) -> str:
    return (r.stdout + r.stderr).decode("utf-8", "replace").strip()


def restart_hints(files: list[str], loaded: set[str] | frozenset[str] = frozenset()) -> list[str]:
    return post_merge.restart_hints(files, loaded)


def _lock_held() -> bool:
    return LOCK.exists() and time.time() - LOCK.stat().st_mtime < LOCK_MAX_AGE_H * 3600


def _append_outcome(rec: dict) -> None:
    fixer.AUTOFIX_DIR.mkdir(parents=True, exist_ok=True)
    with fixer.OUTCOMES.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"ts": time.time(), **rec}, ensure_ascii=False) + "\n")


class AutofixStore:
    """Pins (what the human is shown and may merge) live where the research agent cannot write."""

    def __init__(self, root: Path | None = None):
        self.dir = root or _runtime_dir()
        self.path = self.dir / "autofix_pins.json"

    def load(self) -> dict:
        try:
            return json.loads(self.path.read_text(encoding="utf-8"))
        except (FileNotFoundError, json.JSONDecodeError):
            return {"pins": {}, "proposals_seen": None, "decisions_posted": []}

    def save(self, d: dict) -> None:
        self.path.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")

    @contextmanager
    def transaction(self) -> Iterator[dict]:
        """Load, change, save as one step against the other writers in this process. Keep it short: the event loop
        waits for the lock (no await and no git merge inside)."""
        with STORE_LOCK:
            d = self.load()
            yield d
            self.save(d)

    def pending(self) -> list[str]:
        return [k for k, v in self.load()["pins"].items() if v.get("status") == "pending"]


def _settled(fix_id: str, pin: dict) -> str:
    """Why there is nothing left to merge or to discard."""
    done = {"merged": "マージ", "discarded": "破棄"}.get(pin.get("status"))
    return f"自動修正 `{fix_id}` は" + (f"既に{done}済みです。" if done else "見つかりません。")


def merge(fix_id: str, user_id: int | str, store: AutofixStore | None = None) -> str:
    """user_id here and below: a Discord user's id, or app:<device id> of the GOLD app."""
    with MERGING:
        return _merge(fix_id, user_id, store or AutofixStore())


def _merge(fix_id: str, user_id: int | str, store: AutofixStore) -> str:
    with STORE_LOCK:
        pin = dict(store.load()["pins"].get(fix_id) or {})
    if pin.get("status") != "pending":
        return _settled(fix_id, pin)
    if _lock_held():
        return "研究エージェントの実行中です。終わってから（通常 10〜90 分）もう一度押してください。"
    r = _git(["diff", "--name-only", f"{pin['base']}..{pin['sha']}"])
    files = [x for x in _out(r).splitlines() if x] if r.returncode == 0 else None
    if files is None:
        return f"マージしていません。コミット {pin['sha'][:12]} を読めないためです。{post_merge.fenced(_out(r)[:300])}"
    bad = fixer.policy_violations(files)
    if bad or sorted(files) != sorted(pin["files"]):
        return (f"マージを中止しました。変えるファイルが投稿したときと違うか、自動修正が触れてはいけないファイルを含みます: "
                f"{', '.join(bad or files)}")
    by = f"on Discord by {user_id}" if isinstance(user_id, int) else f"in the GOLD app by {user_id}"
    r = _git(["merge", "--no-ff", "--no-edit", "-m", f"auto-fix {fix_id} (merged {by})", pin["sha"]], timeout=300)
    if r.returncode != 0:
        _git(["merge", "--abort"])
        return ("マージできませんでした。main の新しい変更とぶつかるか、PC にコミットしていない変更があるためです。"
                "main は元のままで、動いているものに影響はありません。あとでもう一度押しても同じなら、"
                f"{post_merge.AT_PC}。{post_merge.fenced(_out(r)[:800])}")
    head = _out(_git(["rev-parse", "--short", "HEAD"]))
    _git(["branch", "-D", f"autofix/{fix_id}"])
    # what keeps old code: path rules, plus the modules this (ops) process has imported
    hints = restart_hints(files, frozenset(sys.modules))
    cfg = post_merge.config()
    with store.transaction() as d:
        d["pins"][fix_id].update(status="merged", merged_by=user_id, merged_at=time.time(), merge_commit=head)
        tail = post_merge.enqueue(d, fix_id, pin.get("domain", "hl"), hints, cfg)
    _append_outcome({"type": "fix", "id": fix_id, "status": "merged", "user": user_id, "commit": head})
    return f"✅ 自動修正 `{fix_id}` を main にマージしました（`{head}`）。{tail}"


def discard(fix_id: str, user_id: int | str, store: AutofixStore | None = None) -> str:
    store = store or AutofixStore()
    with store.transaction() as d:
        pin = d["pins"].get(fix_id) or {}
        if pin.get("status") != "pending":
            return _settled(fix_id, pin)
        pin.update(status="discarded", discarded_by=user_id, discarded_at=time.time())
    _git(["branch", "-D", f"autofix/{fix_id}"])
    _append_outcome({"type": "fix", "id": fix_id, "status": "discarded", "user": user_id})
    return f"🗑 自動修正 `{fix_id}` を破棄しました（次の修正エージェントは同じ修正をしません）。"


def close_decision(key: str, status: str, user_id: int | str, answer: str | None = None) -> str:
    """Close a queue item. `answer` is the chosen option ("(a) ...") or the human's own words (その他); research
    runs and the fixer read it from reports/decisions.md (2026-12-20). A second click changes the answer."""
    dec = fixer.load_decisions()
    item = dec["items"].get(key)
    if item is None:
        return f"判断項目 {key} は見つかりません"
    before = fixer.decided_text(item) if item.get("status") in ("resolved", "dismissed") else None
    item.update(status=status, closed_by=user_id, closed_at=time.time())
    if answer:
        item["answer"] = answer.strip()[:1000]
    else:
        item.pop("answer", None)
    fixer.DECISIONS.write_text(json.dumps(dec, ensure_ascii=False, indent=1), encoding="utf-8")
    fixer.render_decisions_md()
    _append_outcome({"type": "decision", "key": key, "status": status, "answer": item.get("answer"),
                     "user": user_id})
    msg = f"☑ 判断項目 `{key}` を「{fixer.decided_text(item)}」で閉じました。"
    if before is not None and before != fixer.decided_text(item):
        msg += f"（前の答え「{before}」から変更）"
    lanes = [DOMAIN_JA[x] for x in item.get("domains") or [] if x in APP_DOMAINS]
    if lanes:                                            # nobody carries an answer out until a session at the PC does
        msg += f"\n{'・'.join(lanes)} の研究は、次の回からこの答えに従います。"
        if item.get("answer"):
            msg += "入れ替え・設定・コードの変更など、PC での作業が要るものは、まだ行われていません。"
    return msg


def pick_decision(key_idx: str, user_id: int | str) -> str:
    """An option button: custom_id decpick:<key>:<index into the item's options>."""
    key, _, idx = key_idx.rpartition(":")
    item = fixer.load_decisions()["items"].get(key)
    opts = fixer.decision_options(item) if item else []
    if not idx.isdigit() or int(idx) >= len(opts):
        return f"判断項目 {key or key_idx} の選択肢が見つかりません"
    return close_decision(key, "resolved", user_id, answer=fixer.option_label(int(idx), opts[int(idx)]))


class AutofixWatch:
    def __init__(self, settings: Settings, events: asyncio.Queue, store: AutofixStore | None = None,
                 eq_busy: Callable[[float], bool] | None = None, on_ops_restart: Callable[[], None] | None = None,
                 runner: post_merge.Runner | None = None, drained: Callable[[], bool] | None = None,
                 busy: Callable[[], bool] | None = None):
        """drained: every message is with the Discord client (default: `events` is empty); ops restarts only then.
        busy: an operation is being done (gold_panel.busy); ops waits for its end."""
        self.s = settings
        self.events = events
        self.store = store or AutofixStore()
        self.post = post_merge.PostMerge(self.store, self._emit_post, runner=runner, eq_busy=eq_busy,
                                         on_ops_restart=on_ops_restart, drained=drained or events.empty,
                                         busy=lambda: MERGING.locked() or (busy is not None and busy()))
        d = self.store.load()
        if d.get("proposals_seen") is None:          # first start: everything recorded so far is new (the feature
            d["proposals_seen"] = 0                   # started 2026-12-19, so there is no backlog to flood with)
            d["decisions_posted"] = []
            self.store.save(d)

    async def _emit(self, domain: str, kind: str, text: str, key: str | None = None, file: str | None = None,
                    **extra):
        ev = {"kind": kind, "text": text, **extra}
        if DOMAIN_TAG.get(domain):
            ev["domain"] = DOMAIN_TAG[domain]
        if key:
            ev["strategy"] = key
        if file:
            ev["file"] = file
        await self.events.put(ev)

    async def _emit_post(self, domain: str, text: str) -> None:
        """No key: no buttons, the channel the Merge click was in. In the GOLD app what failed is a fault, and what
        worked stands in the inbox without a notification (`category`, `quiet`: read by the app only)."""
        if domain in APP_DOMAINS and text.startswith("⚠"):
            return await self._emit(domain, "alert", text, once=True)
        quiet = {"category": "fault", "quiet": True} if domain in APP_DOMAINS else {}
        await self._emit(domain, "autofix", text, **quiet)

    async def _emit_each(self, domains: tuple[str, ...], kind: str, text: str, **extra) -> None:
        for domain in domains:
            await self._emit(domain, kind, text, **extra)

    async def check(self) -> None:
        failed = None
        try:
            await self.post.step()               # push / restarts after merges (before new posts: ops may exit)
        except Exception as e:                   # noqa: BLE001 - the new posts still go out, then run() tells it
            failed = e
        # under the lock throughout (events.put on the unbounded queue never waits, git diff is synchronous)
        with self.store.transaction() as d:
            recs = fixer._read_jsonl(fixer.PROPOSALS)
            for rec in recs[d["proposals_seen"]:]:
                await self._post_proposal(rec, d)
            d["proposals_seen"] = len(recs)
            posted = set(d.get("decisions_posted", []))
            for k, v in fixer.open_decisions().items():
                if k in posted:
                    continue
                dom = (v.get("domains") or ["hl"])[0]
                text = (f"❓ 人間の判断待ち `{k}` [{'/'.join(DOMAIN_JA.get(x, x) for x in v.get('domains', []))}]\n"
                        f"{fixer.decision_stem(v)}")
                opts = fixer.decision_options(v)
                text += "".join(f"\n{fixer.option_label(i, o)}" for i, o in enumerate(opts))
                if v.get("detail"):
                    text += f"\n判断材料: {v['detail']}"
                text += ("\n下のボタンで選んでください（どれでもなければ「その他」で答えを書けます）。" if opts
                         else "\n下のボタンで閉じてください（答えを残すときは「その他」）。")
                await self._emit(dom, "decision", text, key=k)
                posted.add(k)
            d["decisions_posted"] = sorted(posted)
        if failed:
            raise failed

    async def _post_proposal(self, rec: dict, d: dict) -> None:
        dom, fid = rec.get("domain", "hl"), rec["id"]
        label = DOMAIN_JA.get(dom, dom)
        bugs = [i for i in rec.get("items", []) if i.get("kind") == "bug"]
        prot = [i for i in rec.get("items", []) if i.get("kind") == "protected"]
        lines = [f"🔧 {label} の日報の懸念の自動修正 `{fid}`"]
        lines += [f"・{'直した' if i.get('fixed') else '未対応'}: **{i.get('title', '')}** — {i.get('summary', '')}"
                  for i in bugs]
        lines += [f"・提案だけ（自動では直さないコード）: **{i.get('title', '')}** — {i.get('summary', '')}" for i in prot]
        lines += [f"⚠ {w}" for w in rec.get("warnings", [])]
        status = rec.get("status")
        if status != "proposed":
            if status in RESULT_JA:
                lines.append(f"結果: {RESULT_JA[status]}。マージの候補はなく、今のコードは変わっていません。"
                             + post_merge.fenced((rec.get("tests", {}).get("tail") or "")[-800:]))
            if len(lines) > 1:
                await self._emit(dom, "daily" if dom != "hl" else "alert", "\n".join(lines))
            return
        # verify here, from git, what the human is about to approve
        r = _git(["diff", "--name-only", f"{rec['base']}..{rec['sha']}"])
        files = [x for x in _out(r).splitlines() if x] if r.returncode == 0 else []
        bad = fixer.policy_violations(files)
        if r.returncode != 0 or bad or not files:
            why = ", ".join(bad) or (_out(r)[:200] if r.returncode else "変更なし")
            lines.append(f"結果: 投稿の前の確かめに通りませんでした（{why}）。マージの候補はなく、今のコードは変わっていません。")
            return await self._emit(dom, "alert" if dom == "hl" else "daily", "\n".join(lines))
        diff = _out(_git(["diff", f"{rec['base']}..{rec['sha']}"], timeout=300))
        stat = _out(_git(["diff", "--stat", f"{rec['base']}..{rec['sha']}"]))
        dpath = self.store.dir / "autofix_diffs" / f"{fid}.diff"
        dpath.parent.mkdir(parents=True, exist_ok=True)
        dpath.write_text(diff, encoding="utf-8")
        d["pins"][fid] = {"sha": rec["sha"], "base": rec["base"], "files": files, "domain": dom,
                          "status": "pending", "posted_at": time.time()}
        hints, off = post_merge.leave_stopped(restart_hints(files, frozenset(sys.modules)), self.post.runner)
        lines += [f"テスト: 全件合格。変更:{post_merge.fenced(stat[-900:])}",
                  f"コミット `{rec['sha'][:12]}`（差分は添付）。"
                  + (f" マージ後に再起動: {', '.join(post_merge.LABEL[h] for h in hints)}"
                     f"（{'自動' if post_merge.config(self.s)['restart'] else '手動'}）。" if hints else "")
                  + off + " 内容を確認して Merge / Discard を押してください。"]
        await self._emit(dom, "autofix", "\n".join(lines), key=fid, file=str(dpath))

    async def run(self) -> None:
        from .alerts import Incident

        # GOLD as well: nobody reads the HL channels while HL is stopped (2026-12-25)
        incident = Incident(lambda text: self._emit_each(("hl", "gold"), "alert", text, once=True),
                            "自動修正と判断待ちの処理", "自動修正と質問の投稿、マージのあとの push と再起動が止まります。"
                            + post_merge.HARMLESS, hard_grace_s=600)
        while True:
            try:
                await self.check()
                await incident.ok()
            except Exception as e:
                await incident.fail(e)
            await asyncio.sleep(60)
