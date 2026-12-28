"""Posts of the major currencies lane (2026-12-28): the Nikkei lane's watch on this lane's runs. They go to GOLD's channel
and the human's app and always say that they are about the currencies."""
from __future__ import annotations

from .jp225_watch import Jp225Watch


class MajorsWatch(Jp225Watch):
    lane = "majors"
    title = "主要通貨の研究"
