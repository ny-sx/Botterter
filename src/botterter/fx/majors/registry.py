"""The lane's records (state/majors/registry.sqlite, append-only): the Nikkei lane's registry (one trial per measured
version, one seal per idea, the limits, the stop) on this lane's file, judge and limits."""
from __future__ import annotations

from pathlib import Path

from ...data.query import MAJORS_RUN_ENV as RUN_ENV
from ..jp225.registry import Jp225Registry, Refused
from . import lab
from .settings import paths

__all__ = ["RUN_ENV", "MajorsRegistry", "Refused"]


class MajorsRegistry(Jp225Registry):
    judge = lab
    run_env = RUN_ENV

    @staticmethod
    def file(root: Path | None) -> Path:
        return paths(root).registry
