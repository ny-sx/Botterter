"""Is a new GOLD idea stable? The part of the research bar that replaced "beats 90 % of the random draws" (human decision
2026-12-28, agents/prompts/research_gold.md; the measurements: wiki/fx_gold/prereg_20261228_robust_gate.md).

A high result chosen among many ideas is mostly luck, and a stable one keeps more of itself in the next years. So an idea
needs only 70 % of the draws now (research/gold_lib.py `vs_placebo`), its R of the newest 180 days above 0, and both of
these, on the bars since 2024:
  - half years: at least two thirds of them above 0 (those with MIN_TRADES trades or more, at least MIN_HALVES of them);
  - neighbours: 4 to 6 settings named before looking, each with one change (a stop, target, hold or threshold one step
    away, or one filter dropped), have a mean t above NEIGHBOURS_T. The idea itself is not in that mean, and none of the
    neighbours may be chosen instead of it.
Here and not in research/ (which research runs write and git does not keep), so that a run cannot move its own bar."""
from __future__ import annotations

import numpy as np
import pandas as pd

SINCE = pd.Timestamp("2024-01-01")       # server clock: the bars that the bar is about, not 2015-2020
MIN_TRADES = 5                           # a half year with fewer says nothing
MIN_HALVES = 4
NEIGHBOURS = (4, 6)
NEIGHBOURS_T = 0.5


def _entries(r: pd.DataFrame | None, d: pd.DataFrame) -> pd.DataFrame:
    """The trades of a simulate() frame since 2024: R by the time of the entry (server clock)."""
    if r is None or not len(r):
        return pd.DataFrame({"R": pd.Series(dtype=float)}, index=pd.DatetimeIndex([]))
    x = pd.DataFrame({"R": r["R"].to_numpy(dtype=float)}, index=pd.DatetimeIndex(d["st"].to_numpy()[r["e"].to_numpy()]))
    return x[x.index >= SINCE]


def day_t(r: pd.DataFrame | None, d: pd.DataFrame) -> float:
    """t of the R since 2024, a day's trades taken together (as `both` in research/gold_lib.py); 0 without trades."""
    x = _entries(r, d)
    s = x["R"].groupby(x.index.normalize()).sum()
    return float(s.sum() / np.sqrt((s ** 2).sum())) if (s != 0).any() else 0.0


def half_years(r: pd.DataFrame | None, d: pd.DataFrame) -> dict[str, tuple[int, float]]:
    """{"2024H1": (trades, R)} since 2024, by the entry."""
    x = _entries(r, d)
    name = x.index.year.astype(str) + np.where(x.index.month > 6, "H2", "H1")
    return {str(k): (int(len(v)), float(v.sum())) for k, v in x["R"].groupby(name)}


def robust(r: pd.DataFrame, neighbours: dict[str, pd.DataFrame | None], d: pd.DataFrame) -> bool:
    """Prints both parts with PASS / FAIL and returns whether both passed.

    r: the idea's simulate() / run_sig(ret=True) frame. neighbours: {what was changed: its frame}, on the same bars d
    (since 2024). A neighbour without trades counts with t 0."""
    lo, hi = NEIGHBOURS
    if not lo <= len(neighbours) <= hi:
        raise ValueError(f"{lo} to {hi} neighbours are needed, named before looking; got {len(neighbours)}")
    if any(x is r for x in neighbours.values()):
        raise ValueError("the idea itself is no neighbour")
    halves = half_years(r, d)
    counted = {k: v for k, (n, v) in halves.items() if n >= MIN_TRADES}
    up = sum(v > 0 for v in counted.values())
    steady = len(counted) >= MIN_HALVES and 3 * up >= 2 * len(counted)
    print(f"  half years since 2024: {up} of {len(counted)} above 0 (needed: two thirds of at least {MIN_HALVES} with "
          f"{MIN_TRADES}+ trades) {'PASS' if steady else 'FAIL'} | "
          + " ".join(f"{k}:{v:+.1f}/{n}" + ("" if n >= MIN_TRADES else " (not counted)")
                     for k, (n, v) in halves.items()))
    ts = {k: day_t(x, d) for k, x in neighbours.items()}
    mean = float(np.mean(list(ts.values())))
    near = mean > NEIGHBOURS_T
    print(f"  neighbours since 2024: mean t {mean:+.2f} (needed: above {NEIGHBOURS_T:g}) {'PASS' if near else 'FAIL'} | "
          + ", ".join(f"{k} {t:+.2f}" for k, t in ts.items()) + f" | the idea itself {day_t(r, d):+.2f} (not in the mean)")
    print(f"  robust: {'PASS' if steady and near else 'FAIL'}")
    return steady and near
