"""Auto-fix of the 日報's 懸念 (human decision 2026-12-19: HL, equity and FX alike).

After each research run the wrapper hands the report's 懸念 section to a second, headless Claude session (the
fixer, prompt agents/prompts/fixer.md) that works in a separate git worktree on a branch `autofix/<domain>-<run>`:

- bug     a code or data defect it can fix: it commits the fix (with a test) on the branch;
- decision something only the human can decide (fees, capital, gate rules, research frequency): it goes into ONE
           shared decision queue (state/autofix/decisions.json -> reports/decisions.md), deduplicated, so the
           research runs stop repeating the same question in every 日報;
- protected a defect in the human-owned rails (gates, evidence rules, money / order paths, limits): described as
           a proposal only, never edited;
- info     status notes: nothing to do.

The wrapper then checks the branch deterministically: only files outside FIX_DENY changed, the full test suite
passes. A passing branch is recorded in state/autofix/proposals.jsonl; the ops service posts its diff with
Merge / Discard buttons and merges the pinned commit only when the human clicks Merge (ops/autofix_watch.py).
Nothing here ever merges by itself.
"""
from __future__ import annotations

import fnmatch
import json
import logging
import os
import re
import shutil
import subprocess
import time
from pathlib import Path

from ..config import PROJECT_ROOT, Settings

log = logging.getLogger(__name__)

PROMPT_FILE = PROJECT_ROOT / "agents" / "prompts" / "fixer.md"
FIXER_SETTINGS = PROJECT_ROOT / "agents" / "fixer_settings.json"
AUTOFIX_DIR = PROJECT_ROOT / "state" / "autofix"
PROPOSALS = AUTOFIX_DIR / "proposals.jsonl"        # one line per fixer run that produced a commit
OUTCOMES = AUTOFIX_DIR / "outcomes.jsonl"          # written by ops: merged / discarded / failed
DECISIONS = AUTOFIX_DIR / "decisions.json"         # the shared queue of questions for the human
DECISIONS_MD = PROJECT_ROOT / "reports" / "decisions.md"
REPORTS_DIR = PROJECT_ROOT / "reports" / "autofix"
WORKTREES = PROJECT_ROOT.parent / f"{PROJECT_ROOT.name}_autofix"
RESULT_FILE = "autofix_result.json"                # the fixer writes it at the worktree root (never committed)

