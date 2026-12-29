"""The results of the GOLD real account on Discord (human request 2026-12-24): a post after every server day, one more
after the week and after the month, with a chart and the tables (DISCORD_CHANNEL_GOLD_RESULTS).

- When: right after the server's date changes (07:00 JST in winter, 06:00 in summer; Friday's on Saturday morning),
  once the live host has written a status file on the new day, or WAIT_S later without it. Days missed while ops was
  down come in one post. The books open silently with the first money seen on the account.
- Figures: the trades come from the live host's own log (host_<login>.csv, builds live-*), the balance from its status
  file. What moved the balance besides logged trades is shown apart (deposits, withdrawals, trades by hand), and the
  log's week is checked against the closed deals the EA counted.
- state/fx/gold/live_daily.jsonl: one line per reported server day, which also says where the next report starts.
  Research sessions cannot read it. A rehearsal on a demo account (fx/gold/rehearse.py) keeps its own file.
- The chart is drawn in a child process like the ones of ops/gold_report.py: matplotlib stays out of the ops service.
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import subprocess
import sys
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import pandas as pd

from ..child import NO_WINDOW, last_json
from ..fx.gold import control as C
from ..fx.gold import live as L
from ..fx.gold import rehearse as RH
from ..fx.gold.forward import host_skips, host_trades, server_date
from ..fx.gold.settings import paths
from ..fx.gold.tester import weekdays
from . import gold_panel as P
from . import gold_report as GR

log = logging.getLogger(__name__)
WAIT_S = 1800                   # for the live host's first status file of the new server day
SETTLE_S = 120                  # a trade closed this shortly before the status file may be missing in one of the two
MAX_LINES = 10
RENDER_TIMEOUT_S = 120
WEEKDAY_JA = "月火水木金土日"
SKIP_JA = {"lots": "最小ロットに届かない", "no_price": "円に換算できない", "open_risk": "全体のリスク上限",
           "trial_risk": "試用中のリスク上限",                      # only in older logs: no rule since 2026-12-24
           "order_failed": "注文の失敗", "invalid": "損切り幅などが無効", "account_loss": "口座の 1 日の損失上限",
           "module_loss": "モジュールの 1 日の損失上限", "trial_failed": "試用の損失枠", "clock": "取引時間外",
           "news": "指標の時間帯", "spread": "スプレッドの広がり", "paused": "新規だけ停止中",
           "manual_window": "休み・登録イベント", "removed": "外す指示のあと"}


# closed before the module wanted to ("other": by hand, the phone)
EARLY = ("news", "manual_window", "kill", "halt", "removed", "trial_loss", "other")


# ------------------------------------------------------------------ the record
def days_path(root: Path | None = None) -> Path:
    return paths(RH.books(root)).state / "live_daily.jsonl"


def read_days(root: Path | None = None) -> list[dict]:
    try:
        lines = days_path(root).read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        return []
    return [json.loads(ln) for ln in lines if ln.strip()]


def write_days(rows: list[dict], root: Path | None = None) -> None:
    p = days_path(root)
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "a", encoding="utf-8", newline="\n") as f:
        f.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)


def _day(d: str | date) -> date:
    return d if isinstance(d, date) else date.fromisoformat(d)


def _server_s(d: date) -> int:
    """The start of a server day on the server's clock (s)."""
    return (d - date(1970, 1, 1)).days * 86400


def day_ja(d: str | date) -> str:
    d = _day(d)
    return f"{d.month}/{d.day}（{WEEKDAY_JA[d.weekday()]}）"


def missing_days(last: str | None, today: date) -> list[date]:
    """The complete trading days after the last reported one (without any: only the newest)."""
    if last is None:
        return weekdays(today - timedelta(days=7), today)[-1:]
    return weekdays(_day(last) + timedelta(days=1), today)


# ------------------------------------------------------------------ the figures
def between(t: pd.DataFrame, a: date, b: date, col: str = "close_time") -> pd.DataFrame:
    """The rows whose server day is a .. b, in time order."""
    if not len(t):
        return t
    d = t[col].dt.date
    return t[(d >= a) & (d <= b)].sort_values(col, kind="stable")


