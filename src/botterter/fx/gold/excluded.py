"""Forward trades left out of the forward record because a human had them closed (human request 2026-12-24).

The two open positions of the forward demo were closed by hand (`botterter fx gold kill`) for the switch to a new host
build, and the human said: 「今あるポジションは強制決済して、fwdテストの対象から外しましょう」. Such a close is not the module's own exit,
so neither its loss nor its gain says anything about the module.

Only positions that the kill switch closed (`kill` in the host's own trade log) can be left out. What the module, its
stop, its target or a loss limit closed always counts: nobody can take a losing trade out of a record by hand. Each one
is an append-only `excluded` event of its version in the GOLD registry, written by `botterter fx gold exclude`, and the
Discord post names the number and the money. The account's balance keeps the money (forward.evaluate_versions)."""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from .registry import GoldRegistry

EVENT = "excluded"
HUMAN_CLOSE = "kill"                     # the host's close reason when the kill switch file closed the position


def excluded_positions(reg: GoldRegistry) -> dict[int, dict]:
    """position id -> {name, version, net, r, why} of every forward trade that does not count."""
    out = {}
    for e in reg.forward_events():
        if e["event"] == EVENT:
            d = json.loads(e["detail_json"] or "{}")
            out[int(d["position"])] = {**d, "name": e["name"], "version": e["version"]}
    return out


def without(frame: pd.DataFrame, positions: dict[int, dict]) -> pd.DataFrame:
    """The deals or trades that count: `frame` without the rows of these positions."""
    if not positions or not len(frame) or "position_id" not in frame.columns:
        return frame
    return frame[~pd.to_numeric(frame["position_id"], errors="coerce").isin(list(positions))]


def exclude(spec: str, g: dict, root: Path | None = None) -> str:
    """A human's decision to leave closed forward positions out of the record. spec: "<position>[,<position>...]" (MT5
    position ids). All of them or none: every position is checked before the first record is written."""
    from .forward import host_trades
    from .gate import GoldRefused, research_lock_held

    try:
        ids = [int(x) for x in spec.split(",")]
    except ValueError:
        raise GoldRefused(f"<position id>[,<position id>...] is needed, got {spec!r}") from None
    if research_lock_held(root):
        raise GoldRefused("a gold research run is going on and its end would remove the record: try again after it")
    log = host_trades(g)
    with GoldRegistry(root=root) as reg:
        done, rows = excluded_positions(reg), []
        for i in dict.fromkeys(ids):
            hit = log[pd.to_numeric(log["position_id"], errors="coerce") == i] if len(log) else log
            if i in done:
                raise GoldRefused(f"position {i} is left out already")
            if len(hit) != 1:
                raise GoldRefused(f"position {i}: {len(hit)} closed trades in the forward host's log, 1 is needed")
            t = hit.iloc[0]
            if t["close_reason"] != HUMAN_CLOSE:
                raise GoldRefused(f"position {i} was closed by `{t['close_reason']}`: only a trade that a human closed "
                                  f"with the kill switch (`{HUMAN_CLOSE}`) can be left out")
            rows.append(t)
        for t in rows:
            reg.forward_event(str(t["module"]), str(t["version"]), EVENT, {
                "position": int(t["position_id"]), "net": float(t["net"]), "r": float(t["r"]),
                "closed": str(t["close_time"]), "why": "人間の判断で強制決済したため、フォワードの集計から外します"})
    return "\n".join(f"{t['module']} v{t['version']}: position {int(t['position_id'])} ({t['net']:+,.0f} JPY, "
                     f"{t['r']:+.2f} R) no longer counts in the forward record" for t in rows)
