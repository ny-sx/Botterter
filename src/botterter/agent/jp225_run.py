"""The Nikkei lane's part of a research run (domain `jp225`, 2026-12-27; agent/research.py calls it): fresh bars before
the agent starts, the trials it made and the stop conditions after it."""
from __future__ import annotations

import json
import logging
import time
from pathlib import Path

from ..config import load_settings
from ..fsutil import write_json
from ..fx.jp225 import bars
from ..fx.jp225.registry import RUN_ENV, Jp225Registry
from ..fx.jp225.settings import load_jp225_settings, paths
from ..fx.settings import load_fx_settings

log = logging.getLogger(__name__)
BARS_OLD_DAYS = 7.0          # the newest 90 days are hidden: a week-old copy loses nothing
BARS_TOO_OLD_DAYS = 21.0


def stop_reason(root: Path | None = None) -> str | None:
    with Jp225Registry(root) as reg:
        return reg.stop_reason(load_jp225_settings(load_fx_settings(root))["limits"])


def stopped(skips_log: Path, root: Path | None = None) -> bool:
    """True when the lane is over: no agent starts. Told once, through the skips log the ops service posts."""
    why = stop_reason(root)
    mark = paths(root).stopped
    if why is None:
        mark.unlink(missing_ok=True)
        return False
    log.warning("jp225 research is over: %s", why)
    if not mark.exists():
        now = time.time()
        with skips_log.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"scheduled": now, "skipped": now, "reason": why + "。続けるかどうかを決めてもらうまで、"
                                "日経の研究は自動で止まります"}, ensure_ascii=False) + "\n")
        write_json(mark, {"at": now, "reason": why})
    return True


def before(run_id: str, env: dict[str, str]) -> tuple[dict[str, str], list[str]]:
    """The agent's environment and the warnings of the bar update."""
    cfg = load_fx_settings()
    data_dir = load_settings().data_dir
    age, warnings = bars.age_days(data_dir), []
    if age is None or age > BARS_OLD_DAYS:
        said = bars.update(cfg, load_jp225_settings(cfg), data_dir)
        log.info("%s", said)
        age = bars.age_days(data_dir)
        if age is None or age > BARS_TOO_OLD_DAYS:
            warnings.append(f"日経の 1 分足を更新できていません（{said}）")
    return {**env, RUN_ENV: run_id}, warnings


def after(rec, root: Path | None = None) -> None:
    """What the run measured, for the run log and the 日報."""
    with Jp225Registry(root) as reg:
        trials = [r for r in reg.trials() if r["run_id"] == rec.run_id]
        sealed = {r["version"]: bool(r["passed"]) for r in reg.seals()}
        total = len(reg.trials())
    for r in trials:
        to = "test failed" if not r["passed"] else {None: "test passed", True: "seal passed", False: "seal failed"}[
            sealed.get(r["version"])]
        rec.strategies.append({"name": r["name"], "version": r["version"], "from": None, "to": to, "family": r["kind"],
                               "path": f"strategies/jp225/{r['name']}.py", "report": None})
        if not (paths(root).root / "wiki" / "jp225" / f"{r['name']}.md").exists() and r["passed"]:
            rec.warnings.append(f"wiki page missing: wiki/jp225/{r['name']}.md")
    rec.candidates_touched = {"jp225_tests": len(trials), "jp225_total": total}