def r_sum(t: pd.DataFrame) -> float:
    return float(L.known_risk(t)["r"].sum()) if len(t) else 0.0


def money(t: pd.DataFrame) -> float:
    return float(t["net"].sum()) if len(t) else 0.0


def new_rows(days: list[date], trades: pd.DataFrame, s: dict, prev: dict | None) -> list[dict]:
    """The records of these days. What the balance did besides the logged trades is only known up to the status file, so
    it goes to the newest day; `late` is what the log got for days reported before (a trade that closed while MT5 was
    down)."""
    clock = pd.Timestamp(int(P.num(s, "server_time")), unit="s")
    first, last = days[0], days[-1]
    after = trades[(trades["close_time"].dt.date > last) & (trades["close_time"] <= clock)] if len(trades) else trades
    end_balance = P.num(s, "balance") - money(after)
    before = between(trades, date(1970, 1, 1), first - timedelta(days=1))
    late = money(before) - prev["total_net"] if prev else 0.0
    late = late if abs(late) >= 1 else 0.0
    net = money(between(trades, first, last))
    other = end_balance - prev["balance"] - net - late if prev else 0.0
    other = other if abs(other) >= 1 else 0.0
    rows, bal, total, total_r = [], end_balance - net - other, money(before), r_sum(before)
    for d in days:
        t = between(trades, d, d)
        total, total_r, bal = total + money(t), total_r + r_sum(t), bal + money(t) + (other if d == last else 0.0)
        rows.append({"day": d.isoformat(), "balance": round(bal, 2), "net": round(money(t), 2), "r": round(r_sum(t), 4),
                     "trades": int(len(t)), "wins": int((t["net"] > 0).sum()) if len(t) else 0,
                     "other": round(other, 2) if d == last else 0.0, "late": round(late, 2) if d == first else 0.0,
                     "total_net": round(total, 2), "total_r": round(total_r, 4)})
    return rows


def week_gap(g: dict, s: dict, trades: pd.DataFrame) -> float | None:
    """The closed deals the EA counted this week minus the log's trades (both since the last 再開); None = not
    comparable."""
    clock = pd.Timestamp(int(P.num(s, "server_time")), unit="s")
    monday = clock.normalize() - pd.Timedelta(days=clock.weekday())
    resumed = L.resumed_at(g, s.get("login"))
    if resumed == float("inf") or "week_net" not in s:
        return None
    t = trades[trades["close_time"] >= max(monday, pd.Timestamp(int(resumed), unit="s"))] if len(trades) else trades
    if len(t) and (clock - t["close_time"].max()).total_seconds() < SETTLE_S:
        return None
    gap = P.num(s, "week_net") - money(t)
    return gap if abs(gap) >= 1 else 0.0


# ------------------------------------------------------------------ words
def yen(x: float) -> str:
    return f"{x:+,.0f} 円"


def head_line(t: pd.DataFrame, base: float) -> str:
    """The result of a period: its colour, yen, R, percent of the balance it began with, and the trades."""
    net, r = money(t), r_sum(t)
    if not len(t):
        return "⚪ **取引なし**"
    icon = "🟢" if net > 0 else "🔴" if net < 0 else "⚪"
    wins = int((t["net"] > 0).sum())
    pct = f"、{net / base:+.2%}" if base > 0 else ""
    return f"{icon} **{yen(net)}**（{r:+.1f} R{pct}）　取引 {len(t)} 回（{wins} 勝 {len(t) - wins} 敗）"


def expected_text(r: dict) -> str:
    """Where the live result lies in what the gate's trades let expect after as many trades (8 of 10 cases)."""
    if r["expected_r"] is None or r["band_r"] is None:
        return "想定は計算できません"
    lo, hi = r["expected_r"] - r["band_r"], r["expected_r"] + r["band_r"]
    where = "想定より悪い" if r["r"] < lo else "想定より良い" if r["r"] > hi else "想定の範囲内"
    return f"{where}（{lo:+.1f}〜{hi:+.1f} R）"