# The human-owned rails: the fixer may describe a defect here but never change it, and a branch that touches any
# of these is discarded whole. Everything else in src/ and tests/ may be fixed (on a branch, merged by the human).
# agents/fixer_settings.json refuses the same files while the fixer works: a new one goes into both.
FIX_DENY = [
    # gates and evidence rules: changing them changes what earlier results mean
    "src/botterter/backtest/gate.py", "src/botterter/backtest/metrics.py", "src/botterter/equity/gate.py",
    "src/botterter/fx/gate.py", "src/botterter/discovery/queue.py", "src/botterter/discovery/estats.py",
    "src/botterter/discovery/ledger.py", "src/botterter/agent/integrity.py", "src/botterter/agent/gitlog.py",
    "src/botterter/agent/research.py", "src/botterter/agent/review.py", "src/botterter/agent/fixer.py",
    # money, orders, approvals, kill switch
    "src/botterter/adapters/*", "src/botterter/ops/live.py", "src/botterter/ops/live_monitor.py",
    "src/botterter/ops/fastlane.py", "src/botterter/ops/protected.py", "src/botterter/ops/discord_bot.py",
    "src/botterter/ops/eq_discord.py", "src/botterter/ops/eq_runtime.py", "src/botterter/ops/autofix_watch.py",
    "src/botterter/equity/broker.py", "src/botterter/equity/execution.py", "src/botterter/fx/bridge.py",
    "src/botterter/fx/engine.py", "src/botterter/fx/execution.py", "src/botterter/fx/allocator.py",
    # the GOLD EA lane (2026-12-20): its gate, the tester driver, the forward lane and live build, its records
    "src/botterter/fx/gold/gate.py", "src/botterter/fx/gold/tester.py", "src/botterter/fx/gold/forward.py",
    "src/botterter/fx/gold/registry.py", "src/botterter/fx/gold/settings.py", "src/botterter/fx/gold/mql.py",
    "src/botterter/fx/gold/comments.py",
    # (2026-12-25) what the gate judges on: the hidden years of slow modules, the windows and where the holdout starts;
    # which forward trades count as evidence; the worker, which runs the gate and builds both hosts
    "src/botterter/fx/gold/old_years.py", "src/botterter/fx/gold/history.py", "src/botterter/fx/gold/excluded.py",
    "src/botterter/fx/gold/cli.py",
    # (2026-12-24) the real account: when a module leaves it, what a human operates from Discord
    "src/botterter/fx/gold/live.py", "src/botterter/fx/gold/control.py", "src/botterter/fx/gold/rehearse.py",
    "src/botterter/ops/gold_panel.py", "src/botterter/ops/gold_watch.py", "src/botterter/ops/gold_app/*",
    "src/botterter/ops/gold_holds.py", "src/botterter/ops/gold_faults.py", "src/botterter/ops/gold_watch_ja.py",
    # (2026-12-25) the guard of secrets/, the start and the restart of ops, which services a merge may start and how a
    # fault is told: nobody can mend a mistake there from the phone
    "src/botterter/ops/secret_access.py", "src/botterter/ops/app.py", "src/botterter/ops/post_merge.py",
    "src/botterter/ops/alerts.py", "src/botterter/cli.py",
    # (2026-12-27) the Nikkei lane: its judge, its records and what it hides
    "src/botterter/fx/jp225/*", "src/botterter/agent/jp225_run.py",
    # (2026-12-28) the major currencies lane, the same
    "src/botterter/fx/majors/*", "src/botterter/agent/majors_run.py",
    # (2026-12-29) the AI trader on paper: a changed part would be another version than the one that is judged
    "src/botterter/fx/aitrader/*",
    # (2026-12-30) what came to the GOLD lane on 2026-12-29: when a version leaves the real account and comes back, the
    # short lane, the pass conditions, the score of the bundle, the check before the gate
    "src/botterter/fx/gold/renewal.py", "src/botterter/fx/gold/short.py", "src/botterter/fx/gold/lineage.py",
    "src/botterter/fx/gold/robust.py", "src/botterter/fx/gold/bundle.py", "src/botterter/agent/redteam.py",
    # configuration, prompts, scripts, project files, secrets, state
    "config/*", "agents/*", "scripts/*", "mql5/*", "CLAUDE.md", "pyproject.toml", ".gitignore", ".claude/*",
    "secrets/*", "state/*", "data/*",
]
# Paths a fix may touch at all (the rest of the repo is the research agent's or nobody's)
FIX_ALLOW = ["src/*", "tests/*", "wiki/*"]


def path_allowed(rel: str) -> bool:
    rel = rel.replace("\\", "/").lstrip("./")
    if any(fnmatch.fnmatch(rel, g) for g in FIX_DENY):
        return False
    return any(fnmatch.fnmatch(rel, g) for g in FIX_ALLOW)


def policy_violations(files: list[str]) -> list[str]:
    return sorted(f for f in files if not path_allowed(f))


_HEAD = re.compile(r"^#{1,3}\s*(.+?)\s*$")


def extract_concerns(report: str) -> str:
    """The 懸念 section of a 日報 (heading '懸念…' up to the next heading of the same or a higher level)."""
    lines = report.splitlines()
    out: list[str] = []
    level = None
    for line in lines:
        m = _HEAD.match(line)
        if m:
            lv = len(line) - len(line.lstrip("#"))
            if level is not None and lv <= level:
                break
            if level is None and m.group(1).startswith("懸念"):
                level = lv
                continue
        if level is not None:
            out.append(line)
    return "\n".join(out).strip()


