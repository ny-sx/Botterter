"""Red team of the GOLD lane: a fresh headless Claude Code session that tries to kill an idea before its gate run
(human decision 2026-12-29). The gate judges results; it cannot see how the evidence was made (a baseline on the wrong
side, years left out, a neighbour picked afterwards, close modules missing from the overlap). The test it passed first:
8 of 8 planted defects found, 0 of 8 clean files stopped (wiki/fx_gold/ai_process_20261229.md).

  - When: at the end of a GOLD research run, for every gate job still queued without a check. The worker waits
    meanwhile (research.lock), so a stopped version never reaches the gate and uses no look at the hidden days.
  - A stop needs a named kind of defect and evidence. The job becomes `returned`; the version may be sent once more
    after the defect was fixed (GoldRegistry.resend), a second stop is final. The gate and its bars are unchanged.
  - The research AI sees only the kind of defect (`botterter fx gold status`, the daily report). The evidence stays in
    state/fx/gold/ (closed to research sessions) and goes to the human (ops/gold_watch.py), so that an idea is not
    worded around the check.
  - A check that fails (timeout, unreadable answer) lets the job through as before, with a warning."""
from __future__ import annotations

import json
import logging
import re
from datetime import datetime, timezone
from pathlib import Path

from ..config import PROJECT_ROOT, Settings

log = logging.getLogger(__name__)

PROMPT_FILE = PROJECT_ROOT / "agents" / "prompts" / "redteam_gold.md"
SETTINGS_FILE = PROJECT_ROOT / "agents" / "reviewer_settings.json"
TOOLS = "Read,Grep,Glob"
CATEGORY_JA = {"baseline": "無作為との比べ方", "period": "期間の選び方", "selection": "結果を見た後の選び直し",
               "seen": "見て生まれた案の印", "overlap": "今の戦略との重なり", "cost": "コスト", "code": "コード"}


def parse(text: str) -> dict | None:
    """The answer, or None: the last JSON object with a verdict; a stop only with a known category and evidence."""
    for m in reversed(re.findall(r"```(?:json)?\s*(\{.*?\})\s*```", text or "", re.S) or
                      re.findall(r"(\{.*\})", text or "", re.S)):
        try:
            d = json.loads(m)
        except json.JSONDecodeError:
            continue
        if not isinstance(d, dict) or d.get("verdict") not in ("stop", "pass"):
            continue
        stop, evidence, notes = d["verdict"] == "stop", str(d.get("evidence") or "").strip(), d.get("notes")
        if stop and (d.get("category") not in CATEGORY_JA or not evidence):
            return None
        return {"verdict": d["verdict"], "category": d["category"] if stop else "none", "evidence": evidence,
                "notes": [str(n) for n in notes] if isinstance(notes, list) else []}
    return None


def _forward_list(root: Path) -> str:
    from ..fx.gold.registry import GoldRegistry
    from ..fx.gold.summaries import summary_line

    with GoldRegistry(root=root) as reg:
        names = sorted({r["name"] for r in reg.gate_results(passed=True)
                        if reg.status(r["name"], r["version"]) in ("forward", "candidate", "approved", "live", "bench",
                                                                   "bench ready")})
    return "\n".join(f"- {n}: {summary_line(n, root)}" for n in names) or "- none"


def check(settings: Settings, name: str, version: str, root: Path | None = None,
          claude_cmd: list[str] | None = None) -> dict:
    """One check of one version. Its answer (parse), or {"verdict": "error", "evidence": why}; with id and cost."""
    from ..fx.gold.mql import load_pinned
    from ..fx.gold.settings import paths
    from .research import _run_claude, find_claude, gold_data_env, research_env

    root = root or PROJECT_ROOT
    a = settings.get("agent", {}) or {}
    now = datetime.now(timezone.utc)
    review_id = now.strftime("%Y%m%d-%H%M%S")
    run_dir = paths(root).state / "redteam" / f"{name}-{version}-{review_id}"
    run_dir.mkdir(parents=True, exist_ok=True)
    prompt = PROMPT_FILE.read_text(encoding="utf-8")
    # the module as text: the gate runs this version, and the file in strategies/ may have been changed since it was sent
    for k, v in (("review_id", review_id), ("date", now.strftime("%Y-%m-%d")), ("name", name), ("version", version),
                 ("page", f"wiki/fx_gold/{name}.md"), ("forward", _forward_list(root)),
                 ("module", load_pinned(name, version, root).text)):
        prompt = prompt.replace("{" + k + "}", v)
    (run_dir / "prompt.md").write_text(prompt, encoding="utf-8")
    cmd = claude_cmd or [find_claude(settings), "-p", "--output-format", "json", "--dangerously-skip-permissions",
                         "--tools", TOOLS, "--settings", str(SETTINGS_FILE), "--no-session-persistence"]
    if not claude_cmd and a.get("reviewer_model"):
        cmd += ["--model", str(a["reviewer_model"])]
    _code, timed_out, data = _run_claude(cmd, prompt, float(a.get("redteam_timeout_minutes", 15)) * 60, run_dir,
                                         env=gold_data_env(research_env()))
    out = parse(data.get("result") or "") or {"verdict": "error", "category": "none", "notes": [],
                                              "evidence": "timeout" if timed_out else "no readable answer"}
    return {**out, "id": review_id, "cost_usd_equiv": data.get("total_cost_usd")}


def check_queued(settings: Settings, root: Path | None = None, checker=None) -> tuple[list[dict], list[str]]:
    """Check every queued gate job that has none yet. Returns ([{name, version, verdict, category}], warnings): neither
    holds the evidence, because both reach the daily report, which research runs read."""
    from ..fx.gold.registry import GoldRegistry

    out, warnings = [], []
    with GoldRegistry(root=root) as reg:
        jobs = [j for j in reg.jobs("queued") if "redteam" not in json.loads(j["state_json"] or "{}")]
        for j in jobs:
            name, version = j["name"], j["version"]
            try:
                res = (checker or check)(settings, name, version, root)
            except Exception as e:  # noqa: BLE001 - an extra check: the gate goes on without it, as before
                log.exception("red team check of %s failed", name)
                res = {"verdict": "error", "category": "none", "evidence": str(e), "notes": []}
            if res["verdict"] == "error":
                warnings.append(f"red team check of {name}@{version} failed ({res['evidence']}): sent to the gate "
                                "unchecked")
                continue
            reg.update_job(int(j["id"]), "returned" if res["verdict"] == "stop" else None, {"redteam": res})
            out.append({"name": name, "version": version, "verdict": res["verdict"], "category": res["category"]})
    return out, warnings
