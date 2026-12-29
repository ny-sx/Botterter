"""After a Merge click on Discord: push main and restart what the merged files need (2026-12-20, human request).

Before, the merge reply only said which services to restart and the human pushed and restarted by hand.

- **push**: the ops service runs as LocalSystem and has no GitHub login (Git Credential Manager keeps it in the
  user's profile). So ops starts the scheduled task `botterter-autofix-push` (scripts/install_autofix_push_task.ps1,
  the user's account), which runs `botterter autofix-push` = `git push origin main`. It never forces and never pulls:
  when origin has commits main lacks, the push fails and the human is told. The result is state/autofix/push.json.
- **restarts** (LocalSystem may control services and end processes):
  collector / signals = the NSSM services botterter-collector / botterter-signals (Restart-Service);
  fx = the MT5 resident tasks (botterter-fx-bridge-*, -collect, -engine, -engine-lab): their processes are ended and
  the task is started again (ending a task does not end the python it started);
  ops = this process: it leaves the event loop (every task cancelled, the Discord client closed) and exits with
  code 3; NSSM starts it again (AppExit Restart). The new process reports that it is back. The new code is loaded in a
  process of its own first (`start_error`): an ops that does not come back takes the app and Discord with it.
  signals and ops wait for a quiet minute: not HH:05..HH:24 (signals at HH:11, live at HH:13, the fast lane's HH:11
  entries), not around the 15-minute event scan (minute 7 mod 15), and not within 10 minutes of an equity order
  window (eq_runtime). ops goes last, after the other restarts and the push trigger, and not in the middle of an
  operation on the GOLD account or of a merge (2026-12-25).
  A service that the human set to manual start stays stopped (2026-12-25): `Restart-Service` would start it.
What is pending lives in the pin store (secrets/runtime, which the research agent cannot write), so it survives the
ops restart. Settings: agent.autofix.post_merge {push, restart} (default on).

The human can also ask for the restart of ops from the GOLD app (human request 2026-12-25: a change reaches the app
while they are away from the PC): `ask_ops_restart`, the same quiet minute and the same messages.
"""
from __future__ import annotations

import asyncio
import base64
import json
import logging
import os
import re
import subprocess
import sys
import time
from collections.abc import Awaitable, Callable
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import TYPE_CHECKING

from ..child import NO_WINDOW
from ..config import PROJECT_ROOT
from .alerts import service_paused

if TYPE_CHECKING:
    from .autofix_watch import AutofixStore

log = logging.getLogger(__name__)

JST = timezone(timedelta(hours=9))
STARTED = time.time()                    # this process's start: tells the restarted ops from the one that asked
SERVICES = {"collector": "botterter-collector", "signals": "botterter-signals", "ops": "botterter-ops"}
ORDER = ("collector", "fx", "signals", "ops")      # ops last: it ends this process
NEEDS_QUIET = {"signals", "ops"}
PUSH_TASK = "botterter-autofix-push"
PUSH_RESULT = PROJECT_ROOT / "state" / "autofix" / "push.json"
PUSH_TIMEOUT_S = 600                     # no result this long after the trigger: the task did not run
OPS_EXIT_CODE = 3
BUSY_MAX_S = 420                         # 「MT5 を再起動」 may take 330 s (gold_panel); one that hangs holds ops no longer
FX_RESIDENT = re.compile(r"^botterter-fx-(bridge-.+|collect|engine|engine-lab)$")


def fx_task_command(execute: str, arguments: str) -> str | None:
    """The botterter command an MT5 resident task runs ("fx bridge xm_std_demo"), from its action: either
    botterterw.exe / botterter.exe with the command as arguments (scripts/install_fx_tasks.ps1 since 2026-12-20) or
    powershell.exe -Command & '<...>\botterter.exe' <command> (before). None if neither."""
    if re.search(r"botterterw?\.exe$", (execute or "").strip().strip('"'), re.I):
        return (arguments or "").strip() or None
    m = re.search(r"botterterw?\.exe'?\s+(.+?)\s*$", arguments or "")
    return m.group(1).strip() if m else None