# ---- decision queue -------------------------------------------------------------------------------------------
def load_decisions(path: Path | None = None) -> dict:
    try:
        return json.loads((path or DECISIONS).read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return {"items": {}}


def open_decisions(path: Path | None = None) -> dict[str, dict]:
    return {k: v for k, v in load_decisions(path)["items"].items() if v.get("status", "open") == "open"}


# Choices of a question (2026-12-20, human request: a question with options (a)/(b)/(c) got only Resolved / Not
# needed buttons, so the human's choice was lost and eq-guidance-backfill was recorded as "dismissed" though (a) was
# chosen). The fixer now writes `options`; older items carry them inside the question: "(a) .. / (b) .." or "A: ..".
MAX_OPTIONS = 6
_OPT_MARK = re.compile(r"[(（]([a-hA-H])[)）]|(?<![A-Za-z0-9])([A-H])[:：]")


def _clean_options(opts) -> list[str]:
    if not isinstance(opts, list):
        return []
    out = [re.sub(r"\s+", " ", str(o)).strip() for o in opts]
    out = [re.sub(r"^[(（]?[a-hA-H][)）:：]\s*", "", o) for o in out]       # the letter is added when shown
    return [o for o in out if o][:MAX_OPTIONS]


def parse_options(question: str) -> tuple[str, list[str]]:
    """Split "質問？ (a) X / (b) Y" (or "A: X / B: Y") into the question and its options. Only a run of markers in
    order from a / A counts, so a stray "B:" inside the text does not."""
    marks: list[tuple[int, int]] = []
    paren = None                                   # every marker in the style of the first: "(a)" or "A:"
    for m in _OPT_MARK.finditer(question or ""):
        letter = (m.group(1) or m.group(2)).lower()
        style = m.group(1) is not None
        if len(marks) < MAX_OPTIONS and letter == "abcdefgh"[len(marks)] and paren in (None, style):
            paren = style
            marks.append((m.start(), m.end()))
    if len(marks) < 2:
        return (question or "").strip(), []
    opts = []
    for i, (_s, e) in enumerate(marks):
        end = marks[i + 1][0] if i + 1 < len(marks) else len(question)
        opts.append(question[e:end].strip().rstrip("/／、,;；").strip())
    return question[:marks[0][0]].strip(), _clean_options(opts)


def decision_options(item: dict) -> list[str]:
    return _clean_options(item.get("options")) or parse_options(item.get("question", ""))[1]


def decision_stem(item: dict) -> str:
    """The question without the options written into it (they are listed separately)."""
    stem, opts = parse_options(item.get("question", ""))
    return stem if opts else (item.get("question") or "").strip()


def option_label(i: int, text: str) -> str:
    return f"({'abcdefgh'[i]}) {text}"


def merge_decisions(items: list[dict], domain: str, run_id: str, path: Path | None = None,
                    closed: dict[str, str] | None = None) -> list[str]:
    """Add the fixer's decision items to the queue (key = its stable slug). Returns the keys that are new.
    `closed` (key -> status) applies the human's Discord closes recorded by ops (outcomes.jsonl)."""
    path = path or DECISIONS
    d = load_decisions(path)
    now = time.time()
    new = []
    for k, st in (closed or {}).items():
        if k in d["items"]:
            d["items"][k]["status"] = st
    for it in items:
        key = re.sub(r"[^a-z0-9_\-]", "-", str(it.get("key") or "").lower()).strip("-")[:60]
        if not key or not it.get("question"):
            continue
        cur = d["items"].get(key)
        if cur is None or cur.get("status", "open") != "open":
            if cur is not None and cur.get("status") in ("resolved", "dismissed") and not it.get("reopen"):
                continue                       # the human closed it: only an explicit reopen with new evidence
            d["items"][key] = {"question": it["question"], "detail": it.get("detail", ""), "domains": [domain],
                               "first_seen": now, "last_seen": now, "times": 1, "runs": [run_id], "status": "open"}
            if _clean_options(it.get("options")):
                d["items"][key]["options"] = _clean_options(it.get("options"))
            new.append(key)
        else:
            cur["last_seen"] = now
            cur["times"] = int(cur.get("times", 1)) + 1
            cur["runs"] = (cur.get("runs", []) + [run_id])[-10:]
            if domain not in cur.get("domains", []):
                cur["domains"] = cur.get("domains", []) + [domain]
            if it.get("detail"):
                cur["detail"] = it["detail"]
            # the buttons already posted carry the first options' indices: keep them (2026-12-20)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    return new


RECENT_DECIDED_DAYS = 30


def recent_decided(path: Path | None = None, days: float = RECENT_DECIDED_DAYS) -> dict[str, dict]:
    since = time.time() - days * 86400
    return {k: v for k, v in load_decisions(path)["items"].items()
            if v.get("status") in ("resolved", "dismissed") and float(v.get("closed_at") or 0) >= since}


def decided_text(v: dict) -> str:
    if v.get("answer"):
        return v["answer"]
    return "不要（対応しない）" if v.get("status") == "dismissed" else "解決済み（答えの記録なし）"


def render_decisions_md(path: Path | None = None, out: Path | None = None) -> Path:
    items = open_decisions(path)
    out = out or DECISIONS_MD
    lines = ["# 人間の判断待ち（自動修正できない懸念）", "",
             "日報の懸念のうち、人間にしか決められないものを 1 か所にまとめたものです（HL・株・FX 共通）。"
             "研究エージェントはここにある項目を日報で繰り返しません。Discord で選択肢のボタン（またはその他・不要）を"
             "押して決めます。", ""]
    if not items:
        lines.append("（なし）")
    for k, v in sorted(items.items(), key=lambda kv: kv[1].get("first_seen", 0)):
        since = time.strftime("%Y-%m-%d", time.localtime(v.get("first_seen", 0)))
        lines.append(f"- **`{k}`** [{'/'.join(v.get('domains', []))}] {decision_stem(v)}"
                     f"（{since} から、{v.get('times', 1)} 回）")
        lines += [f"  - {option_label(i, o)}" for i, o in enumerate(decision_options(v))]
        if v.get("detail"):
            lines.append(f"  - 判断材料: {v['detail']}")
    # what the human decided (2026-12-20): research runs and the fixer follow these answers and do not ask again
    done = recent_decided(path)
    if done:
        lines += ["", f"## 最近の決定（直近 {RECENT_DECIDED_DAYS} 日。研究エージェントはこの答えに従います）", ""]
        for k, v in sorted(done.items(), key=lambda kv: kv[1].get("closed_at", 0), reverse=True):
            day = time.strftime("%Y-%m-%d", time.localtime(v.get("closed_at", 0)))
            lines.append(f"- **`{k}`** [{'/'.join(v.get('domains', []))}] {decision_stem(v)} → "
                         f"**{decided_text(v)}**（{day}）")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out


def _read_jsonl(p: Path) -> list[dict]:
    try:
        lines = p.read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        return []
    out = []
    for line in lines:
        try:
            out.append(json.loads(line))
        except json.JSONDecodeError:
            pass
    return out


def closed_decisions() -> dict[str, str]:
    return {o["key"]: o["status"] for o in _read_jsonl(OUTCOMES) if o.get("type") == "decision" and o.get("key")}


def recent_proposals(n: int = 10) -> list[dict]:
    outcomes = {o["id"]: o.get("status") for o in _read_jsonl(OUTCOMES) if o.get("type") == "fix"}
    out = []
    for p in _read_jsonl(PROPOSALS)[-n:]:
        out.append({"id": p["id"], "domain": p["domain"], "status": outcomes.get(p["id"], p.get("status")),
                    "items": [i.get("title") for i in p.get("items", []) if i.get("kind") == "bug"]})
    return out


# ---- git helpers ----------------------------------------------------------------------------------------------
def _git(args: list[str], cwd: Path, timeout: float = 120, check: bool = True) -> str:
    from .gitlog import git_exe

    git = git_exe()
    if not git:
        raise RuntimeError("git not found")
    r = subprocess.run([git, *args], cwd=cwd, capture_output=True, timeout=timeout)
    if check and r.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)}: {(r.stdout + r.stderr).decode('utf-8', 'replace')[:500]}")
    return r.stdout.decode("utf-8", "replace").strip()


