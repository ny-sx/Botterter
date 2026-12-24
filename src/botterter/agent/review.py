"""Independent reviewer: a second headless Claude Code session, told it did not write the strategy and that
its job is to find why it will not work. Runs for strategies that pass the gate. It can read and query but
not edit; a `reject` backed by evidence sends the strategy back to `rejected`. Everything around it
(file hashes, registry changes, records) is deterministic.

Since 2026-12-17 (cross-domain adoption #2) it also reviews equity gate passes (domain "eq"): prompt
agents/prompts/reviewer_eq.md, strategies/eq/, the equity registry. Since 2026-12-18 FX gate passes too (domain "fx":
reviewer_fx.md, strategies/fx/, state/fx_registry.sqlite). Since 2026-12-20 GOLD EA gate passes (domain "gold":
reviewer_gold.md, strategies/gold/*.mqh, state/fx/gold/registry.sqlite; the reviewed name is "<module>@<version>" and
a reject removes the version from the forward host). All domains share state/reviews.jsonl; equity, FX and GOLD
records carry "domain" (records without it are HL)."""
from __future__ import annotations

import hashlib
import json
import logging
import re
import time
from datetime import datetime, timezone
from pathlib import Path

from ..config import PROJECT_ROOT, Settings
from ..pipeline.registry import Registry
from .integrity import Snapshot

log = logging.getLogger(__name__)

PROMPT_FILE = PROJECT_ROOT / "agents" / "prompts" / "reviewer.md"
EQ_PROMPT_FILE = PROJECT_ROOT / "agents" / "prompts" / "reviewer_eq.md"
FX_PROMPT_FILE = PROJECT_ROOT / "agents" / "prompts" / "reviewer_fx.md"     # MT5 / XM (2026-12-18)
GOLD_PROMPT_FILE = PROJECT_ROOT / "agents" / "prompts" / "reviewer_gold.md"  # GOLD EA lane (2026-12-20)
DOMAIN_JA = {"eq": "（株）", "fx": "（FX）", "gold": "（GOLD EA）"}
FILE_GLOB = {"gold": "*.mqh"}


def prompt_file(domain: str) -> Path:
    return {"hl": PROMPT_FILE, "eq": EQ_PROMPT_FILE, "fx": FX_PROMPT_FILE, "gold": GOLD_PROMPT_FILE}[domain]
SETTINGS_FILE = PROJECT_ROOT / "agents" / "reviewer_settings.json"
REVIEWS_LOG = PROJECT_ROOT / "state" / "reviews.jsonl"
REVIEWS_DIR = PROJECT_ROOT / "reports" / "reviews"
VERDICTS = ("ok", "concern", "reject")


def parse_verdict(text: str) -> dict | None:
    """The last JSON object in the agent's final message (fenced or bare) with a valid verdict."""
    blocks = re.findall(r"```(?:json)?\s*(\{.*?\})\s*```", text or "", flags=re.S) or re.findall(r"(\{.*\})", text or "", flags=re.S)
    for b in reversed(blocks):
        try:
            d = json.loads(b)
        except json.JSONDecodeError:
            continue
        if isinstance(d, dict) and d.get("verdict") in VERDICTS:
            d.setdefault("issues", [])
            d.setdefault("summary", "")
            return d
    return None


def _hash_dir(d: Path, pattern: str = "*.py") -> dict[str, str]:
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(d.glob(pattern))}


