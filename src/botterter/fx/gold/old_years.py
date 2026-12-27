"""GOLD# before the tester's real ticks: 2015-08 .. 2023-12 (human decision 2026-12-24).

A review that day ran the forward modules unchanged on XM's M1 bars of those years, which no research run had seen: most
of them made nothing there (their edge is the market since 2024), while slow breakouts held in most years, and the gate
refused those for too few trades in its 90 holdout days. Since then:
- the worker reads the bars once into data/fx_gold_m1_old (fetch). Research sees them up to 2020 (data/query.py); 2021
  to 2023 stay unseen;
- `bars` gives them to Python at today's cost: the recorded spread is 0 until 2018, and gold moved a fraction of what
  it moves now, so the cost is a share of the range, as large as today's;
- MT5's tester replays them from the M1 bars (Model=1, 1 minute OHLC; real ticks begin in 2024), but only from TEST_FROM
  on: until 2018-04 XM's history holds minutes with the range and the close of the whole day that begins there. The
  view leaves them out (data/query.py); the tester reads the terminal's own history, would trade on the day's close in
  advance and runs out of memory in February 2017;
- `run` does it once per version with the parameters the gate chose, takes the recorded spread out of every trade and
  charges the share of the stop distance that a round trip costs in the module's own gate log (figures);
- the gate asks for 2021-2023 when a module has too few holdout trades for its usual rule (gate.finish_job); every other
  pass is run afterwards by the worker (check_passes), for the question whether it goes live;
- since 2026-12-27 a version whose t of 2021-2023 is below gold.forward.old_years_min_t, or not measured, needs a
  higher unseen t before a human is asked about it (forward.needed_t); reports/ do not say which ones;
- the figures of 2021-2023 stay in state/ and Discord: reports/ and the wiki only say whether they are above 0.
"""
from __future__ import annotations

import json
import logging
import time
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

from ...data.query import GOLD_OLD_HIDDEN_FROM, GOLD_OLD_VIEW
from . import m1
from .mql import Module, load_pinned
from .registry import GoldRegistry
from .settings import paths
from .tester import NOT_RUN, RunSpec, Tester, TesterBusy, TesterUnavailable, read_trades

log = logging.getLogger(__name__)
FROM, HIDDEN_FROM, TO = date(2015, 8, 1), date.fromisoformat(GOLD_OLD_HIDDEN_FROM), date(2024, 1, 1)   # [FROM, TO)
TEST_FROM = date(2018, 7, 1)
MODEL_M1_OHLC = 1
DEPOSIT = 3_000_000      # at fixed lots: the account's own stops must not end a run of five years
COST_SHARE = 0.0394      # 0.30 USD a round trip (spread 0.24 + slippage) / the median range below since 2025
RANGE_BARS = 480         # M15 bars, about five trading days
EVENT = "old_years"      # forward_events: no change of a version's status
TRIES = 3                # tester runs without a result before the worker leaves a pass alone


# ------------------------------------------------------------------ the bars
def fetch(cfg: dict, g: dict, root: Path | None = None, data_dir: Path | None = None, **kw) -> list[str]:
    """Worker step: the old bars, read once (m1.update); nothing to say once every month is there."""
    from ...config import load_settings

    data_dir = Path(data_dir) if data_dir else (Path(root) / "data" if root else load_settings().data_dir)
    if all(m1.month_path(data_dir, m, GOLD_OLD_VIEW).exists() for m in m1.months(FROM, TO) if m < TO):
        return []
    return [m1.update(cfg, g, data_dir=data_dir, root=root, dataset=GOLD_OLD_VIEW, start=FROM, end=TO, **kw)]