def changed_files(cwd: Path, base: str, head: str = "HEAD") -> list[str]:
    out = _git(["diff", "--name-only", f"{base}..{head}"], cwd)
    return [x for x in out.splitlines() if x]


def _make_worktree(name: str) -> tuple[Path, str]:
    WORKTREES.mkdir(parents=True, exist_ok=True)
    wt = WORKTREES / name
    if wt.exists():
        _remove_worktree(wt)
    base = _git(["rev-parse", "HEAD"], PROJECT_ROOT)
    _git(["worktree", "add", "-q", "-b", f"autofix/{name}", str(wt), base], PROJECT_ROOT)
    # the data lake (gitignored) for diagnosis, read through the research data view (holdout hidden): pointed to by
    # the worktree's git-ignored config/local.yaml, not a junction (a recursive delete must never reach the lake)
    (wt / "config" / "local.yaml").write_text(f"data_dir: {(PROJECT_ROOT / 'data').as_posix()}\n", encoding="utf-8")
    return wt, base


def _remove_worktree(wt: Path) -> None:
    _git(["worktree", "remove", "--force", str(wt)], PROJECT_ROOT, check=False)
    if wt.exists():
        shutil.rmtree(wt, ignore_errors=True)
    _git(["worktree", "prune"], PROJECT_ROOT, check=False)