class GoldReviewRegistry:
    """The GOLD registry seen through the reviewer's registry interface: name = "<module>@<version>"; status "paper"
    while the version waits for or runs in the forward host; a reject records `removed` (the next host build drops
    it)."""

    def __init__(self, root: Path | None = None):
        self.root = root or PROJECT_ROOT

    @staticmethod
    def split(name: str) -> tuple[str, str]:
        mod, _, ver = name.partition("@")
        if not mod or not ver:
            raise ValueError(f"GOLD reviews name <module>@<version>, got {name!r}")
        return mod, ver

    def get(self, name: str) -> dict | None:
        from ..fx.gold.registry import GoldRegistry

        mod, ver = self.split(name)
        with GoldRegistry(root=self.root) as reg:
            res = reg.gate_result(mod, ver)
            if res is None:
                return None
            st = reg.status(mod, ver)
        rep = res["report"] or ""
        src = rep[:-3] + ".mqh" if rep.endswith(".md") else ""
        return {"name": name, "path": src, "last_report": rep,
                "status": "paper" if st in ("waiting", "forward", "candidate") else st}

    def transition(self, name: str, to: str, actor: str, reason: str) -> None:
        from ..fx.gold.registry import GoldRegistry

        if to != "rejected":
            raise ValueError(to)
        mod, ver = self.split(name)
        with GoldRegistry(root=self.root) as reg:
            reg.forward_event(mod, ver, "removed", {"reason": reason, "actor": actor})


def latest_review(name: str, domain: str = "hl", log_path: Path | None = None) -> dict | None:
    p = log_path or REVIEWS_LOG
    if not p.exists():
        return None
    out = None
    for line in p.read_text(encoding="utf-8").splitlines():
        r = json.loads(line)
        if r.get("name") == name and r.get("domain", "hl") == domain:
            out = r
    return out


def _domain_paths(domain: str) -> tuple[Registry, Path]:
    if domain == "eq":
        from ..equity.gate import registry

        return registry(), PROJECT_ROOT / "strategies" / "eq"
    if domain == "fx":
        from ..fx.gate import registry as fx_registry

        return fx_registry(), PROJECT_ROOT / "strategies" / "fx"
    if domain == "gold":
        return GoldReviewRegistry(), PROJECT_ROOT / "strategies" / "gold"
    if domain != "hl":
        raise ValueError(f"unknown domain {domain!r}")
    return Registry(), PROJECT_ROOT / "strategies"


def write_review_report(rec: dict) -> Path:
    REVIEWS_DIR.mkdir(parents=True, exist_ok=True)
    dom = rec.get("domain", "hl")
    path = REVIEWS_DIR / f"{'' if dom == 'hl' else dom + '-'}{rec['name']}_{rec['review_id']}.md"
    mark = {"ok": "✅ ok", "concern": "⚠ concern", "reject": "❌ reject"}.get(rec["verdict"], rec["verdict"])
    lines = [f"# 独立レビュー{DOMAIN_JA.get(dom, '')}: {rec['name']} — **{mark}**", "",
             f"- review: `{rec['review_id']}` ({rec['minutes']:.1f}分, API換算 ${rec.get('cost_usd_equiv') or 0:.2f})",
             f"- 対象レポート: `{rec.get('report')}`", "", rec.get("summary", ""), ""]
    for i in rec.get("issues", []):
        lines += [f"## [{i.get('severity', '?')}] {i.get('title', '')}", "", str(i.get("evidence", "")), ""]
    if rec.get("warnings"):
        lines += ["## 警告", *[f"- {w}" for w in rec["warnings"]], ""]
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


def _rel(p: str | None) -> str:
    """Registry paths are absolute for equity strategies (record_gate stores the resolved path): show them relative."""
    if not p:
        return "?"
    if not Path(p).is_absolute():
        return str(p)
    try:
        return Path(p).resolve().relative_to(PROJECT_ROOT.resolve()).as_posix()
    except ValueError:
        return str(p)