AT_PC = "PC での作業が要ります（スマホからはできません）"
NOT_PUSHED = ("マージは済んでいて、PC の動作には影響しません。GitHub の控えが古いままになるだけなので、急ぎません。"
              f"控えの更新には {AT_PC}: `git push origin main`。")
HARMLESS = "本番の EA と建玉には影響しません。"
OPS_AGAIN = f"もう一度試すときは、アプリの「設定」にある ops の「再起動」を押してください。それでもだめなら、{AT_PC}"
LABEL = {"collector": "データ収集（collector）", "signals": "シグナル（signals）", "ops": "ops", "fx": "FX 常駐タスク"}


APP = "アプリの本体（ops）"            # its name for the one who pressed 再起動 in the app; the other domains know it as ops


def _named(r: dict) -> str:
    return APP if r.get("asked") and r.get("domain") == "gold" else "ops "


def fenced(text: str) -> str:
    """A program's own words as a block below the text ("" if it said nothing). The fences are lines of their own:
    the app drops what stands next to one."""
    text = text.replace("```", "'''").strip()
    return f"\n```\n{text}\n```" if text else ""


def config(settings=None) -> dict:
    try:
        if settings is None:
            from ..config import load_settings

            settings = load_settings()
        c = ((settings.get("agent", {}) or {}).get("autofix", {}) or {}).get("post_merge", {}) or {}
    except Exception:  # noqa: BLE001
        c = {}
    return {"push": bool(c.get("push", True)), "restart": bool(c.get("restart", True))}


# ------------------------------------------------------------------------------------------------ what to restart
def _module(path: str) -> str:
    mod = path[len("src/"):-len(".py")].replace("/", ".")
    return mod[:-len(".__init__")] if mod.endswith(".__init__") else mod


def restart_hints(files: list[str], loaded: set[str] | frozenset[str] = frozenset()) -> list[str]:
    """Processes that keep old code after a merge of `files`. `loaded` = the modules the ops process has imported
    (sys.modules at merge time): a module ops has not imported yet is read fresh when it first is."""
    hints = set()
    for f in files:
        if f.startswith("src/botterter/ops/gold_app/web/"):      # ops reads the app's pages once, at its start
            hints.add("ops")
        if not (f.startswith("src/botterter/") and f.endswith(".py")):
            continue
        rel = f[len("src/botterter/"):]
        top = rel.split("/")[0] if "/" in rel else None          # None: a top-level module (config, cli, ...)
        if top not in ("agent", "collectors"):                   # agent code runs in fresh scheduled processes
            hints.add("signals")                                 # the strategy / data / scanner stack
        if top in (None, "collectors", "adapters", "data"):
            hints.add("collector")
        if top in (None, "fx", "data"):
            hints.add("fx")
        if top in (None, "ops") or _module(f) in loaded:
            hints.add("ops")
    return sorted(hints)


def quiet_reason(now: float, eq_busy: Callable[[float], bool] | None = None) -> str | None:
    """Why signals / ops must not restart at `now` (None: they may)."""
    m = time.gmtime(now).tm_min
    if 5 <= m < 25:
        return "毎時の実行（HH:05〜HH:24）"
    if 6 <= m % 15 <= 10:
        return "15 分ごとのイベント検出の前後"
    try:
        if eq_busy is not None and eq_busy(now):
            return "株の発注時間帯の前後"
    except Exception:  # noqa: BLE001
        log.exception("equity window check failed")
    return None


# ---------------------------------------------------------------------------- asked for by the human (GOLD app)
# what run_ops, cmd_ops and discord_bot need at the start; most of it is imported inside functions
STARTS = ("import botterter.cli, botterter.ops.app, botterter.ops.discord_bot, botterter.ops.autofix_watch\n"
          "import botterter.ops.live, botterter.ops.live_monitor, botterter.ops.venue_watch, botterter.ops.events\n"
          "import botterter.ops.fastlane, botterter.ops.eq_runtime, botterter.ops.equity_watch, botterter.equity.gate\n"
          "import botterter.ops.eq_discord, botterter.ops.fx_watch, botterter.ops.gold_watch\n"
          "import botterter.ops.jp225_watch, botterter.ops.majors_watch, botterter.ops.ai_trader_watch\n"
          "import botterter.ops.gold_panel, botterter.ops.gold_manual, botterter.ops.gold_app.fan\n"
          "from botterter.config import PROJECT_ROOT, load_settings\nload_settings()\n"
          "from botterter.fx.gold.settings import load_gold_limits, load_gold_settings\n"
          "from botterter.fx.settings import SETTINGS_FILE, load_fx_settings\n"
          "if (PROJECT_ROOT / 'config' / SETTINGS_FILE).exists():\n"        # a PC without MT5 has none
          "    load_gold_settings(load_fx_settings())\n    load_gold_limits()\n")