def bars(con) -> pd.DataFrame:
    """The old bars for Python research, with the columns ts, open, high, low, close, spread (points), tick_volume of
    fx_gold_m1. spread = COST_SHARE x the mean true range of the last RANGE_BARS closed M15 bars and holds the whole
    cost of a round trip, slippage included: simulate with extra=0. `con` = botterter.data.query.connect()."""
    d = con.execute(f"select ts, open, high, low, close, tick_volume from {GOLD_OLD_VIEW} order by ts").df()
    g = d.groupby(d["ts"] // 900_000)
    high, low, prev = g["high"].max(), g["low"].min(), g["close"].last().shift()
    tr = np.maximum(high - low, np.maximum((high - prev).abs(), (low - prev).abs()))
    mean = tr.rolling(RANGE_BARS, min_periods=RANGE_BARS // 5).mean().bfill()
    known = pd.Series(np.nan, index=d.index)
    known.iloc[np.cumsum(g.size().to_numpy()) - 1] = mean.to_numpy()        # at the M15 bar's last M1 bar ...
    known = known.shift().ffill().bfill()                                   # ... so from the next one on
    return d.assign(spread=known * COST_SHARE / 0.01)[["ts", "open", "high", "low", "close", "spread", "tick_volume"]]


# ------------------------------------------------------------------ one module on the old years
def cost_share(trades: pd.DataFrame) -> float:
    """What the spread of a round trip costs in a tester log, as a share of the stop distance (in R)."""
    t = trades[trades["risk_money"].fillna(0.0) > 0]
    return float((t["spread_cost"].fillna(0.0) / t["risk_money"]).mean()) if len(t) else 0.0


def _part(r: pd.DataFrame) -> dict:
    n = len(r)
    avg, sd = float(r["R"].mean()) if n else 0.0, float(r["R"].std(ddof=1)) if n > 1 else 0.0
    return {"n": n, "avg_r": avg, "t": avg / sd * n ** 0.5 if sd else 0.0,
            "years": {str(y): [len(v), float(v.mean())] for y, v in r.groupby("year")["R"]}}


def figures(old: pd.DataFrame, cost: float) -> dict:
    """R a trade of a run on the old years at the cost of today: {"seen": before 2021, "hidden": 2021-2023, "cost"}."""
    t = old[old["risk_money"].fillna(0.0) > 0] if len(old) else old
    r = pd.DataFrame({"R": t["r"].fillna(0.0) + t["spread_cost"].fillna(0.0) / t["risk_money"] - cost,
                      "year": t["close_time"].dt.year}) if len(t) else pd.DataFrame({"R": [], "year": []})
    hidden = r["year"] >= HIDDEN_FROM.year
    return {"seen": _part(r[~hidden]), "hidden": _part(r[hidden]), "cost": cost}


def run(tester: Tester, reg: GoldRegistry, m: Module, params: dict, gate_trades: pd.DataFrame,
        job_id: int | None = None) -> tuple[dict | None, str]:
    """(figures, "") or (None, why there are none). TesterBusy and TesterUnavailable go to the caller."""
    spec = RunSpec("old", m, params, TEST_FROM, TO, job_id=job_id, model=MODEL_M1_OHLC, deposit=DEPOSIT)
    res = tester.run(spec)
    if res.status not in ("compile_error", NOT_RUN):
        reg.record_run(res.record())             # recorded, or the journal scan would taint the version
    if res.status != "done" or res.mismatch:
        return None, f"{res.status}: {res.mismatch or res.message}"
    return figures(res.trades, cost_share(gate_trades)), ""


def gate_log(reg: GoldRegistry, r, root: Path | None = None) -> pd.DataFrame:
    """The trades of a gate result's chosen point that closed before its holdout."""
    s = json.loads(r["summary_json"])
    run_id = json.loads(reg.job(int(r["job_id"]))["state_json"])["run_ids"][s["chosen"]]
    t = read_trades(paths(root).runs / run_id / f"{run_id}.csv")
    return t[t["close_time"] < pd.Timestamp(s["holdout_start"])] if len(t) else t


# ------------------------------------------------------------------ the passes that have none yet
def of(reg: GoldRegistry, name: str, version: str) -> dict | None:
    """The figures of a pass: from its gate run (a slow module) or from check_passes."""
    for e in reversed(reg.forward_events(name, version)):
        if e["event"] == EVENT:
            return json.loads(e["detail_json"])
    r = reg.gate_result(name, version)
    return json.loads(r["summary_json"] or "{}").get("old_years") if r else None


def check_passes(cfg: dict, g: dict, root: Path | None = None, tester: Tester | None = None,
                 budget_s: float = 600.0) -> list[str]:
    """Worker step: runs the passes without figures on the old years, those a human is or may soon be asked about
    first; a minute or two of the tester each, not before a waiting gate job."""
    from .forward import ACTIVE
    from .gate import research_lock_held

    if research_lock_held(root):
        return ["a gold research run is going on: the old years wait"]
    out, t0, new = [], time.time(), False
    P = paths(root)
    tries_file = P.state / "old_years_tries.json"
    tries = json.loads(tries_file.read_text(encoding="utf-8")) if tries_file.exists() else {}
    with GoldRegistry(root=root) as reg:
        if reg.jobs(("queued", "running")):
            return []
        todo = []
        for r in reg.gate_results(passed=True):
            key, st = (r["name"], r["version"]), reg.status(r["name"], r["version"])
            if st in (*ACTIVE, "waiting") and of(reg, *key) is None and tries.get("@".join(key), 0) < TRIES:
                todo.append(((*ACTIVE[::-1], "waiting").index(st), int(r["id"]), r))
        for _, _, r in sorted(todo, key=lambda x: x[:2]):
            if time.time() - t0 > budget_s:
                break
            name, version = r["name"], r["version"]
            try:
                seen, params = gate_log(reg, r, root), json.loads(r["summary_json"])["params"]
                tester = tester or Tester(cfg, g, root)
                fig, why = run(tester, reg, load_pinned(name, version, root), params, seen)
            except TesterBusy as e:
                out.append(f"wait: {e}")
                break
            except TesterUnavailable as e:
                fig, why = None, str(e)
            except Exception as e:  # noqa: BLE001 - one version must not stop the others
                log.exception("old years of %s v%s failed", name, version)
                fig, why = None, repr(e)
            if fig is None:
                k = f"{name}@{version}"
                tries[k] = tries.get(k, 0) + 1
                tries_file.write_text(json.dumps(tries, indent=1), encoding="utf-8")
                out.append(f"{'FAILED ' if tries[k] >= TRIES else ''}{name} v{version}: no result on the old years "
                           f"({tries[k]} of {TRIES}): {why}")
                continue
            if research_lock_held(root):         # its end removes the records written meanwhile: run again after it
                out.append("a gold research run began: the old years wait")
                break
            reg.forward_event(name, version, EVENT, fig)
            out.append(f"{name} v{version}: {line(fig, research=True)}")
            new = True
        if new:
            write_report(reg, root)
    return out


# ------------------------------------------------------------------ words
def positive_years(part: dict) -> str:
    y = part["years"].values()
    return f"{sum(avg > 0 for _n, avg in y)} of {len(y)}"


def line(fig: dict, research: bool) -> str:
    """One line for a report; with `research` 2021-2023 only as above 0 or not."""
    s, h = fig["seen"], fig["hidden"]
    out = (f"{TEST_FROM:%Y-%m} .. {HIDDEN_FROM.year - 1}: {s['avg_r']:+.3f} R a trade over {s['n']} trades, "
           f"{positive_years(s)} years above 0; {HIDDEN_FROM.year}-{TO.year - 1}: ")
    if research:
        return out + ("above 0" if h["avg_r"] > 0 else "not above 0") + " (its figures are not shown to research runs)"
    return out + f"{h['avg_r']:+.3f} R a trade over {h['n']} trades, {positive_years(h)} years above 0"


def text_ja(fig: dict | None) -> str:
    """For the question whether a module goes live, to weigh (human decision 2026-12-24); 2021-2023 also sets the unseen t
    that the question needs (forward.needed_t, 2026-12-27)."""
    if fig is None:
        return "\n古い年（2018 年 7 月〜2023 年）の検査は、まだ終わっていません。"
    s, h = fig["seen"], fig["hidden"]
    n = s["n"] + h["n"]
    avg = (s["n"] * s["avg_r"] + h["n"] * h["avg_r"]) / n if n else 0.0
    years = [a for p in (s, h) for _n, a in p["years"].values()]
    return (f"\n古い年（2018 年 7 月〜2023 年、1 分足のテスト、コストは今と同じ割合）では 1 回平均 {avg:+.2f}R"
            f"（{n:,} 回、{len(years)} 年のうち {sum(a > 0 for a in years)} 年がプラス）です。"
            + ("" if avg > 0 else "2024 年からの相場でだけ利益が出ている形なので、相場が変わると効かなくなるおそれがあります。"))


def write_report(reg: GoldRegistry, root: Path | None = None) -> Path:
    """reports/fx_gold/old_years.md: every pass on the old years, for research runs too (no figure of 2021-2023)."""
    from .forward import ACTIVE

    lines = ["# GOLD EA: 古い年（2018 年 7 月〜2023 年）での成績", "",
             "ゲートが選んだ設定のまま、XM の 1 分足をテスターで動かした結果です（コストは今と同じ割合）。"
             "2021〜2023 年は研究に見せない期間なので、プラスかどうかだけを書きます。ゲートの合否には使いません"
             "（最終確認期間の取引が少ない戦略だけは、ゲートで 2021〜2023 年がプラスであることが条件です）。", "",
             "| 戦略 | 版 | 状態 | 2018 年 7 月〜2020 年の 1 回平均 | 回数 | プラスの年 | 2021〜2023 年 |",
             "|---|---|---|---:|---:|---|---|"]
    for r in reg.gate_results(passed=True):
        fig, st = of(reg, r["name"], r["version"]), reg.status(r["name"], r["version"])
        if fig is None or st not in (*ACTIVE, "waiting"):
            continue
        s = fig["seen"]
        lines.append(f"| {r['name']} | {r['version']} | {st} | {s['avg_r']:+.3f} R | {s['n']} | "
                     f"{positive_years(s).replace(' of ', ' / ')} | "
                     f"{'プラス' if fig['hidden']['avg_r'] > 0 else 'プラスではない'} |")
    p = paths(root).reports / "old_years.md"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return p