def module_text(r: dict, t: pd.DataFrame, label: str, trial_n: int) -> str:
    """One module: this period's result, the live total beside the expected range, the way left to the removal rule."""
    mine = t[t["magic"].astype("int64") == r["magic"]] if len(t) else t
    name = P.name_ja(r["name"], r.get("tag"))
    if not r["trades"]:
        return f"・{name} まだ決済なし"
    now = [f"{label} {r_sum(mine):+.1f} R（{len(mine)} 回、{yen(money(mine))}）"] if len(mine) else []
    out = [f"・{name} " + "｜".join([*now, f"通算 {r['r']:+.1f} R（{r['trades']} 回）: {expected_text(r)}"])]
    if r["why"]:
        out.append(f"**外します**: {r['why']}")
    else:
        out += [P.trial_ja(r, trial_n), f"外す基準まで {r['limit_r'] + r['dd_now']:.1f} R"]
    return "｜".join(filter(None, out))


def removal_ja(g: dict, lim: dict, rehearsal: bool = False) -> list[str]:
    """When a version is taken off the live account (live.decide_live, the EA's trial), with the numbers in force."""
    lv = g["live"]
    out = [
        f"最初の {lim['live_trial_trades']} 回の決済は試用です。その損失（含み損も数えます）が残高の {lim['live_trial_loss_pct']:g}% に"
        "達したら、EA がすぐに止めます。",
        f"通算の R が最高点から、ゲートのテストでの最大の下落の {lv['remove_dd_mult']:g} 倍まで下がったら外します。多くても "
        f"{lv['remove_dd_max_r']:g}R、1 回ごとの差が大きい版は {lv['remove_wide_max_r']:g}R です。",
        f"決済 {lv['remove_check_from']} 回目と、その後 {lv['remove_check_every']} 回ごとに、通算がマイナスなら外します。",
        f"バックテストどおりなら {g['forward']['remove_e_short']:g} 回に 1 回も起きないほど悪い成績なら外します。"]
    out.append(f"本番に入ってから {lv['renew_every_days']} 営業日ごとに、デモの直近 {lv['renew_weeks']} 週の合計を点検します（決済が "
               f"{lv['renew_min_closes']} 回未満なら {lv['renew_long_weeks']} 週）。マイナスなら本番から外して控えに回し、デモは続けます。"
               "その後の点検でプラスに戻れば、ゲートなしで本番に戻せます。")
    if rehearsal:                       # its books are a copy: what the forward demo throws out stays in them
        return [*out, "いまはリハーサル中なので、外れるのはリハーサルの中だけで、本物の記録は変わりません。"]
    return [*out, "フォワードのデモから外れたら、本番からも外します。", "控え以外の理由で外した版を本番に戻すには、ゲートからやり直しです。"]


def gone_modules(rows: list[dict], t: pd.DataFrame) -> list[str]:
    """Trades of the period by modules that are not on the live account any more."""
    here = {r["magic"] for r in rows}
    left = t[~t["magic"].astype("int64").isin(here)] if len(t) else t
    return [f"・`{name}`（外したモジュール） {r_sum(x):+.1f} R（{len(x)} 回、{yen(money(x))}）"
            for name, x in left.groupby("module")] if len(left) else []


def quality_text(rows: list[dict]) -> str:
    """Costs beside the gate's, and the same signals on the forward demo, over all live modules."""
    cost = [(r["cost_ratio"], r["trades"]) for r in rows if r["cost_ratio"] is not None and r["trades"]]
    gap = [(r["demo_gap_r"], r["demo_pairs"]) for r in rows if r["demo_gap_r"] is not None and r["demo_pairs"]]
    out = []
    if cost:
        out.append(f"約定コスト: ゲートの想定の {sum(c * n for c, n in cost) / sum(n for _, n in cost):.1f} 倍")
    if gap:
        n = sum(k for _, k in gap)
        out.append(f"同じシグナルのデモとの差 {sum(x * k for x, k in gap) / n:+.2f} R/回（{n} 回）")
    return "｜".join(out)


def counts_text(values: pd.Series, names: dict) -> str:
    return "、".join(f"{names.get(k, k)} {n}" for k, n in values.value_counts().items())