def start_error() -> str | None:
    """Why the code on the disk would not start (None: it loads), tried in a process of its own. Nobody may be at the
    PC to repair an ops that does not come back."""
    try:
        r = subprocess.run([sys.executable, "-c", STARTS], cwd=PROJECT_ROOT, capture_output=True, timeout=120,
                           creationflags=NO_WINDOW)
    except subprocess.TimeoutExpired as e:
        return f"{e.timeout:.0f} 秒たっても読み込みが終わりませんでした"
    except OSError as e:
        return f"{type(e).__name__}: {e}"
    said = r.stderr.decode("utf-8", "replace").strip()
    return None if r.returncode == 0 else (said.splitlines() or [f"exit code {r.returncode}"])[-1][:300]


def _runs_on(why: str, detail: str = "") -> str:
    """Behind 「再起動しません」, for someone who may be away from the PC."""
    return (f"{why}、アプリも Discord も戻らなくなるおそれがあるためです。\n"
            "いまの ops が、前のコードのまま動き続けます。アプリ・Discord・警報は今までどおり使えます。"
            f"{HARMLESS}\n{OPS_AGAIN}。"
            "直る前に PC が再起動すると、アプリと Discord は止まるおそれがあります。"
            + (f"\n詳細: {detail}" if detail else ""))


NOT_LOADED = "新しいコードか設定を読み込めず"
NO_SERVICE = "ops が Windows のサービスとして動いていることを確かめられず"


def _begins(now: float, eq_busy: Callable[[float], bool] | None) -> str:
    """When a restart asked for at `now` begins: PostMerge looks once a minute, and that look has to fall into a quiet
    one, too. Shortly before the quiet ends it may still begin at once: told is the later time."""
    for t in range(int(now), int(now) + 6 * 3600, 60):
        if not (quiet_reason(t, eq_busy) or quiet_reason(t + 90, eq_busy)):
            return "1〜2 分で始めます" if t == int(now) else \
                f"ほかの処理を避けて、{datetime.fromtimestamp(t, JST):%H:%M} ごろに始めます"
    return "ほかの処理が終わってから始めます"


def ask_ops_restart(store: AutofixStore, now: float | None = None,
                    eq_busy: Callable[[float], bool] | None = None) -> str:
    """The restart of ops for the human: queued for PostMerge, which does it at the next quiet minute. eq_busy: as
    PostMerge has it (the order windows of the US stocks, up to an hour each)."""
    why = start_error()
    if why:
        return f"再起動しません。{_runs_on(NOT_LOADED, why)}"
    now = time.time() if now is None else now
    with store.transaction() as d:
        r = d.setdefault("post_merge", {}).setdefault("restart", {}).setdefault("ops", {"fixes": [], "since": now})
        r.update(asked=True, domain="gold")
    return (f"🔄 {APP}の再起動を受け付けました。{_begins(now, eq_busy)}。ほかの操作の途中なら、その終わりを待ちます。"
            "終わったら、お知らせと Discord に出ます。")


def _for(r: dict) -> str:
    """What a restart of ops is for."""
    return "、".join([f"自動修正 {', '.join(r['fixes'])}"] * bool(r["fixes"]) + ["アプリからの操作"] * bool(r.get("asked")))