def run_review(settings: Settings, name: str, claude_cmd: list[str] | None = None,
               apply: bool = True, domain: str = "hl") -> dict:
    """Review one strategy. apply=True: a `reject` moves a `paper` strategy to `rejected` (actor reviewer)."""
    from .research import _run_claude, find_claude, gold_data_env, research_env, with_domain_rules

    reg, strat_dir = _domain_paths(domain)
    row = reg.get(name)
    if row is None:
        raise ValueError(f"unknown {domain} strategy {name}")
    a = settings.get("agent", {}) or {}
    review_id = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    run_dir = PROJECT_ROOT / "state" / "agent_runs" / f"review-{'' if domain == 'hl' else domain + '-'}{name}-{review_id}"
    run_dir.mkdir(parents=True, exist_ok=True)
    prompt = (prompt_file(domain).read_text(encoding="utf-8")
              .replace("{review_id}", review_id).replace("{date}", datetime.now(timezone.utc).strftime("%Y-%m-%d"))
              .replace("{name}", name).replace("{path}", _rel(row["path"]))
              .replace("{report}", _rel(row["last_report"])))
    prompt = with_domain_rules(prompt, domain)
    (run_dir / "prompt.md").write_text(prompt, encoding="utf-8")

    snap = Snapshot(run_dir)
    snap.take()
    pattern = FILE_GLOB.get(domain, "*.py")
    before = _hash_dir(strat_dir, pattern)
    backup = {p.name: p.read_bytes() for p in strat_dir.glob(pattern)}

    cmd = claude_cmd or [find_claude(settings), "-p", "--output-format", "json", "--dangerously-skip-permissions",
                         "--settings", str(SETTINGS_FILE), "--no-session-persistence"]
    if not claude_cmd and a.get("reviewer_model"):
        cmd += ["--model", str(a["reviewer_model"])]
    t0 = time.time()
    # the reviewer is an agent session like the research agent: the same data view (HL ends holdout_days before now,
    # Binance bulk and equity data bulk.confirm_days before now). Before 2026-12-17 it inherited the caller's
    # environment and could read the holdout the gate keeps hidden; its findings reach later research runs.
    env = gold_data_env(research_env()) if domain == "gold" else research_env()
    code, timed_out, data = _run_claude(cmd, prompt, float(a.get("reviewer_timeout_minutes", 30)) * 60, run_dir,
                                        env=env)
    rec = {"review_id": review_id, "name": name, "domain": domain, "started": t0, "minutes": (time.time() - t0) / 60,
           "report": row["last_report"], "exit_code": code, "timed_out": timed_out,
           "cost_usd_equiv": data.get("total_cost_usd"), "num_turns": data.get("num_turns"), "warnings": []}

    ir = snap.verify_and_restore()
    if ir.violated:
        rec["warnings"].append(f"protected files changed (restored {ir.restored}, quarantined {ir.quarantined})")
    after = _hash_dir(strat_dir, pattern)
    for fname in set(before) | set(after):
        if before.get(fname) != after.get(fname):
            if fname in backup:
                (strat_dir / fname).write_bytes(backup[fname])
            else:
                (strat_dir / fname).unlink(missing_ok=True)
            rec["warnings"].append(f"reviewer changed {strat_dir.relative_to(PROJECT_ROOT).as_posix()}/{fname} "
                                   f"(reverted)")

    v = parse_verdict(data.get("result") or "")
    if v is None:
        rec.update({"verdict": "error", "summary": "レビュー結果を読み取れませんでした（タイムアウトか出力形式エラー）",
                    "issues": []})
        if timed_out:
            rec["warnings"].append("reviewer timed out")
    else:
        rec.update({"verdict": v["verdict"], "summary": v["summary"], "issues": v["issues"]})

    if apply and rec["verdict"] == "reject" and reg.get(name)["status"] == "paper":
        titles = "; ".join(i.get("title", "") for i in rec["issues"])[:300]
        # the review is part of the gate pipeline: actor 'gate', reason names the reviewer
        reg.transition(name, "rejected", "gate", f"[independent reviewer {review_id}] {titles}")
        rec["applied"] = "paper -> rejected"
    rec["file"] = str(write_review_report(rec).relative_to(PROJECT_ROOT))
    REVIEWS_LOG.parent.mkdir(parents=True, exist_ok=True)
    with open(REVIEWS_LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    log.info("review %s: %s (%s)", name, rec["verdict"], rec["file"])
    return rec