def run_tests(wt: Path, timeout_s: float) -> tuple[bool, str]:
    """The full suite against the worktree's code (PYTHONPATH first, ahead of the editable install)."""
    py = PROJECT_ROOT / ".venv" / "Scripts" / "python.exe"
    if not py.exists():
        py = Path(shutil.which("python") or "python")
    env = dict(os.environ)
    env["PYTHONPATH"] = str(wt / "src") + os.pathsep + env.get("PYTHONPATH", "")
    try:
        r = subprocess.run([str(py), "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider"], cwd=wt,
                           capture_output=True, timeout=timeout_s, env=env)
    except subprocess.TimeoutExpired:
        return False, f"pytest timed out after {timeout_s / 60:.0f} min"
    tail = (r.stdout + r.stderr).decode("utf-8", "replace").strip().splitlines()[-15:]
    # a silent crash (exit without a summary line) is a failure too
    ok = r.returncode == 0 and any(" passed" in x for x in tail)
    return ok, "\n".join(tail)


def render_prompt(domain: str, run_id: str, concerns: str, max_fixes: int) -> str:
    dec = open_decisions()
    dec_text = "\n".join(f"- `{k}`: {v['question']}" for k, v in dec.items()) or "(none)"
    done = recent_decided()
    if done:      # decided by the human (2026-12-20): not a new question, and the answer is the plan
        dec_text += "\n\nDecided (closed by the human; never ask again, treat the answer as settled):\n" + "\n".join(
            f"- `{k}`: {decision_stem(v)} -> {decided_text(v)}" for k, v in done.items())
    recent = "\n".join(f"- {p['id']} [{p['domain']}] {p['status']}: {'; '.join(t for t in p['items'] if t)}"
                       for p in recent_proposals()) or "(none)"
    from .research import with_domain_rules

    return with_domain_rules(PROMPT_FILE.read_text(encoding="utf-8")
                             .replace("{domain}", domain).replace("{run_id}", run_id)
                             .replace("{max_fixes}", str(max_fixes))
                             .replace("{concerns}", concerns).replace("{open_decisions}", dec_text)
                             .replace("{recent_fixes}", recent)
                             .replace("{deny}", "\n".join(f"- `{g}`" for g in FIX_DENY)), domain)