# ------------------------------------------------------------------------------------------------ OS actions
def _ps(script: str, timeout: float = 180) -> tuple[bool, str]:
    # UTF-8, not the OEM code page; errors as plain text on stdout (with -EncodedCommand they arrive as CLIXML)
    script = ("[Console]::OutputEncoding = [Text.Encoding]::UTF8; $ProgressPreference = 'SilentlyContinue'; "
              "try { " + script + " } catch { Write-Output ('ERROR: ' + $_.Exception.Message); exit 1 }")
    enc = base64.b64encode(script.encode("utf-16-le")).decode()     # no quoting through the command line
    try:
        r = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-EncodedCommand", enc],
                           capture_output=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as e:
        return False, f"{type(e).__name__}: {e}"
    out, err = (x.decode("utf-8", "replace").strip() for x in (r.stdout, r.stderr))
    return (True, out) if r.returncode == 0 else (False, (out + "\n" + err).strip())


class Runner:
    """What actually touches Windows (replaced by a fake in tests)."""

    def paused(self, name: str) -> bool:
        """The human stopped the service. Never true of ops: it runs this."""
        return name != SERVICES["ops"] and service_paused(name)

    def start_error(self) -> str | None:
        return start_error()

    def restart_service(self, name: str) -> tuple[bool, str]:
        ok, out = _ps(f"$ErrorActionPreference='Stop'; Restart-Service -Name '{name}' -Force; "
                      f"(Get-Service -Name '{name}').Status")
        return ok and out.splitlines()[-1:] == ["Running"], out

    def restart_fx_tasks(self) -> list[tuple[str, bool, str]]:
        """Each enabled MT5 resident task: end the processes running its command line, then start the task."""
        ok, out = _ps("Get-ScheduledTask -TaskName 'botterter-fx-*' | Where-Object { $_.State -ne 'Disabled' } | "
                      "ForEach-Object { $_.TaskName + '|' + $_.Actions[0].Execute + '|' + $_.Actions[0].Arguments }")
        if not ok:
            return [("botterter-fx-*", False, out)]
        res = []
        for line in out.splitlines():
            name, _, rest = line.strip().partition("|")
            if not FX_RESIDENT.match(name):
                continue
            execute, _, args = rest.partition("|")
            command = fx_task_command(execute, args)
            if not command:
                res.append((name, False, f"コマンドを読めません: {execute[:100]} {args[:200]}"))
                continue
            cmd = re.escape(command).replace("'", "''")
            # botterterw.exe / pythonw.exe: the tasks start without a console since 2026-12-20 (install_fx_tasks.ps1)
            ok, msg = _ps(
                "$ErrorActionPreference='Stop'; "
                "$p = Get-CimInstance Win32_Process -Filter \"Name='botterter.exe' or Name='python.exe' or "
                "Name='botterterw.exe' or Name='pythonw.exe'\" | "
                f"Where-Object {{ $_.CommandLine -match 'botterterw?\\.exe\"?\\s+{cmd}\\s*$' }}; "
                "foreach ($x in $p) { Stop-Process -Id $x.ProcessId -Force -ErrorAction SilentlyContinue }; "
                f"Start-Sleep -Seconds 3; Start-ScheduledTask -TaskName '{name}'; Start-Sleep -Seconds 5; "
                f"\"$(@($p).Count) $((Get-ScheduledTask -TaskName '{name}').State)\"")
            msg = msg.splitlines()[-1] if msg else ""
            if ok:
                ended, _, state = msg.partition(" ")
                ok = state == "Running"                            # else it ended at once, with the new code
                msg = f"動いていた {ended} 個を止めて、始め直しました" if ok else "始め直しましたが、動いていません"
            res.append((name, ok, msg))
        return res

    def start_push_task(self) -> tuple[bool, str]:
        return _ps(f"$ErrorActionPreference='Stop'; Start-ScheduledTask -TaskName '{PUSH_TASK}'", timeout=60)

    def under_service(self, service: str = SERVICES["ops"]) -> bool:
        """True when this process descends from the NSSM service's process (so exiting means a restart)."""
        ok, out = _ps(
            f"$s = (Get-CimInstance Win32_Service -Filter \"Name='{service}'\").ProcessId; $p = {os.getpid()}; "
            "for ($i = 0; $i -lt 8 -and $p; $i++) { if ($p -eq $s) { 'yes'; break }; "
            "$p = (Get-CimInstance Win32_Process -Filter \"ProcessId=$p\").ParentProcessId }", timeout=60)
        return ok and "yes" in out.split()