def _at(g: dict, t: pd.Timestamp) -> str:
    """A time of the trade log (server clock) in Japan time."""
    return C.jst_text(g, (t - pd.Timestamp(0)).total_seconds())


def trade_line(g: dict, x: Any) -> str:
    r = f"{x.r:+.1f} R、" if x.risk_money and x.risk_money > 0 else ""
    return (f"・`{x.module}` {'買い' if x.side == 'buy' else '売り'} {_at(g, x.open_time)[-5:]}→{_at(g, x.close_time)[-5:]} "
            f"**{yen(x.net)}**"
            f"（{r}{GR.REASON_JA.get(x.close_reason, x.close_reason)}）")


def releases_text(snap: dict) -> str:
    """The releases of the next trading day (its server day), in Japan time."""
    g = snap["g"]
    today = server_date(snap["now"], g["server_time"])
    day = weekdays(today, today + timedelta(days=10))[0]
    if snap["calendar_at"] is None:
        return f"{day_ja(day)}の指標: カレンダーを読めませんでした"
    out = []
    for w in snap["releases"]:
        if server_date(w["ts"], g["server_time"]) == day:
            at, a, b = (C.jst_text(g, C.server_now(g, x)) for x in (w["ts"], w["from"], w["to"]))
            out.append(f"{at[-5:]} {w['name']}（{a[-5:]}〜{b[-5:]} は建玉なし）")
    return f"{day_ja(day)}の指標: " + ("、".join(out) or "対象なし")


def _cut(lines: list[str], n: int = MAX_LINES) -> list[str]:
    return lines if len(lines) <= n else [*lines[:n - 1], f"・ほか {len(lines) - n + 1} 件"]


def _name(prefix: str) -> str:
    return "GOLD 本番" if prefix == "live-" else "GOLD リハーサル（デモ口座）"


def daily_text(snap: dict, rows: list[dict], skips: pd.DataFrame, ops: list[dict], prefix: str = "live-") -> str:
    """The post of one server day, or of the days ops missed."""
    g, s, trades, lim = snap["g"], snap["status"], snap["trades"], snap["limits"]
    a, b, end = _day(rows[0]["day"]), _day(rows[-1]["day"]), rows[-1]
    t = between(trades, a, b)
    net, other = sum(r["net"] for r in rows), end["other"]
    title = day_ja(b) if a == b else f"{day_ja(a)}〜{day_ja(b)}（{len(rows)} 日分）"
    start, stop = C.jst_text(g, _server_s(a)), C.jst_text(g, _server_s(b + timedelta(days=1)))
    out = [f"📊 **{_name(prefix)}の日報　{title}**", f"-# 日本時間 {start}〜{stop}",
           head_line(t, end["balance"] - net - other - rows[0]["late"])]
    monday, first = b - timedelta(days=b.weekday()), b.replace(day=1)
    sums = "｜".join(f"{k} {yen(money(between(trades, x, b)))}" for k, x in
                    (("今週", monday), ("今月", first), ("通算", date(1970, 1, 1))))
    out.append(f"残高 **{end['balance']:,.0f} 円**｜{sums}")
    room = {k: v for k, v in P.room(s, lim).items() if k != "今日"}
    peak = P.num(s, "peak")
    below = round(min(P.num(s, "equity") / peak - 1, 0), 3) or 0.0 if peak > 0 else 0.0
    out.append(f"最高値から {below:.1%}｜損失の上限まで: " + "・".join(f"{k} {max(v, 0):,.0f} 円" for k, v in room.items()))
    counted = P.counted_from(g, s, snap["now"])
    if counted:
        out.append(f"-# 最高値と損失の上限は、{counted}")
    if other:
        out.append(f"入出金など（EA の取引以外の増減）: {yen(other)}　※損益には入れていません")
    if rows[0]["late"]:
        out.append(f"前回の報告のあとに記録された決済: {yen(rows[0]['late'])}（通算には入っています）")
    if len(rows) > 1:
        out.append("日ごと: " + "・".join(f"{_day(r['day']).month}/{_day(r['day']).day} {yen(r['net'])}" for r in rows))
    if len(t):
        out += ["", "**取引**"] + _cut([trade_line(g, x) for x in t.itertuples()])
    mods = [module_text(r, t, "この日" if a == b else "この期間", int(lim["live_trial_trades"])) for r in snap["rows"]]
    if mods or gone_modules(snap["rows"], t):
        out += ["", "**モジュール**（通算は、この口座で動き始めてから）"] + _cut(mods) + gone_modules(snap["rows"], t)
    tail = [quality_text(snap["rows"])]
    if len(skips):
        tail.append(f"見送り {len(skips)} 回: {counts_text(skips['reason'], SKIP_JA)}")
    early = t[t["close_reason"].isin(EARLY)] if len(t) else t
    if len(early):
        tail.append(f"途中の決済 {len(early)} 回: {counts_text(early['close_reason'], GR.REASON_JA)}")
    if ops:
        tail.append("操作: " + "、".join(f"{C.jst_text(g, C.server_now(g, o['ts']))[-5:]} {o['text']}"
                                       + ("（効かず）" if o.get("ok") is False else "") for o in ops[-6:]))
    tail.append(releases_text(snap))
    gap = week_gap(g, s, trades)
    if gap:
        tail.append(f"⚠ EA が数えた今週の決済と取引の記録に {yen(gap)}の差があります（手動の取引か、記録漏れ）")
    held = [f"{i} {x}" for i, x in P.states(snap) if i in "🛑⛔⚠💤⏸"]
    return "\n".join(out + [""] + [x for x in tail if x] + held[:3])