def run_fixer(settings: Settings, domain: str, run_id: str, report: str,
              claude_cmd: list[str] | None = None) -> dict | None:
    """Called by the research wrapper (under its lock) after the 日報 is written. Returns the proposal record, or
    None when there was nothing to do. Never raises for the fixer's own failures (they are in `warnings`)."""
    from .integrity import Snapshot
    from .research import RUNS_DIR, find_claude, research_env

    cfg = settings.get("agent.autofix", {}) or {}
    if not cfg.get("enabled", False):
        return None
    concerns = extract_concerns(report)
    if not concerns:
        return None
    name = f"{domain}-{run_id}"
    run_dir = RUNS_DIR / f"autofix-{name}"
    run_dir.mkdir(parents=True, exist_ok=True)
    rec: dict = {"id": name, "domain": domain, "run_id": run_id, "started": time.time(), "items": [],
                 "warnings": [], "status": "no_change"}
    snap = Snapshot(run_dir)        # the main checkout's protected files: the fixer works in the worktree only
    snap.take()
    wt = None
    try:
        wt, base = _make_worktree(name)
        rec.update(base=base, branch=f"autofix/{name}")
        max_fixes = int(cfg.get("max_fixes_per_run", 2))
        prompt = render_prompt(domain, run_id, concerns, max_fixes)
        (run_dir / "prompt.md").write_text(prompt, encoding="utf-8")
        cmd = claude_cmd or [find_claude(settings), "-p", "--output-format", "json", "--dangerously-skip-permissions",
                             "--settings", str(FIXER_SETTINGS), "--no-session-persistence"]
        model = cfg.get("model") or settings.get("agent.model")
        if not claude_cmd and model:
            cmd += ["--model", str(model)]
        env = research_env()
        env["BOTTERTER_AUTOFIX"] = "1"
        _code, timed_out, _data = _run_claude_in(cmd, prompt, float(cfg.get("timeout_minutes", 45)) * 60, run_dir,
                                               wt, env)
        if timed_out:
            rec["warnings"].append("修正エージェントが時間切れで止まりました")
        try:
            res = json.loads((wt / RESULT_FILE).read_text(encoding="utf-8"))
        except (FileNotFoundError, json.JSONDecodeError) as e:
            res = {"items": []}
            rec["warnings"].append(f"修正エージェントの結果を読めませんでした（{RESULT_FILE}）: {e}")
        rec["items"] = [i for i in res.get("items", []) if isinstance(i, dict)]
        rec["new_decisions"] = merge_decisions([i for i in rec["items"] if i.get("kind") == "decision"], domain,
                                               run_id, closed=closed_decisions())
        render_decisions_md()

        # leftovers the fixer did not commit are not part of the proposal
        _git(["reset", "-q", "--hard"], wt, check=False)
        head = _git(["rev-parse", "HEAD"], wt)
        files = changed_files(wt, base, head)
        if not files:
            return rec if (rec["items"] or rec["warnings"]) else None
        rec.update(sha=head, files=files)
        bad = policy_violations(files)
        if bad:
            rec["status"] = "rejected_policy"
            rec["warnings"].append(f"自動修正が触れてはいけないファイルを変えたため、破棄しました: {', '.join(bad)}")
            return rec
        ok, tail = run_tests(wt, float(cfg.get("test_timeout_minutes", 25)) * 60)
        rec["tests"] = {"passed": ok, "tail": tail}
        rec["status"] = "proposed" if ok else "tests_failed"
        rec["diffstat"] = _git(["diff", "--stat", f"{base}..{head}"], wt)
        _write_report(rec, _git(["diff", f"{base}..{head}"], wt, timeout=300))
        return rec
    except Exception as e:
        log.exception("autofix failed")
        rec["status"] = "error"
        rec["warnings"].append(f"自動修正の処理がエラーで止まりました: {type(e).__name__}: {e}")
        return rec
    finally:
        rec["finished"] = time.time()
        # keep whatever a restore would overwrite: the change may be the human's own work in the main checkout
        # (found 2026-12-19: a concurrent session's edits were restored away), not the fixer's
        _keep_overwritten(snap, run_dir / "overwritten")
        ir = snap.verify_and_restore()
        if ir.violated:
            rec["warnings"].append("修正エージェントの実行中に main で変わったファイルを、元に戻しました（変わった内容は "
                                   f"{run_dir} にあります）: {', '.join(ir.restored + ir.quarantined)}")
        if wt is not None:
            _remove_worktree(wt)            # first: git does not delete a branch that is checked out
            if rec["status"] != "proposed":  # only passing branches stay; after an error (-d) also one with commits
                _git(["branch", "-d" if rec["status"] == "error" else "-D", rec["branch"]], PROJECT_ROOT, check=False)
        if rec.get("status") != "no_change" or rec["items"] or rec["warnings"]:
            AUTOFIX_DIR.mkdir(parents=True, exist_ok=True)
            with PROPOSALS.open("a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def _keep_overwritten(snap, dest: Path) -> list[str]:
    from .integrity import _sha

    kept = []
    for rel, digest in snap.manifest.items():
        p = snap.root / rel
        try:
            if p.exists() and _sha(p) != digest:
                (dest / rel).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(p, dest / rel)
                kept.append(rel)
        except OSError:
            log.exception("could not keep %s", rel)
    return kept


def _run_claude_in(cmd, prompt, timeout_s, run_dir, cwd: Path, env):
    """_run_claude runs in PROJECT_ROOT; the fixer must run inside its worktree."""
    out_path = run_dir / "claude_output.json"
    err_path = run_dir / "claude_stderr.txt"
    with open(out_path, "wb") as out, open(err_path, "wb") as err:
        proc = subprocess.Popen(cmd, cwd=cwd, stdin=subprocess.PIPE, stdout=out, stderr=err, env=env)
        try:
            proc.communicate(prompt.encode("utf-8"), timeout=timeout_s)
            timed_out = False
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.communicate()
            timed_out = True
    try:
        data = json.loads(out_path.read_text(encoding="utf-8") or "{}")
    except json.JSONDecodeError:
        data = {}
    return proc.returncode, timed_out, data


def _write_report(rec: dict, diff: str) -> Path:
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    p = REPORTS_DIR / f"{rec['id']}.md"
    bugs = [i for i in rec["items"] if i.get("kind") == "bug"]
    prot = [i for i in rec["items"] if i.get("kind") == "protected"]
    lines = [f"# 自動修正案 {rec['id']}", "",
             f"- 状態: **{rec['status']}**（テスト {'合格' if rec.get('tests', {}).get('passed') else '不合格'}）",
             f"- ブランチ: `{rec.get('branch')}` @ `{rec.get('sha', '')[:12]}`（基点 `{rec.get('base', '')[:12]}`）", ""]
    if bugs:
        lines += ["## 直した懸念"] + [f"- **{i.get('title', '')}**: {i.get('summary', '')}" for i in bugs] + [""]
    if prot:
        lines += ["## 人間所有のコードのため提案のみ"] + [f"- **{i.get('title', '')}**: {i.get('summary', '')}"
                                                          for i in prot] + [""]
    lines += ["## 変更ファイル", "```", rec.get("diffstat", ""), "```", "", "## テスト（末尾）", "```",
              rec.get("tests", {}).get("tail", ""), "```", "", "## 差分", "```diff", diff[:200_000], "```"]
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return p
