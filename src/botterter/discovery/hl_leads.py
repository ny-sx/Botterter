"""HL short-term leads (2026-12-17, the equity lead lane for HL): factor-watch alarms traded in PAPER only.

An alarm of discovery/factor_watch.py becomes an auto-generated strategy file strategies/lead_<factor>_<h>d_<side>.py
(FAMILY "hl_lead") registered as `paper` in state/registry.sqlite (actor "forward", no gate run). The signal worker
runs it like any paper strategy and the ops paper engine trades it against the real HL tape, so the lead gets
execution-realistic evidence. It can never reach money:
- the gate refuses FAMILY hl_lead (backtest/gate.FAMILIES), so it never gets a passing gate run;
- ops skips hl_lead in approval and pilot requests, and approval_blockers would refuse it anyway (no gate run);
- hibernation ignores it.
Lifecycle (ops monitor, once a day, lead_messages): after `lead_min_days` of paper with e >= `lead_min_e` (bets on
its own daily returns) the human is told once; a strategy written for the lead then goes through the gate as
gate-direct. A lead that has not qualified after `lead_max_paper_days` is retired (registry actor "monitor"); a
qualified one after 3 x that. At most `max_active_leads` run at once.
"""
from __future__ import annotations

import re
import time
from pathlib import Path

import numpy as np
import pandas as pd

from ..config import PROJECT_ROOT
from . import cross
from .factors import FACTORS, MIN_COINS, _liquid

FAMILY = "hl_lead"
RETIRE_TAG = "lead did not qualify"
TEMPLATE = '''"""Auto-generated HL short-term lead ({date}): factor-watch alarm `{id}` (discovery/factor_watch.py).
{factor} ({desc}), {side} at {days} day(s): forward {n} periods after {since}, mean {mean:+.1f} bps net.
PAPER ONLY: FAMILY hl_lead has no gate run and can never be approved for live. Do not edit or gate this file; to trade
this lead, write your own strategy for it and gate it (gate-direct)."""
from botterter.discovery.hl_leads import lead_weights
from botterter.strategy import Strategy


class Lead(Strategy):
    NAME = "{name}"
    FAMILY = "hl_lead"
    TIMEFRAME = "1h"
    PARAM_GRID = {{}}
    FACTOR = "{factor}"
    HORIZON_MIN = {h}
    SIDE = "{side}"

    def weights(self, md):
        return lead_weights(md, self.FACTOR, self.HORIZON_MIN, self.SIDE)
'''


def lead_name(alarm: dict) -> str:
    raw = f"lead_{alarm['factor']}_{int(alarm['horizon']) // 1440}d_{alarm['side']}"
    return re.sub(r"[^a-z0-9_]", "_", raw.lower())


def lead_weights(md, factor: str, horizon_min: int, side: str, quantile: float = 0.2,
                 min_coins: int = MIN_COINS) -> pd.DataFrame:
    """The factor-watch book as strategy weights: at each bar closing on a UTC multiple of the horizon, long the top
    and short the bottom quantile of the factor among liquid coins that trade on HL (0.5 gross per leg); held until
    the next rebalance. Causal: row t uses data up to the close of bar t only."""
    from .ml import panel_from_md

    panel = panel_from_md(md)
    sgn = 1.0 if side == "follow" else -1.0
    s = (FACTORS[factor][2](panel).where(_liquid(panel)) * sgn).where(md.close.notna())
    close_ms = md.index.as_unit("ms").asi8 + 3_600_000
    rebal = np.where(close_ms % (int(horizon_min) * 60_000) == 0)[0]
    sv = s.to_numpy(dtype=float)
    W = np.full(sv.shape, np.nan)
    none = np.full(sv.shape[1], np.nan)
    for i in rebal:
        W[i] = cross.leg_weights(sv[i], none, quantile, min_coins, "equal")
    return pd.DataFrame(W, index=md.index, columns=s.columns).ffill().fillna(0.0)


def create(alarm: dict, fcfg: dict, root: Path = PROJECT_ROOT, reg=None) -> str | None:
    """Write the lead's strategy file and register it as paper. None when the lead slots are full or this test
    already had a lead (one per test, ever)."""
    from ..pipeline.registry import Registry

    reg = reg if reg is not None else Registry()
    active = [r for r in reg.list() if r["family"] == FAMILY and r["status"] == "paper"]
    if len(active) >= int(fcfg.get("max_active_leads", 3)):
        return None
    name = lead_name(alarm)
    if reg.get(name) is not None:
        return None
    path = f"strategies/{name}.py"
    f = root / path
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(TEMPLATE.format(date=time.strftime("%Y-%m-%d"), id=alarm["id"], factor=alarm["factor"],
                                 desc=FACTORS[alarm["factor"]][1], side=alarm["side"],
                                 days=int(alarm["horizon"]) // 1440, n=alarm["n"], since=alarm["since"],
                                 mean=float(alarm["mean_bps"]), name=name, h=int(alarm["horizon"])), encoding="utf-8")
    now = time.time()
    reg.db.execute("insert into strategies (name, family, path, status, params_json, created, updated, last_report) "
                   "values (?,?,?,?,?,?,?,?)", (name, FAMILY, path, "paper", "{}", now, now, ""))
    reg.db.execute("insert into transitions (name, ts, from_status, to_status, actor, reason) values (?,?,?,?,?,?)",
                   (name, now, "new", "paper", "forward", f"factor-watch alarm {alarm['id']}"))
    reg.db.commit()
    return name


def lead_messages(stats_fn, reg, told: dict, fcfg: dict) -> list[str]:
    """Once a day (ops): qualified leads -> tell the human once; unqualified after lead_max_paper_days (qualified
    after 3x) -> retire. stats_fn(name) = the paper ledger's stats (days, daily_log_returns). `told` (ops state)
    holds the names already reported."""
    from .estats import self_scaled_e

    out = []
    for r in reg.list():
        if r["family"] != FAMILY or r["status"] != "paper":
            continue
        name = r["name"]
        st = stats_fn(name) or {}
        days = float(st.get("days") or 0.0)
        rets = st.get("daily_log_returns") or []
        e = self_scaled_e(rets)
        mean = float(np.mean(rets)) * 1e4 if len(rets) else float("nan")
        if name not in told and days >= fcfg.get("lead_min_days", 14) and e >= fcfg.get("lead_min_e", 20):
            told[name] = time.time()
            out.append(f"🔎 HL 短期リード **{name}** が paper の基準を満たしました（{days:.0f} 日、e 値 {e:.1f} ≥ "
                       f"{fcfg.get('lead_min_e', 20):g}、平均 {mean:+.1f} bps/日）。リードは本番に出せません。続けるなら、"
                       f"同じ因子の戦略ファイルを書いて gate に通してください（gate-direct）。")
            continue
        limit = float(fcfg.get("lead_max_paper_days", 60)) * (3 if name in told else 1)
        if days >= limit:
            reg.transition(name, "retired", "monitor", f"{RETIRE_TAG}: {days:.0f} days, e {e:.1f}")
            out.append(f"🔎 HL 短期リード {name} を終了しました（paper {days:.0f} 日、e 値 {e:.1f}"
                       f"{'、基準は満たしたが戦略化されず' if name in told else '、基準に届かず'}）。")
    return out


def is_lead(row) -> bool:
    try:
        return row["family"] == FAMILY
    except (KeyError, IndexError, TypeError):
        return False