def _balance_text(mine: list[dict], net: float) -> tuple[float, str]:
    """(the balance these days began with, what it did meanwhile). Only money in or out is 入出金など: what else it moved
    beside the period's trades (net) is a close of the time before that was booked late (2026-12-25)."""
    one, end = mine[0], mine[-1]["balance"]
    begin, other = one["balance"] - one["net"] - one["other"] - one["late"], sum(d["other"] for d in mine)
    late = end - begin - net - other
    beside = [f"入出金など {yen(other)}"] if other else []
    beside += [f"前の期間の決済で記録が遅れた分 {yen(late)}"] if abs(late) >= 1 else []
    return begin, f"残高 {begin:,.0f} 円 → **{end:,.0f} 円**" + (f"（{'、'.join(beside)}を含む）" if beside else "")


def period_text(kind: str, a: date, b: date, snap: dict, days: list[dict], prefix: str = "live-") -> str:
    """The post of a week or a month (the days a .. b), over its chart."""
    trades, mine = snap["trades"], [d for d in days if a <= _day(d["day"]) <= b]
    t = between(trades, a, b)
    begin, balance = _balance_text(mine, money(t))
    week = kind == "week"
    title = f"週報　{a.month}/{a.day}〜{b.month}/{b.day}" if week else f"月報　{a.year}年{a.month}月"
    out = [f"{'📈' if week else '🗓'} **{_name(prefix)}の{title}**", head_line(t, begin)]
    if len(t):
        loss = -float(t.loc[t["net"] < 0, "net"].sum())
        pf = f"{float(t.loc[t['net'] > 0, 'net'].sum()) / loss:.2f}" if loss else "―"
        out[-1] += f"、PF {pf}"
    out.append(f"{balance}｜通算 {yen(money(between(trades, date(1970, 1, 1), b)))}")
    if week:
        out.append("日ごと: " + "・".join(f"{WEEKDAY_JA[_day(d['day']).weekday()]} {d['net']:+,.0f}" for d in mine) + " 円")
    mods = [module_text(r, t, "今週" if week else "今月", int(snap["limits"]["live_trial_trades"])) for r in snap["rows"]]
    if mods or gone_modules(snap["rows"], t):
        out += ["", "**モジュール**（通算は、この口座で動き始めてから）"] + _cut(mods, 12) + gone_modules(snap["rows"], t)
    return "\n".join([*out, "", *filter(None, [quality_text(snap["rows"])]), "-# 表とすべての取引は、添付のファイルにあります"])


