"""`botterter aitrader run [--trial] | status [--trial] | look`."""
from __future__ import annotations

import json
import time

from ...config import PROJECT_ROOT, load_settings
from ..settings import load_fx_settings
from . import book, clock
from .settings import load, paths


def run(args) -> None:
    c, s, fx = load(), load_settings(), load_fx_settings()
    now_ms = int(time.time() * 1000)
    if args.action == "run":
        from .llm import find_claude
        from .run import run_once

        print(run_once(c, s.data_dir, fx, find_claude(s.get("agent.claude_path") or ""), args.trial))
    elif args.action == "status":
        from .run import status_text

        print(status_text(c, args.trial, now_ms))
    else:
        from ..gold.settings import load_gold_limits
        from .judge import REACH_DAYS, calendar_windows, look
        from .market import Lake

        p, lim = paths(c, False), load_gold_limits(PROJECT_ROOT)
        ends = [e["answered"] for e in book.closed(book.read(p.events))]
        due = len(ends) >= c["judge"]["looks"][0]
        w = calendar_windows(s.data_dir, lim, min(ends) - REACH_DAYS * clock.DAY_MS, now_ms) if due else None
        print(json.dumps(look(p, Lake(s.data_dir, c, fx["server_time"]), c, lim, w, now_ms), ensure_ascii=False, indent=1))
