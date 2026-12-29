"""One fresh call of the model through the Claude Code CLI: no settings, no memory, no MCP, an empty folder, and no tools
except the two web tools of the news call."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from ...child import NO_WINDOW

WEB = "WebSearch,WebFetch"
LIMIT = re.compile(r"usage[ _]limit|limit reached|rate[ _-]?limit|out of (?:extra )?usage|hit your [\w -]*limit|\b429\b", re.I)
_OWN_ENV = re.compile(r"(?i)^(CLAUDE|ANTHROPIC|MAX_THINKING|BOTTERTER)")


def find_claude(configured: str = "") -> str:
    exe = configured or shutil.which("claude") or str(Path(os.environ.get("USERPROFILE", "")) / ".local" / "bin" / "claude.exe")
    if not Path(exe).exists():
        raise FileNotFoundError("claude CLI not found; set agent.claude_path in config/settings.yaml")
    return exe


def command(claude: str, model: str, effort: str, system: str, schema: dict, web: bool) -> list[str]:
    tools = ["--tools", WEB, "--allowedTools", WEB] if web else ["--tools", ""]
    return [claude, "-p", "--output-format", "stream-json", "--verbose", "--model", model, "--effort", effort, *tools,
            "--strict-mcp-config", "--setting-sources", "", "--safe-mode", "--disable-slash-commands",
            "--no-session-persistence", "--system-prompt", system, "--json-schema", json.dumps(schema, ensure_ascii=False)]


def call(claude: str, model: str, effort: str, system: str, text: str, schema: dict, timeout_s: float, web: bool = False) -> dict:
    """{"answer": dict | None, "error", "limit": the usage limit is reached, "sec", "cost", "output_tokens", "searches"}."""
    t0 = time.time()
    out: dict = {"answer": None, "error": None, "limit": False, "cost": None, "output_tokens": None, "searches": 0}
    env = {k: v for k, v in os.environ.items() if not _OWN_ENV.match(k)}
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        try:
            p = subprocess.run(command(claude, model, effort, system, schema, web), input=text, capture_output=True, text=True,
                               encoding="utf-8", errors="replace", cwd=tmp, timeout=timeout_s, env=env, creationflags=NO_WINDOW)
        except subprocess.TimeoutExpired:
            return {**out, "error": "timeout", "sec": round(time.time() - t0, 1)}
    out["sec"] = round(time.time() - t0, 1)
    return {**out, **parse(p.stdout, p.stderr, p.returncode, model)}


def parse(stdout: str, stderr: str, code: int, model: str) -> dict:
    res, models, searches = {}, set(), 0
    for line in stdout.splitlines():
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if e.get("type") == "assistant":
            m = e.get("message") or {}
            models.add(m.get("model"))
            searches += sum(b.get("type") == "tool_use" and b.get("name") in WEB.split(",") for b in m.get("content") or [])
        elif e.get("type") == "result":
            res = e
    out = {"cost": res.get("total_cost_usd"), "output_tokens": (res.get("usage") or {}).get("output_tokens"), "searches": searches}
    said = str(res.get("result") or "")
    if code != 0 or res.get("is_error") or not res:
        tail = (said or stderr or stdout)[-300:]
        # a cut-off stream may hold news or prices: it goes to the sealed record, not into the log
        return {**out, "error": f"exit {code}: {(said or stderr)[-300:] or 'no result'}", "limit": bool(LIMIT.search(tail)), "said": tail}
    if models - {None} != {model}:
        return {**out, "error": f"answered by {sorted(str(m) for m in models)}"}
    a = res.get("structured_output")
    return {**out, "answer": a} if isinstance(a, dict) else {**out, "error": "no answer in the asked form", "said": said[-2000:]}
