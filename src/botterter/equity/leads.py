"""Short-term lane: a forward-watch alarm (equity/forward.py) traded as a simple book (2026-12-15).

create(alarm) writes strategies/eq/lead_<feature>_<target>_<side>.py (a LeadStrategy with the alarm's feature,
execution point, horizon and side) and registers it as `paper` in state/eq_registry.sqlite (family eq_lead): the
equity runtime trades it on the SIMULATE account. It never passed the gate (a short-lived edge would fail the
12-year walk-forward by definition): its path to money is the runtime's lead rule (paper e-value >= lead_min_e
after lead_min_days, runtime lead_live_enabled true in config/moomoo_risk_limits.yaml, human-only) and a human
approval on Discord, then the usual pilot -> full ladder. Leads that do not qualify within lead_max_paper_days retire.
"""
from __future__ import annotations

import re
import time
from pathlib import Path

import numpy as np
import pandas as pd

from ..config import PROJECT_ROOT
from ..strategy import Strategy
from . import features as FT

FAMILY = "eq_lead"


class LeadStrategy(Strategy):
    FAMILY = FAMILY
    TIMEFRAME = "1d"
    EXECUTION = "close"
    EXIT = None                  # session holding: close the book at the next EXIT point (sweep target rt_<a>_<b>)
    FEATURE = "ret_1"
    HORIZON = 1
    DIRECTION = 1.0              # +1: long the highest feature values, -1: long the lowest
    N_PER_SIDE = 5
    MIN_DOLLAR_VOLUME = 5e7
    PARAM_GRID: dict = {}

    def weights(self, md) -> pd.DataFrame:
        f = FT.build(md, [self.FEATURE])[self.FEATURE] * float(self.DIRECTION)
        uni = md.tradable(self.MIN_DOLLAR_VOLUME)
        uni[[c for c in uni.columns if c in FT.ETFS]] = False
        f = f.where(uni)
        w = pd.DataFrame(np.nan, index=md.index, columns=md.symbols)
        n = int(self.N_PER_SIDE)
        for r in range(0, len(md.index), int(self.HORIZON)):
            row = f.iloc[r].dropna()
            if len(row) < 4 * n:
                continue
            order = row.sort_values(kind="mergesort")
            book = pd.Series(0.0, index=md.symbols)
            book[order.index[-n:]] = 0.5 / n
            book[order.index[:n]] = -0.5 / n
            w.iloc[r] = book.to_numpy()
        return w.ffill().fillna(0.0)


TEMPLATE = '''"""Short-term lead (auto-generated {created} by equity/forward.py; do not edit: a change stops its paper pin).

Forward alarm: {feature} ({side}) -> {target}; forward n {n}, mean net {mean:+.1f} bps per rebalance since {since}
(statistic {r:.0f} >= threshold {a:.0f}). Not gated: see equity/leads.py for its path.
"""
from botterter.equity.leads import LeadStrategy


class {cls}(LeadStrategy):
    NAME = "{name}"
    EXECUTION = "{point}"
    EXIT = {exit}
    FEATURE = "{feature}"
    HORIZON = {h}
    DIRECTION = {direction}
'''


def lead_name(alarm: dict) -> str:
    raw = f"lead_{alarm['feature']}_{alarm['target']}_{alarm['direction']}"
    return re.sub(r"[^a-z0-9_]", "_", raw.lower())[:60]


def create(alarm: dict, mcfg: dict, root: Path = PROJECT_ROOT, reg=None) -> str | None:
    """Write and register the lead (paper). None when it already exists or the lead slots are full."""
    from .gate import registry

    fcfg = mcfg.get("forward") or {}
    reg = reg if reg is not None else registry(root)
    name = lead_name(alarm)
    if reg.get(name) is not None:
        return None
    active = [r for r in reg.list() if r["family"] == FAMILY and r["status"] in ("paper", "live_small", "live")]
    if len(active) >= int(fcfg.get("max_active_leads", 3)):
        return None
    cls = "".join(p.capitalize() for p in name.split("_"))
    path = f"strategies/eq/{name}.py"
    (root / "strategies" / "eq").mkdir(parents=True, exist_ok=True)
    (root / path).write_text(TEMPLATE.format(
        created=time.strftime("%Y-%m-%d"), feature=alarm["feature"], side=alarm["direction"], target=alarm["target"],
        n=alarm["n"], mean=alarm["mean_bps"], since=alarm["since"], r=alarm["r"], a=alarm["a"], cls=cls, name=name,
        point=alarm["point"], exit=repr(alarm.get("exit")), h=int(alarm["h"]), direction=1.0 if alarm["direction"] == "high" else -1.0),
        encoding="utf-8")
    now = time.time()
    reg.db.execute("insert into strategies (name, family, path, status, params_json, created, updated, last_report) "
                   "values (?,?,?,?,?,?,?,?)", (name, FAMILY, path, "paper", "{}", now, now, ""))
    reg.db.execute("insert into transitions (name, ts, from_status, to_status, actor, reason) values (?,?,?,?,?,?)",
                   (name, now, "new", "paper", "forward", f"forward alarm {alarm['id']}"))
    reg.db.commit()
    return name