# ------------------------------------------------------------------ the details and the chart (child process)
def period_details(kind: str, a: date, b: date, g: dict, trades: pd.DataFrame, rows: list[dict], days: list[dict],
                   skips: pd.DataFrame, prefix: str = "live-") -> str:
    t = between(trades, a, b)
    out = [f"# {_name(prefix)}の{'週報' if kind == 'week' else '月報'} {a} 〜 {b}", "",
           "日付はサーバー時刻の 1 日（日本時間では、冬は 7 時、夏は 6 時に変わる）。", "",
           "## 日ごと", "", "| 日 | 損益（円） | R | 取引 | 勝ち | 入出金など（円） | 残高（円） |", "|---|---:|---:|---:|---:|---:|---:|"]
    mine = [d for d in days if a <= _day(d["day"]) <= b]
    out += [f"| {day_ja(d['day'])} | {d['net']:+,.0f} | {d['r']:+.1f} | {d['trades']} | {d['wins']} | "
            f"{d['other']:+,.0f} | {d['balance']:,.0f} |" for d in mine]
    out += [f"\n{day_ja(d['day'])}の残高には、それより前の日の決済で記録が遅れた分 {yen(d['late'])}が入っています。"
            for d in mine if d["late"]]
    out += ["", "## モジュール（いま本番にあるもの）", "",
            "| モジュール | 期間の R | 期間の取引 | 通算 R | 通算の取引 | 通算（円） | 想定 R（80% の幅） | 最高点からの下落 R（いま / 最大） | 外す基準 R | "
            "約定コスト（想定比） | デモとの差（R/回） |", "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for r in rows:
        x = t[t["magic"].astype("int64") == r["magic"]] if len(t) else t
        exp = "―" if r["expected_r"] is None or r["band_r"] is None else f"{r['expected_r']:+.1f} ± {r['band_r']:.1f}"
        cost = "―" if r["cost_ratio"] is None else f"{r['cost_ratio']:.2f}"
        gap = "―" if r["demo_gap_r"] is None else f"{r['demo_gap_r']:+.2f}（{r['demo_pairs']} 回）"
        name = r["name"] + (f"（版 {r['tag']}）" if r.get("tag") else "")
        out.append(f"| {name} | {r_sum(x):+.1f} | {len(x)} | {r['r']:+.1f} | {r['trades']} | {r['net']:+,.0f} | "
                   f"{exp} | {r['dd_now']:.1f} / {r['dd_r']:.1f} | -{r['limit_r']:.1f} | {cost} | {gap} |")
    out += ["", *gone_modules(rows, t)]
    if len(skips):
        out += ["", "## 見送り", "", "| モジュール | 理由 | 回数 |", "|---|---|---:|"]
        out += [f"| {m} | {SKIP_JA.get(why, why)} | {n} |" for (m, why), n in
                skips.groupby(["module", "reason"]).size().items()]
    out += ["", "## 取引（日本時間）", "", "| モジュール | 売買 | ロット | 入った時刻 | 出た時刻 | 建値 | 決済 | 損益（円） | R | 決済の理由 |",
            "|---|---|---:|---|---|---:|---:|---:|---:|---|"]
    out += [f"| {x.module} | {'買い' if x.side == 'buy' else '売り'} | {x.lots:.2f} | {_at(g, x.open_time)} | "
            f"{_at(g, x.close_time)} | {x.open_price:,.2f} | {x.close_price:,.2f} | {x.net:+,.0f} | {x.r:+.2f} | "
            f"{GR.REASON_JA.get(x.close_reason, x.close_reason)} |" for x in t.itertuples()] or ["| なし |||||||||| "]
    return "\n".join(out) + "\n"


def period_chart(kind: str, a: date, b: date, trades: pd.DataFrame, days: list[dict], root: Path, out: Path,
                 prefix: str = "live-") -> None:
    """The live total since the start (this period shaded), the days, and what each module made in the period."""
    plt = GR._pyplot(root)
    from matplotlib.dates import num2date

    t, upto = between(trades, a, b), between(trades, date(1970, 1, 1), b)
    fig = plt.figure(figsize=(10, 8.4), dpi=130)
    gs = fig.add_gridspec(2, 2, height_ratios=[1.5, 1], left=0.09, right=0.89, top=0.84, bottom=0.07, hspace=0.42,
                          wspace=0.42)
    shown = [d for d in days if _day(d["day"]) <= b]
    name = "週" if kind == "week" else "月"
    GR._head(fig, f"{_name(prefix)}　{a.month}/{a.day} 〜 {b.month}/{b.day}",
             f"この{name}の損益 {yen(money(t))}（{r_sum(t):+.1f} R）　取引 {len(t)} 回　残高 {shown[-1]['balance']:,.0f} 円")
    start = min([_day(shown[0]["day"]), *(upto["close_time"].dt.date.head(1) if len(upto) else [])])
    ax = fig.add_subplot(gs[0, :])
    shade = (a - start).days > 0.4 * (b - start).days       # else its label would hit the title
    GR._equity(ax, upto, start, b + timedelta(days=1), "通算の損益（円、入出金は含まない）", a if shade else None, f"この{name}")
    if (b - start).days < 200:                          # the house format (year / month) would repeat itself
        ax.xaxis.set_major_formatter(lambda x, _: f"{num2date(x).month}/{num2date(x).day}")
    bars = shown[-20:] if kind == "week" else [d for d in shown if _day(d["day"]) >= a]
    GR._bars(fig.add_subplot(gs[1, 0]), "日ごとの損益（円）" + ("、薄い色は前の週まで" if kind == "week" and len(bars) > 5 else ""),
             [f"{_day(d['day']).month}/{_day(d['day']).day}" for d in bars], [d["net"] for d in bars],
             solid=[_day(d["day"]) >= a for d in bars], every=max(1, -(-len(bars) // 6)))
    ax = fig.add_subplot(gs[1, 1])
    by = (L.known_risk(t).groupby("module")["r"].sum().sort_values() if len(t) else pd.Series(dtype=float)).tail(10)
    for i, v in enumerate(by):
        ax.barh(i, v, height=0.5, color=GR.BLUE if v >= 0 else GR.RED)
        ax.annotate(f"{v:+.1f}", (v, i), xytext=(5 if v >= 0 else -5, 0), textcoords="offset points", va="center",
                    ha="left" if v >= 0 else "right", fontsize=10, color=GR.INK)
    GR._style(ax, f"モジュールごとの R（この{name}）")
    ax.grid(visible=False)
    ax.set_xticks([])
    ax.axvline(0, color=GR.SUB, linewidth=1)
    ax.set_yticks(range(len(by)), [str(m).removeprefix("gold_") for m in by.index], fontsize=9)
    ax.set_ylim(-0.6, max(len(by), 4) - 0.4)
    ax.margins(x=0.2)
    fig.savefig(out)
    plt.close(fig)


def render(kind: str, a: date, b: date, root: Path, prefix: str = "live-", g: dict | None = None) -> dict:
    """{"png", "md"} of a week or a month, from the log and the records."""
    from ..fx.gold.settings import load_gold_settings

    g = load_gold_settings(root=root) if g is None else g
    folder = GR._state(root) / "charts"
    folder.mkdir(parents=True, exist_ok=True)
    GR.prune(folder)
    trades, days = host_trades(g, prefix), read_days(root)
    png, md = (folder / f"{prefix}{kind}_{b}.{x}" for x in ("png", "md"))
    skips = between(host_skips(g, prefix), a, b, "time")
    rows = P.tagged(L.judge_live(g, root, trades=trades))
    md.write_text(period_details(kind, a, b, g, trades, rows, days, skips, prefix), encoding="utf-8")
    period_chart(kind, a, b, trades, days, root, png, prefix)
    return {"png": str(png), "md": str(md)}


def render_child(kind: str, a: date, b: date, root: Path, prefix: str) -> dict:
    """render in a child process; {} when it failed (the post then goes out without the chart)."""
    try:
        p = subprocess.run([sys.executable, "-m", "botterter.ops.gold_live_report", kind, str(a), str(b), prefix,
                            "--root", str(root)], stdin=subprocess.DEVNULL, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=RENDER_TIMEOUT_S, creationflags=NO_WINDOW,
                           env={**os.environ, "PYTHONIOENCODING": "utf-8"})
    except (OSError, subprocess.TimeoutExpired) as e:
        log.warning("gold live %s chart: %s", kind, e)
        return {}
    d = last_json(p.stdout) if p.returncode == 0 else None
    if d is None:
        log.warning("gold live %s chart failed (exit %s): %s", kind, p.returncode, p.stderr[-1500:])
    return d or {}


# ------------------------------------------------------------------ when
def periods(days: list[date], today: date) -> list[tuple[str, date, date]]:
    """The newest week and month that ended with these days."""
    out = []
    ends = [d for d in days if not [x for x in weekdays(d + timedelta(days=1), today + timedelta(days=9))
                                    if x.isocalendar()[:2] == d.isocalendar()[:2]]]
    if ends:
        out.append(("week", ends[-1] - timedelta(days=ends[-1].weekday()), ends[-1]))
    ends = [d for d in days if weekdays(d + timedelta(days=1), d + timedelta(days=12))[0].month != d.month]
    if ends:
        out.append(("month", ends[-1].replace(day=1), ends[-1]))
    return out


def make(cfg: dict, g: dict, root: Path | None, state: dict, now_s: float) -> tuple[list[dict], list[dict], str]:
    """(posts {text, png, md}, the records to append once they are on their way, the builds' prefix). `state` keeps
    since when a report waits for the live host's status file."""
    s, prefix = L.live_status(g), RH.prefix(root)
    # right before and after a rehearsal the other build may still run, on the other account
    if s is None or not s["build"].startswith(prefix) or (s.get("trade_mode") == "demo") != (prefix != "live-"):
        return [], [], prefix
    past = read_days(root)
    today = server_date(now_s, g["server_time"])
    days = missing_days(past[-1]["day"] if past else None, today)
    if not days:
        state.pop("live_report_wait", None)
        return [], [], prefix
    trades = host_trades(g, prefix)
    if not past:                 # the books open with the first money seen: the first post is about the day after that
        funded = P.num(s, "balance") > 0 or len(trades)
        rows = new_rows(days, trades, s, None) if funded else []
        return [], [{**r, "until": now_s} for r in rows], prefix
    midnight = C.utc_of(g, _server_s(today))
    age = L.status_age_min(s, now_s)
    current = float(s["ts_utc"]) >= midnight and age is not None and age <= float(g["live"]["stale_min"])
    closed = C.utc_of(g, (trades["close_time"].max() - pd.Timestamp(0)).total_seconds()) if len(trades) else 0.0
    settled = float(s["ts_utc"]) - closed >= SETTLE_S            # its balance surely holds the last trade
    if not (current and settled) and now_s - state.setdefault("live_report_wait", now_s) < WAIT_S:
        return [], [], prefix
    state.pop("live_report_wait", None)
    snap = P.snapshot(cfg, g, root, now_s, ahead_h=6 * 24)
    rows, a, b = new_rows(days, trades, s, past[-1]), days[0], days[-1]
    ops = C.read_ops(root, past[-1]["until"], midnight)         # a weekend's operations are in Monday's report
    rows[-1]["until"] = midnight
    skips = between(host_skips(g, prefix), a, b, "time")
    posts = [{"text": daily_text(snap, rows, skips, ops, prefix)}]
    posts += [{"text": period_text(k, x, y, snap, past + rows, prefix), "period": (k, x, y)}
              for k, x, y in periods(days, today)]
    return posts, rows, prefix


def main(argv: list[str] | None = None) -> int:
    from ..data.query import research_cutoff_ms

    ap = argparse.ArgumentParser()
    ap.add_argument("kind", choices=("week", "month"))
    ap.add_argument("start", type=date.fromisoformat)
    ap.add_argument("end", type=date.fromisoformat)
    ap.add_argument("prefix", choices=("live-", "rehearse-"))
    ap.add_argument("--root", required=True)
    a = ap.parse_args(argv)
    if research_cutoff_ms() is not None:
        print("not in a research session", file=sys.stderr)
        return 2
    print(json.dumps(render(a.kind, a.start, a.end, Path(a.root), a.prefix)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