# ------------------------------------------------------------------------------------------------ push (user task)
def push_main(result: Path | None = None) -> dict:
    """`botterter autofix-push` (the user's scheduled task): git push origin main, never forced."""
    from ..agent.gitlog import git_exe

    result = result or PUSH_RESULT
    result.parent.mkdir(parents=True, exist_ok=True)
    rec: dict = {"started": time.time(), "done": False}
    result.write_text(json.dumps(rec), encoding="utf-8")
    git = git_exe()
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "GCM_INTERACTIVE": "never"}   # never wait for a login window
    try:
        if not git:
            raise RuntimeError("git not found")
        r = subprocess.run([git, "push", "origin", "main"], cwd=PROJECT_ROOT, capture_output=True, timeout=180,
                           env=env)
        head = subprocess.run([git, "rev-parse", "--short", "main"], cwd=PROJECT_ROOT, capture_output=True,
                              timeout=30).stdout.decode().strip()
        rec.update(ok=r.returncode == 0, out=(r.stdout + r.stderr).decode("utf-8", "replace").strip()[-1500:],
                   head=head)
    except Exception as e:  # noqa: BLE001
        rec.update(ok=False, out=f"{type(e).__name__}: {e}")
    rec.update(done=True, finished=time.time())
    result.write_text(json.dumps(rec, ensure_ascii=False), encoding="utf-8")
    return rec


# ------------------------------------------------------------------------------------------------ queue + steps
def leave_stopped(hints: list[str], runner: Runner) -> tuple[list[str], str]:
    """What to restart, and the sentence about the services that stay stopped ("": none). signals started by a merge
    would let the HL fast lane trade real money that the human has paused (found 2026-12-25)."""
    off = [h for h in hints if h in SERVICES and runner.paused(SERVICES[h])]
    return ([h for h in hints if h not in off],
            f"{'と'.join(LABEL[h] for h in off)}は停止中（手動起動の設定）のため再起動しません。" if off else "")


def enqueue(d: dict, fix_id: str, domain: str, hints: list[str], cfg: dict, now: float | None = None,
            runner: Runner | None = None) -> str:
    """Record what the merge of `fix_id` needs (in the pin store dict `d`, saved by the caller); the reply's tail."""
    now = time.time() if now is None else now
    hints, off = leave_stopped(hints, runner or Runner())
    pm = d.setdefault("post_merge", {})
    parts = []
    if cfg["push"]:
        p = pm.get("push") or {"fixes": []}
        p.update(fixes=sorted(set(p["fixes"]) | {fix_id}), domain=domain, requested=now, triggered=None)
        pm["push"] = p
        parts.append("GitHub への push ")
    if hints and cfg["restart"]:
        rs = pm.setdefault("restart", {})
        for h in hints:
            r = rs.get(h) or {"fixes": [], "since": now}
            r.update(fixes=sorted(set(r["fixes"]) | {fix_id}), domain=domain)
            rs[h] = r
        parts.append("".join(f"「{LABEL[h]}」" for h in hints) + "の再起動")
    said = "と、".join(parts) + "は自動で行い、終わったら結果を知らせます。" if parts else ""
    if not hints:
        said += "次の実行から反映されます（再起動不要）。"
    elif not cfg["restart"]:
        said += f"反映には再起動が必要です: {', '.join(LABEL[h] for h in hints)}（自動再起動はオフ）。"
    elif "ops" in hints:
        said += "ops の再起動は静かな時間（毎時の実行や株の発注を避けて）まで待ちます。"
    return f"{said}\n{off}" if off else said


