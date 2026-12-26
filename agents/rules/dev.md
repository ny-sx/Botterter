# Development rules: branches, parallel sessions, coding

(since 2026-12-24, human request: several sessions work at the same time and their edits collided.)
For every session that changes this repo at a human's request, and for the coding part also the fixer. Unattended research runs keep to CLAUDE.md rule 1 and never create branches. Human-owned like the rest of `agents/`.

## 1. Why the main checkout is special
`C:\claude\botterter` (branch `main`) is **production**: the ops service, the MT5 resident tasks and the scheduled jobs import its `src/` directly (editable install), and the research agent commits there.
- **A merge to `main` is a deployment.** Scheduled jobs (e.g. the GOLD worker, all day long) use the new code at their next start; resident processes keep the old code until they are restarted.
- A research run snapshots the human-owned files and restores them when it ends, so an edit made there during a run is lost. It also commits everything changed under `wiki/`, `strategies/`, `hypotheses/` and `reports/`, whoever wrote it.

## 2. Where to work
| Change | Where |
|---|---|
| `src/`, `tests/`, `mql5/`, `agents/`, `scripts/`, `config/`, `CLAUDE.md`, `pyproject.toml`, `README.md`; long rewrites of a wiki page | **own branch in an own worktree**, however small the change |
| Records: a wiki note, a hypothesis, a strategy file, a report. GOLD modules must be here, because the tester only counts runs in main's registry | the main checkout, committed at once (section 3) |
| Reading, `botterter` status commands | anywhere |

One task = one branch = one worktree = one session. Never edit, commit or merge in another session's worktree; ask that session (`ListAgents`, `SendMessage`) or the human.

**Branch names**: `<type>/<topic>`, lower case with hyphens. Types: `feat`, `fix`, `perf`, `refactor`, `docs`. `autofix/*` belongs to the fixer: merged and discarded only with its buttons (on Discord; GOLD's also in the human's GOLD app).
**Worktree folder**: `C:\claude\botterter-<topic>`, next to the main checkout, never inside it.
**Short-lived**: aim to merge within a day or two. Split a large task into branches that each work alone. Do not mix unrelated changes, renames or reformatting into a branch.

### Start
```powershell
git -C C:\claude\botterter worktree list                       # who works on what
git -C C:\claude\botterter branch --no-merged main             # open branches; the files one of them changes:
git -C C:\claude\botterter diff --name-only main...<branch>    # (uncommitted work: git -C <worktree> status --short)
git -C C:\claude\botterter worktree add -b feat/<topic> C:\claude\botterter-<topic> main
```
If an open branch changes the same files, agree on the order with that session before editing. Files that collide often: `CLAUDE.md`, `agents/rules/gold.md`, `agents/rules/changelog.md`, `wiki/markets/gold_ea.md`, `mql5/Include/Botterter/Gold/Framework.mqh`, `src/botterter/fx/gold/forward.py`, `src/botterter/cli.py`. In these, make small local edits.

Stack a branch on another one only when it cannot work without it. Name the base in the first commit message; the base is merged first.

### In the worktree
- There is one `.venv`, in the main checkout, and it imports **main's** code. Set `PYTHONPATH` to the worktree's `src` before every python / `botterter` / pytest command, else you test the wrong code. Check: `python -c "import botterter; print(botterter.__file__)"`.
- `state/`, `secrets/`, `data/` and `logs/` are not shared: a worktree has empty ones. To read the lake, write `data_dir: C:/claude/botterter/data` to the worktree's git-ignored `config/local.yaml`. Never link `data/` with a junction (removing the worktree could delete the lake).
- Never start residents, install scheduled tasks or `pip install -e` from a worktree: it would point production at the branch. Never run the real MT5 tester there with a module that is in the forward demo: the version gets tainted and dropped.
- A new dependency needs the human's OK, and goes into `pyproject.toml` and the main `.venv`.

## 3. In the main checkout
It always stays on `main`. Other sessions' uncommitted files may be lying there.
- Never `git switch` / `checkout <branch>`, `stash`, `reset`, `clean`, `rebase`, `commit --amend`, `add -A`, `add .` or `commit -a`.
- Commit records right after writing them, only your own paths: `git add -- <paths>` then `git commit --only -m "<message>" -- <paths>`.
- Do not write there while a research run is going on: `state/agent.lock` or `state/fx/gold/research.lock` exists (the lock covers the fixer too). Wait; never delete a lock.
- A file you did not change shows as modified: leave it and tell the human.
- GOLD の答えや提案の作業を終えたら、`botterter fx gold done <キー>` でアプリの一覧から消す。

## 4. Merging to main
Only after the human said OK to **this** branch. Report first: what changes, test result, which processes need a restart. The OK covers the merge, the push and removing the worktree and branch; restarts of services are done by the human (elevated PowerShell).

1. In the worktree: everything committed, then `git merge main`. Resolve conflicts by keeping both intentions; when unsure ask the session that wrote the other side. Do not rebase a branch that is pushed or has another one stacked on it.
2. Full test suite on the result (section 5). If the merge of `main` brought only records (`wiki/`, `reports/`, `strategies/`, `hypotheses/`), the earlier result stands.
3. Check right before merging: no lock file (section 3); `git merge-base --is-ancestor main <branch>` succeeds. If not, `main` moved: back to step 1. This is what keeps two sessions from merging untested combinations.
4. In the main checkout: `git merge --no-ff <branch> -m "Merge <branch>: <what changes> (human OK <YYYY-MM-DD>)"`. If git refuses because of uncommitted files, stop and find their owner; if it conflicts, `git merge --abort` and go back to step 1.
5. `git push origin main`. Never force. Rejected: tell the human, do not pull into the main checkout.
6. Tell the human which processes keep old code: `ops.post_merge.restart_hints(files)` lists them, but it does not know what ops has imported from other packages (`fx/gold/`, `agent/`, `equity/`): name ops too when it imports a changed module. Changed `mql5/` or `config/fx_gold_risk_limits.yaml` reaches a terminal only with the next host build.
7. Clean up your own: `git worktree remove C:\claude\botterter-<topic>` (no `--force`: a refusal means unsaved work), then `git branch -d <branch>`. Tell sessions with overlapping open branches that `main` moved.

