"""The major currencies lane's part of a research run (domain `majors`, 2026-12-28; agent/research.py calls it): fresh
bars before the agent starts, the trials it made and the stop conditions after it. As agent/jp225_run.py."""
from __future__ import annotations

import json
import logging
import time
from pathlib import Path

from ..config import load_settings
from ..fsutil import write_json
from ..fx.majors import bars
from ..fx.majors.registry import RUN_ENV, MajorsRegistry
from ..fx.majors.settings import load_majors_settings, paths
from ..fx.settings import load_fx_settings

log = logging.getLogger(__name__)
BARS_OLD_DAYS = 7.0          # the newest 90 days are hidden: a week-old copy loses nothing
BARS_TOO_OLD_DAYS = 21.0


def stop_reason(root: Path | None = None) -> str | None:
    with MajorsRegistry(root) as reg:
        return reg.stop_reason(load_majors_settings(root)["limits"])


def stopped(skips_log: Path, root: Path | None = None) -> bool:
    """True when the lane is over: no agent starts. Told once, through the skips log the ops service posts."""
    why = stop_reason(root)
    mark = paths(root).stopped
    if why is None:
        mark.unlink(missing_ok=True)
        return False
    log.warning("majors research is over: %s", why)
    if not mark.exists():
        now = time.time()
        with skips_log.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"scheduled": now, "skipped": now, "reason": why + "。続けるかどうかを決めてもらうまで、"
                                "主要通貨の研究は自動で止まります"}, ensure_ascii=False) + "\n")
        write_json(mark, {"at": now, "reason": why})
    return True


def before(run_id: str, env: dict[str, str]) -> tuple[dict[str, str], list[str]]:
    """The agent's environment (its data views leave out every other source of currency prices) and the warnings of the
    bar update."""
    data_dir = load_settings().data_dir
    age, warnings = bars.age_days(data_dir), []
    if age is None or age > BARS_OLD_DAYS:
        said = bars.update(load_fx_settings(), load_majors_settings(), data_dir)
        log.info("%s", said)
        age = bars.age_days(data_dir)
        if age is None or age > BARS_TOO_OLD_DAYS:
            warnings.append(f"主要通貨の 1 分足を更新できていません（{said}）")
    return {**env, RUN_ENV: run_id}, warnings


def after(rec, root: Path | None = None) -> None:
    """What the run measured, for the run log and the 日報."""
    with MajorsRegistry(root) as reg:
        trials = [r for r in reg.trials() if r["run_id"] == rec.run_id]
        sealed = {r["version"]: bool(r["passed"]) for r in reg.seals()}
        total = len(reg.trials())
    for r in trials:
        to = "test failed" if not r["passed"] else {None: "test passed", True: "seal passed", False: "seal failed"}[
            sealed.get(r["version"])]
        rec.strategies.append({"name": r["name"], "version": r["version"], "from": None, "to": to, "family": r["kind"],
                               "path": f"strategies/majors/{r['name']}.py", "report": None})
        if r["passed"] and not (paths(root).root / "wiki" / "majors" / f"{r['name']}.md").exists():
            rec.warnings.append(f"wiki page missing: wiki/majors/{r['name']}.md")
    rec.candidates_touched = {"majors_tests": len(trials), "majors_total": total}