class PostMerge:
    """Runs inside AutofixWatch.check() every minute."""

    def __init__(self, store, emit: Callable[[str, str], Awaitable[None]], runner: Runner | None = None,
                 eq_busy: Callable[[float], bool] | None = None, on_ops_restart: Callable[[], None] | None = None,
                 drained: Callable[[], bool] | None = None, clock: Callable[[], float] = time.time,
                 push_result: Path | None = None, started: float | None = None,
                 busy: Callable[[], bool] | None = None):
        self.store = store
        self.emit = emit                       # (domain, text)
        self.runner = runner or Runner()
        self.eq_busy = eq_busy
        self.on_ops_restart = on_ops_restart
        self.drained = drained
        self.clock = clock
        self.push_result = push_result or PUSH_RESULT
        self.started = STARTED if started is None else started
        self.busy = busy or (lambda: False)    # an operation is being done that a restart of ops would cut off
        self.busy_since: float | None = None

    # Every change to the store is one short transaction (load, change, save under the store's lock): the Merge
    # button runs in a thread and writes the same file. No lock is held across an await.
    def _pm(self, d: dict) -> dict:
        return d.get("post_merge") or {}

    async def step(self) -> None:
        with self.store.transaction() as d:
            if not self._pm(d):
                d.pop("post_merge", None)
                return
        await self._ops_back()
        await self._push()
        await self._restarts()

    async def _ops_back(self) -> None:
        with self.store.transaction() as d:
            pm = self._pm(d)
            r = pm.get("ops_restarting")
            if not r:
                return
            if r["at"] < self.started:
                text = f"✅ {_named(r)}を再起動しました（{_for(r)}）。新しいコードで動いています。"
            elif self.clock() - r["at"] > 600:
                text = (f"⚠ {_named(r)}の再起動が終わりませんでした（{_for(r)}）。前のコードのまま動いています。{OPS_AGAIN}: "
                        f"`nssm restart {SERVICES['ops']}`。")
            else:
                return
            pm.pop("ops_restarting")
        await self.emit(r.get("domain", "hl"), text)

    async def _push(self) -> None:
        with self.store.transaction() as d:
            p = dict(self._pm(d).get("push") or {})
        if not p:
            return
        now = self.clock()
        res = _read(self.push_result)
        fixes = ", ".join(p["fixes"])
        if p.get("triggered") is None:
            if res and not res.get("done") and now - res.get("started", 0) < 300:
                return                                            # a push is running: trigger after it
            ok, out = await asyncio.to_thread(self.runner.start_push_task)
            with self.store.transaction() as d:
                cur = self._pm(d).get("push")
                if cur is None:
                    return
                if ok:
                    cur["triggered"] = now
                else:
                    d["post_merge"].pop("push")
            if not ok:
                await self.emit(p["domain"], f"⚠ GitHub への push を始められませんでした（自動修正 {fixes}）。{NOT_PUSHED}"
                                             f"タスク `{PUSH_TASK}` がなければ、`scripts/install_autofix_push_task.ps1` で"
                                             f"登録します。{fenced(out[-500:])}")
            return
        if res and res.get("done") and res.get("started", 0) >= p["triggered"] - 5:
            if res.get("ok"):
                text = f"⬆ main を GitHub に push しました（`{res.get('head', '?')}`、自動修正 {fixes}）。"
            else:
                text = (f"⚠ GitHub への push に失敗しました（自動修正 {fixes}）。{NOT_PUSHED}GitHub にだけあるコミットが"
                        f"あれば、先に取り込みます。{fenced(str(res.get('out', ''))[-800:])}")
        elif now - p["triggered"] > PUSH_TIMEOUT_S:
            text = (f"⚠ GitHub への push の結果が {PUSH_TIMEOUT_S // 60} 分たっても届きません（自動修正 {fixes}）。"
                    f"PC にだれもログオンしていない間は動かない処理です。{NOT_PUSHED}")
        else:
            return
        with self.store.transaction() as d:
            cur = self._pm(d).get("push")
            if cur is None or cur.get("triggered") != p["triggered"]:
                return                                            # a newer merge asked for another push meanwhile
            d["post_merge"].pop("push")
        await self.emit(p["domain"], text)

    def _held(self) -> bool:
        """An operation is being done, and not for so long already that it must be hanging."""
        if not self.busy():
            self.busy_since = None
            return False
        if self.busy_since is None:
            self.busy_since = self.clock()
        return self.clock() - self.busy_since < BUSY_MAX_S

    def _next(self, pm: dict) -> str | None:
        rs = pm.get("restart") or {}
        for key in (k for k in ORDER if k in rs):
            if key == "ops" and self._held():                      # asked in every minute, quiet or not
                continue
            if key in NEEDS_QUIET and quiet_reason(self.clock(), self.eq_busy):
                continue
            if key == "ops" and (any(k in rs for k in ORDER if k != "ops")
                                 or (pm.get("push") and pm["push"].get("triggered") is None)):
                continue                                           # the others first, and the push triggered
            return key
        return None

    def _take(self, d: dict, key: str) -> dict:
        pm = self._pm(d)
        r = pm["restart"].pop(key)
        if not pm["restart"]:
            pm.pop("restart")
        return r

    async def _restarts(self) -> None:
        while True:
            with self.store.transaction() as d:
                key = self._next(self._pm(d))
                if key is None:
                    return
                if key != "ops":
                    r = self._take(d, key)
            if key == "ops":
                return await self._restart_ops()
            fixes = ", ".join(r["fixes"])
            go, off = leave_stopped([key], self.runner)            # stopped after the merge
            if not go:
                text = f"{off}次に動かすときから新しいコードになります（自動修正 {fixes}）。"
            elif key == "fx":
                res = await asyncio.to_thread(self.runner.restart_fx_tasks)
                if not res:
                    text = f"FX 常駐タスクは、登録がないか停止中のため再起動しません（自動修正 {fixes}）。"
                else:
                    text = (f"♻ FX 常駐タスクを再起動しました（自動修正 {fixes}）。" if all(ok for _, ok, _ in res) else
                            f"⚠ FX 常駐タスクの再起動に失敗しました（自動修正 {fixes}）。{HARMLESS}{AT_PC}。")
                    text += "".join(f"\n・{n}: {'OK' if ok else '失敗'} {m[-200:]}" for n, ok, m in res)
            else:
                ok, out = await asyncio.to_thread(self.runner.restart_service, SERVICES[key])
                text = (f"♻ {LABEL[key]}を再起動しました（自動修正 {fixes}）。" if ok else
                        f"⚠ {LABEL[key]}の再起動に失敗しました（自動修正 {fixes}）。{HARMLESS}{AT_PC}: "
                        f"`nssm restart {SERVICES[key]}`。{fenced(out[-600:])}")
            await self.emit(r.get("domain", "hl"), text)

    async def _restart_ops(self) -> None:
        under = self.on_ops_restart is not None and await asyncio.to_thread(self.runner.under_service)
        why = await asyncio.to_thread(self.runner.start_error) if under else None
        with self.store.transaction() as d:
            if "ops" not in (self._pm(d).get("restart") or {}) or self._held():
                return
            r = self._take(d, "ops")
            if under and not why:
                d["post_merge"]["ops_restarting"] = {"at": self.clock(), "fixes": r["fixes"],
                                                     "asked": bool(r.get("asked")), "domain": r.get("domain", "hl")}
        dom, what = r.get("domain", "hl"), _for(r)
        if why or not under:
            log.warning("ops not restarted: %s", why or "not under the service")
            said = _runs_on(NOT_LOADED, why) if why else _runs_on(NO_SERVICE)
            return await self.emit(dom, f"⚠ {_named(r)}を再起動しません（{what}）。{said}")
        await self.emit(dom, f"♻ {_named(r)}を再起動します（{what}）。1 分ほど、アプリと Discord の操作が使えません。{HARMLESS}")
        while True:
            held = self._held()                                   # one begun since: its answer has to go out as well
            for _ in range(30):                                   # let the Discord client send the messages
                if self.drained is None or self.drained():
                    break
                await asyncio.sleep(1)
            await asyncio.sleep(5)
            if not held and not self._held():
                break
        log.warning("ops restarting: %s%s", what, ", though an operation is still running" if self.busy() else "")
        self.on_ops_restart()


def _read(p: Path) -> dict | None:
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def exit_for_restart() -> None:
    """Called after asyncio.run returned (every loop cancelled, the Discord client closed). os._exit, not sys.exit:
    a leftover non-daemon thread must not keep a half-stopped ops alive, which NSSM would never restart."""
    logging.shutdown()
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(OPS_EXIT_CODE)