**Undo**: `git revert -m 1 <merge commit>` on a branch, then the same steps. Never rewrite `main`'s history.
**Pausing work**: commit it on the branch (`wip: ...`), so that the next session sees it.

## 5. Tests
Full suite in the worktree, Git Bash, in three independent parts (under 2 minutes; about 4 in one piece):
```bash
export PYTHONPATH="$(pwd -W)/src"; mkdir -p tmp
for i in 0 1 2; do
  ls tests/test_*.py | awk -v i=$i 'NR%3==i' | xargs /c/claude/botterter/.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider > tmp/test$i.log 2>&1 &
done; wait; tail -n 3 tmp/test?.log
```
- Every part must end with a line `N passed`. No summary line = a crash (usually memory) = a failure. The PC has 16 GB and runs production: when another session is testing, use one part at a time.
- While working run only the test files of what you change; the full suite before asking for the merge.
- Every bug fix comes with a test that fails without it; every new behaviour with a test.
- Tests use `tmp_path` and `monkeypatch`: no network, no real `state/`, `secrets/` or `data/`, no MT5 terminal, no Discord, no dependence on the clock or on the order of tests.
- Never weaken, skip or delete a test to get a pass. A test that fails on `main` too is reported as such.

## 6. Coding rules
New and changed code follows these. Do not reformat or rename untouched code (it makes other branches conflict).

**Python** (3.12)
- `from __future__ import annotations` first; 4 spaces; lines up to 120 characters; double quotes. Imports: standard library, third party, own package; relative inside `src/botterter`, `from botterter...` in tests. Import heavy or optional packages (discord, MetaTrader5, lightgbm, matplotlib) inside the function that needs them.
- `snake_case` functions, `CamelCase` classes, `UPPER_CASE` constants, `_name` for module-private. Put the unit in the name: `_ms`, `_s`, `_min`, `_pct`, `_bps`, `_r`.
- Type hints on every function signature (`X | None`, `list[str]`).
- One module, one purpose. Look for an existing helper before writing one. A new module stays under about 800 lines; do not grow the ones already larger when a new module would do. CLI commands only parse arguments and print; the logic lives in the domain module.
- **Module docstring**: what it does, and the rules or human decisions behind it. **Comments** say why, not what; a human decision or an incident gets its date (`2026-12-24: ...`).
- **Files**: always `encoding="utf-8"`. State that another process reads is written through `fsutil.write_json` / `replace_atomic`; append-only records are only appended. Paths come from `PROJECT_ROOT`, settings or the domain's `paths()`, never from the current directory.
- **Time**: UTC epoch ms in data, timezone-aware `datetime` elsewhere. MT5 server time is converted only by the existing helpers.
- **Errors**: catch the exception you expect. `except Exception` only at the edge of a loop or job that must survive, with `log.exception` and a comment why. Nothing is swallowed silently. Where money, orders, gates or limits are concerned, missing or unreadable input means **no trade / refused**, never a default.
- **Processes and network**: `subprocess` with an argument list (no `shell=True`), a timeout and no console window (`child.NO_WINDOW`; MT5 programs also `background_window`, `fast_cores`). Every network call has a timeout and limited retries.
- `log = logging.getLogger(__name__)`; `print` only in CLI commands. Never log or commit secrets.
- Tunables go to `config/*.yaml` with a comment, not into code. Risk limits are the human's: change them only when the human gave the value.
- No look-ahead: a value used for a decision at time t is known at t; costs are always charged.
- No dead code, commented-out code or unused options: git keeps the history.

**MQL5**: the style of `mql5/Include/Botterter/Gold/` (header box, include guard, 3-space MetaEditor indentation, `m_` members, `BG_` constants). Numbers come from the generated limits file, never typed into the EA. Every order path checks its return code. A changed framework is compiled before the merge.
**PowerShell scripts**: Windows PowerShell 5.1, ASCII only where possible, safe to run twice.
**Strategy and module files**: never changed after a gate or a forward start, not even whitespace or line endings: the hash is the version. A change is a new name.
**Line endings**: the repo holds LF and CRLF files. New files LF; keep a file's existing ending and never convert it in passing (the whole file would conflict).
**Language**: code, comments, commit messages, rules and wiki in simple English; everything a human reads on Discord, and replies to the human, in Japanese (new alerts follow `ops/alerts.py`).

**Commits**: one logical change each; subject `<area>: <what changed and its effect>` (`gold:`, `ops:`, `fx:`, `eq:`, `hl:`, `wiki:`, `research:`, `reports:`), the reason in the body. Rule changes update the rule file in the same commit; superseded rules go to `agents/rules/changelog.md`.

## 7. Before asking for the merge
- [ ] only files of this task in `git diff --stat main...HEAD`
- [ ] `main` merged in, full suite passed, numbers reported as they are
- [ ] docs, rules, wiki and config comments match the code
- [ ] no secrets, scratch files or debug output
- [ ] overlaps with open branches, restarts and steps left to the human named in the report
