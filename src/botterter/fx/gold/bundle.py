"""The score of the frozen GOLD bundle (human decision 2026-12-27, wiki/fx_gold/bundle_v1.md).

Twelve forward modules in five kinds of bets, equal weights, judged as one: every 13 weeks the weekly R of the forward
demo's own closes is compared with zero after the part that gold's weekly move explains is taken out (the t of the
intercept). Above `pass_t` the bundle passes, at or below `stop_t` or after `max_weeks` it ends; the first of these
stands. Read-only: nothing here places, sizes, promotes or removes anything.

Between two looks the text holds counts only, never a result: a look in between would be one more chance to pass.
A module that leaves the demo adds 0 from then on; its weight is not given to the others."""
from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from .excluded import excluded_positions, without
from .gate import GoldRefused
from .registry import GoldRegistry
from .settings import PROJECT_ROOT

CONFIG = "fx_gold_bundle.yaml"
WEEK = pd.Timedelta(days=7)


def load_bundle(root: Path | None = None) -> dict:
    b = yaml.safe_load(((root or PROJECT_ROOT) / "config" / CONFIG).read_text(encoding="utf-8"))
    if date.fromisoformat(b["start"]).weekday() != 0:
        raise ValueError(f"{CONFIG}: start {b['start']} is not a Monday")
    return b


def members(b: dict) -> dict[str, dict]:
    """module name -> {version, sd, kind}"""
    return {name: {**m, "kind": kind} for kind, k in b["kinds"].items() for name, m in k["modules"].items()}


def _own(trades: pd.DataFrame, b: dict) -> pd.DataFrame:
    """The closed trades of the frozen versions that opened from the start on."""
    if not len(trades):
        return trades
    versions = {name: m["version"] for name, m in members(b).items()}
    return trades[(trades["module"].map(versions) == trades["version"].astype(str))
                  & (trades["open_time"] >= pd.Timestamp(b["start"]))]


def _measured(own: pd.DataFrame) -> pd.DataFrame:
    """Without positions adopted after a terminal restart: they are logged with no risk, so they have no R."""
    return own[pd.to_numeric(own["risk_money"], errors="coerce").fillna(0.0) > 0] if len(own) else own


def weekly_score(trades: pd.DataFrame, b: dict, weeks: int) -> np.ndarray:
    """The bundle's result of each of the first `weeks` weeks, in its usual weekly swings."""
    t = _measured(_own(trades, b))
    out = np.zeros(weeks)
    if not len(t):
        return out
    week = ((t["close_time"] - pd.Timestamp(b["start"])) // WEEK).astype(int)
    for kind in b["kinds"].values():
        for name, m in kind["modules"].items():
            mine = (t["module"] == name) & (week < weeks)
            np.add.at(out, week[mine].to_numpy(),
                      t.loc[mine, "r"].to_numpy(dtype=float) / m["sd"] / len(kind["modules"]) / kind["sd"])
    return out / len(b["kinds"]) / b["bundle_sd"]


def intercept_t(y: np.ndarray, x: np.ndarray) -> float:
    """The t of a in y = a + b x: what is left of the weekly results without the part that gold's move explains."""
    n, dx = len(y), x - x.mean()
    sxx = float((dx ** 2).sum())
    if n < 3 or sxx <= 0:
        raise GoldRefused("the bundle's score needs at least 3 weeks with a gold price that moves")
    slope = float((dx * (y - y.mean())).sum()) / sxx
    a = float(y.mean()) - slope * float(x.mean())
    s2 = float(((y - a - slope * x) ** 2).sum()) / (n - 2)
    if s2 <= 0:
        raise GoldRefused("the bundle's weekly results do not vary: no trade was read")
    return a / float(np.sqrt(s2 * (1 / n + x.mean() ** 2 / sxx)))


def gold_moves(bars: pd.DataFrame, b: dict, weeks: int) -> np.ndarray:
    """Gold's move of each week, from the last close of the week before. bars: server time `time` and `close`."""
    start = pd.Timestamp(b["start"])
    week = (bars["time"] - start) // WEEK
    close = bars.groupby(week)["close"].last().reindex(range(-1, weeks))
    if close.isna().any():
        missing = [str((start + i * WEEK).date()) for i in close.index[close.isna()]]
        raise GoldRefused(f"no gold price in the week(s) from {', '.join(missing)}")
    return close.pct_change().to_numpy()[1:]


def judge(trades: pd.DataFrame, bars: pd.DataFrame, b: dict, weeks_done: int) -> dict | None:
    """The first look that decided, else the latest one; None before the first look. Each look sees only its own weeks."""
    last = None
    for n in range(b["look_every_weeks"], min(weeks_done, b["max_weeks"]) + 1, b["look_every_weeks"]):
        t = intercept_t(weekly_score(trades, b, n), gold_moves(bars, b, n))
        verdict = ("pass" if t > b["pass_t"] else "stop" if t <= b["stop_t"]
                   else "expired" if n + b["look_every_weeks"] > b["max_weeks"] else "open")
        last = {"weeks": n, "t": t, "verdict": verdict}
        if verdict != "open":
            break
    return last


VERDICT_JA = {"pass": "合格", "stop": "終了（成績がはっきり悪い）", "expired": "終了（期限までに合格しなかった）",
              "open": "まだ不明（続ける）"}


def score_text(trades: pd.DataFrame, bars: pd.DataFrame, b: dict, today_srv: date) -> str:
    start = date.fromisoformat(b["start"])
    done = max((today_srv - start).days // 7, 0)
    own = _own(trades, b)
    counts = own["module"].value_counts().to_dict() if len(own) else {}
    lines = [f"# GOLD の束 v{b['version']}（記録だけ。注文、ロット、昇格には使わない）", "",
             f"{b['start']} から {done} 週が終わりました。決済は {len(own)} 回"
             f"（うち R を測れない引き継ぎ {len(own) - len(_measured(own))} 回）。", "",
             "| 種類 | 戦略 | 決済 |", "|---|---|---:|"]
    lines += [f"| {m['kind']} | {name} | {counts.get(name, 0)} |" for name, m in members(b).items()]
    res = judge(trades, bars, b, done)
    if res:
        lines += ["", f"{res['weeks']} 週目の判定: **{VERDICT_JA[res['verdict']]}**（t {res['t']:+.2f}。"
                      f"合格は {b['pass_t']} 超、終了は {b['stop_t']} 以下）"]
    if not res or res["verdict"] == "open":
        n = (res["weeks"] if res else 0) + b["look_every_weeks"]
        lines += ["", f"次の判定は {start + timedelta(weeks=n)} 以降です。それまで成績は出しません。"]
    return "\n".join(lines) + "\n"


def status_text(g: dict, root: Path | None = None, now_ms: int | None = None) -> str:
    import time

    from ...data.query import connect
    from ..servertime import utc_to_server_ms
    from .forward import host_trades, server_date
    b = load_bundle(root)
    rule = g.get("server_time", "ny_close")
    now_ms = int(time.time() * 1000) if now_ms is None else now_ms
    with GoldRegistry(root=root) as reg:
        trades = without(host_trades(g), excluded_positions(reg))
    con = connect()
    try:
        since_ms = int((pd.Timestamp(b["start"]) - 2 * WEEK).timestamp() * 1000)
        bars = con.execute(f"select ts, close from fx_gold_m1 where ts >= {since_ms} order by ts").df()
    finally:
        con.close()
    bars["time"] = pd.to_datetime(utc_to_server_ms(bars["ts"].to_numpy(dtype="int64"), rule), unit="ms")
    return score_text(trades, bars, b, server_date(now_ms / 1000, rule))
