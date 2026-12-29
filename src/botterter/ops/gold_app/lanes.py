"""The research-only lanes in the GOLD app (2026-12-29, human request): the Nikkei 225 and the major currencies. They
post to GOLD's channel and to the app (ops/jp225_watch.py, ops/majors_watch.py), so the page 研究 has their 日報 too,
with how much of the lane's limits is used. Nothing in here writes, and no figure of the sealed years is read."""
from __future__ import annotations

import logging
import sqlite3
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from ...fx.jp225 import settings as jp225
from ...fx.jp225.registry import WEEK_S, Jp225Registry
from ...fx.majors import settings as majors
from ...fx.majors.registry import MajorsRegistry
from ...fx.settings import load_fx_settings
from ..autofix_watch import DOMAIN_JA

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Lane:
    key: str                                    # the domain of its runs, its files and its scheduled task
    registry: type[Jp225Registry]
    limits: Callable[[Path | None], dict]

    @property
    def name(self) -> str:
        return DOMAIN_JA[self.key]


LANES = (Lane("jp225", Jp225Registry, lambda root: jp225.load_jp225_settings(load_fx_settings(root))["limits"]),
         Lane("majors", MajorsRegistry, lambda root: majors.load_majors_settings(root)["limits"]))


def of(report_id: str) -> tuple[Lane, str] | None:
    """The lane and the run of a 日報's address (`<lane>-<run>`, as ops posts it); None: one of GOLD's own."""
    key, _, run_id = report_id.partition("-")
    return next(((lane, run_id) for lane in LANES if lane.key == key), None)


def progress(lane: Lane, root: Path | None) -> dict | None:
    """How far the lane is: the ideas and the looks at the sealed years that are used, of how many; until: when its
    weeks are over; stopped: why it is over. None: not known, the page comes without it."""
    if not lane.registry.file(root).exists():   # looking creates no file
        return None
    try:
        limits = lane.limits(root)
        with lane.registry(root) as reg:
            trials, seals, stopped = reg.trials(), reg.seals(), reg.stop_reason(limits)
    except (OSError, ValueError, sqlite3.Error):
        log.exception("gold app: the progress of %s", lane.key)
        return None
    return {"tests": len(trials), "max_tests": limits["tests"], "passed": sum(bool(t["passed"]) for t in trials),
            "seals": len(seals), "max_seals": limits["seals"], "seals_passed": sum(bool(s["passed"]) for s in seals),
            "until": trials[0]["ts"] + limits["weeks"] * WEEK_S if trials else None, "stopped": stopped}
