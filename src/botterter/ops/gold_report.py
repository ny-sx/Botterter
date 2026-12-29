"""The GOLD EA lane's backtest and gate posts in Japanese, with a chart (human request 2026-12-24).

- `test_text` / `gate_text`: the message, from the registry row alone (used in the ops process: no pandas, no plots).
- `render`: the chart (PNG) and the details (Markdown, Japanese), from the trade lists in state/fx/gold/runs/. It runs in
  a child process (`python -m botterter.ops.gold_report test|gate <row id> --root <root>`): matplotlib and the trade
  lists stay out of the ops service's memory. Output: state/fx/gold/charts/, the pictures are
  removed after KEEP_DAYS, the texts, which the GOLD app shows, after KEEP_TEXT_DAYS.

A gate chart shows the holdout, so everything here stays under state/ (hidden from research runs) and `main` refuses to
run in a research session. The research runs' own reports (reports/fx_gold/tests/, gate/) are not touched.
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import re
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

from ..child import NO_WINDOW, last_json
from ..fx.gold.summaries import summary_line

log = logging.getLogger(__name__)
KEEP_DAYS = 14
KEEP_TEXT_DAYS = 365             # as long as the GOLD app keeps the post (gold_app/store.py)
RENDER_TIMEOUT_S = 120

STATUS_JA = {"failed": "実行失敗", "error": "エラー", "timeout": "時間内に終わらず", "compile_error": "コンパイルエラー",
             "aborted": "中断"}
REASON_JA = {"tp": "利確", "sl": "損切り", "time": "保有時間の上限", "news": "指標発表の前", "manage": "EA の判断（建値など）",
             "eod": "日次の終了", "friday": "週末の前", "signal": "反対シグナル", "reverse": "ドテン",
             "account_daily_loss": "1 日の損失上限", "account_stop": "口座の損失上限", "trial_loss": "試用の損失枠",
             "halt": "自動停止", "kill": "全停止", "manual_window": "休み・登録イベント", "removed": "外す指示",
             "other": "手動・その他", "stop_out": "強制ロスカット"}
SIDE_JA = {"buy": "買い", "sell": "売り"}
CHECK_JA = {"tester": "テスターの実行", "history": "実ティックの割合", "log_matches_tester": "取引記録とテスターの一致",
            "walk_forward": "検証に必要な日数", "oos_net": "検証期間すべての損益",
            "costs_stressed": "検証期間すべて（スプレッド 2 倍）", "window_consistency": "プラスの区間の数",
            "min_trades_oos": "検証期間の取引回数", "deflated_sharpe": "偶然でない確からしさ（DSR）",
            "holdout": "最終確認期間", "recent_windows": "直近の区間", "recent_costs_stressed": "直近の区間（スプレッド 2 倍）"}
CHECK_ORDER = ("tester", "recent_windows", "recent_costs_stressed", "holdout", "history", "log_matches_tester", "walk_forward",
               "oos_net", "costs_stressed", "window_consistency", "min_trades_oos", "deflated_sharpe")


# ------------------------------------------------------------------ words
def yen(x) -> str:
    return "?" if x is None else f"{float(x):+,.0f} 円"


def rr(x) -> str:
    return "?" if x is None else f"{float(x):+.1f} R"


def params_text(p: dict | str | None) -> str:
    d = json.loads(p or "{}") if isinstance(p, str) or p is None else p
    return "、".join(f"{k}={v:g}" if isinstance(v, (int, float)) else f"{k}={v}" for k, v in sorted(d.items())) or "なし"


def message_ja(msg: str) -> str:
    """The framework's usual failure messages in Japanese; any other one (compiler output) as it is."""
    if "wrote no summary" in msg:
        return "EA が結果を書き出しませんでした（EA が起動しなかったか、テスターが途中で止まりました）" + \
            ("。テスト回数には数えません" if "Not counted" in msg else "")
    if "stopped before the run was recorded" in msg:
        return "テストの途中で PC か処理が止まりました。テスト回数には数えます"
    if "is not this module and framework" in msg:
        return "テスターが別のビルドの EA を実行しました"
    if (m := re.search(r"no result within (\S+) min", msg)):
        return f"{m[1]} 分以内に結果が出ませんでした"
    return msg


def test_text(r, root: Path | None = None) -> str:
    """One research tester run (a tester_runs row of kind test) for the backtest channel."""
    res = json.loads(r["result_json"] or "{}")
    st = res.get("stats") or {}
    who = f"研究 `{r['research_run']}`" if r["research_run"] else "手動"
    head = f"🧪 **GOLD バックテスト** `{r['name']}`\n{summary_line(r['name'], root)}"
    cond = [f"-# 期間 {r['from_date']} 〜 {r['to_date']}｜{res.get('symbol') or '?'}｜{who}｜v{r['version']}",
            f"-# 設定: {params_text(r['params_json'])}"]
    if r["status"] != "done":
        why = message_ja(res.get("message") or "")
        return "\n".join([head, f"⚠️ **結果なし: {STATUS_JA.get(r['status'], '')}（{r['status']}）** {why}".rstrip(), *cond])
    net, net_r = float(r["net"] or 0), float(r["net_r"] or 0)
    if not r["trades"]:
        verdict = "⚪ **取引なし**"
    else:
        mark = "🟢 **プラス" if net > 0 and net_r > 0 else "🔴 **マイナス" if net <= 0 and net_r <= 0 else \
            "🟡 **円と R で符号が違う"
        verdict = f"{mark}　{yen(net)}（{rr(net_r)}）**"
    parts = [f"取引 {r['trades'] or 0} 回"]
    if st.get("win_rate") is not None:
        parts.append(f"勝率 {st['win_rate']:.0%}")
    if st.get("pf") is not None:
        parts.append(f"PF {st['pf']:.2f}")
    if st.get("max_dd") is not None:
        parts.append(f"最大ドローダウン {float(st['max_dd']):,.0f} 円")
    if r["quality"] is not None:
        parts.append(f"実ティック {float(r['quality']):.0%}")
    lines = [head, verdict, "｜".join(parts), *cond]
    if res.get("mismatch"):
        lines.append(f"⚠️ 取引記録とテスターの数字が合いません: {res['mismatch']}")
    return "\n".join(lines)


def _needed(msg: str) -> str:
    """The threshold as the gate wrote it at the time (">= 95%"), not today's setting."""
    m = re.search(r">= (\d[\d.,]*%?)", msg or "")
    return m[1] if m else ""


def check_text(key: str, msg: str, s: dict) -> str:
    """One gate check: its name, the figures and what it needed. The figures come from the summary."""
    name, need = CHECK_JA.get(key, key), _needed(msg)
    at_least = f"（基準 {need} 以上）" if need else ""
    n_rec = s.get("recent_folds")
    if key in ("recent_windows", "recent_costs_stressed") and n_rec:
        name = f"直近 {n_rec} 区間" + ("（スプレッド 2 倍）" if key == "recent_costs_stressed" else "")
    val = None
    def money(net: str, r: str) -> str:             # gates before 2026-12-23 have no R figures
        return yen(s[net]) + (f"・{rr(s[r])}" if s.get(r) is not None else "")

    if key == "recent_windows" and "recent_net" in s:
        val = f"{money('recent_net', 'recent_r')}・{s.get('recent_trades')} 回"
    elif key == "recent_costs_stressed" and "recent_net_stressed" in s:
        val = money("recent_net_stressed", "recent_r_stressed")
    elif key == "holdout" and "holdout_net" in s:
        val = f"{money('holdout_net', 'holdout_r')}・{s.get('holdout_trades')} 回" + \
            (f"（{need} 回以上）" if need else "")
        if s.get("slow"):
            old = s.get("old_years")
            val += "。取引が少ない戦略なので、2021〜2023 年もプラスが条件: " + (
                "まだ確かめていません" if old is None else "結果が出ませんでした" if "hidden" not in old else
                f"1 回平均 {old['hidden']['avg_r']:+.2f} R・{old['hidden']['n']} 回")
    elif key == "history" and (m := re.search(r"([\d.]+%)", msg or "")):
        val = f"{m[1]}{at_least}"
    elif key == "oos_net" and "oos_net" in s:
        val = money("oos_net", "oos_r")
    elif key == "costs_stressed" and "oos_net_stressed" in s:
        val = yen(s["oos_net_stressed"])
    elif key == "window_consistency" and "positive_folds" in s:
        val = f"{len(s.get('folds') or [])} 区間のうち {s['positive_folds']}{at_least}"
    elif key == "min_trades_oos" and "oos_trades" in s:
        val = f"{s['oos_trades']} 回{at_least}"
    elif key == "deflated_sharpe" and "dsr" in s:
        val = f"{s['dsr']:.3f}{at_least}"
    elif key == "walk_forward" and (m := re.search(r"only (\d+) trading days", msg or "")):
        val = f"最終確認期間の前に {m[1]} 営業日しかありません"
    elif key == "log_matches_tester" and "match the tester" not in (msg or "") and msg:
        val = msg
    elif key == "tester" or key not in CHECK_JA:
        val = message_ja(msg or "")
    return name + (f": {val}" if val else "")


def split_checks(r) -> tuple[list, list, dict]:
    """(checks a pass needs, checks only shown, summary); each check is (key, ok, message)."""
    s = json.loads(r["summary_json"] or "{}")
    checks = json.loads(r["checks_json"] or "{}")
    req = s.get("required")                         # None = every check
    order = {k: i for i, k in enumerate(CHECK_ORDER)}
    rows = [(k, bool(v[0]), v[1]) for k, v in sorted(checks.items(), key=lambda kv: order.get(kv[0], 99))]
    return [x for x in rows if req is None or x[0] in req], [x for x in rows if req is not None and x[0] not in req], s


def _tier(s: dict, root: Path | None) -> tuple[str, str]:
    """(the evidence tier of a pass, what it needs in the forward before a live candidacy), as the forward lane will
    use them (human request 2026-12-24); empty when they cannot be worked out: the post goes out without them."""
    try:
        from ..fx.gold.forward import TIER_JA, evidence_tier, rules_for, tier_needs
        from ..fx.gold.settings import load_gold_settings

        fw = rules_for(bool(s.get("slow")), load_gold_settings(root=root)["forward"])
        tier = evidence_tier(s, fw)
        days, closes = tier_needs(tier, fw)
    except Exception:  # noqa: BLE001 - the gate's result must be told whatever is wrong with the settings
        log.exception("no evidence tier for the gate post")
        return "", ""
    return TIER_JA[tier], f"本番候補まで: フォワードで {days} 営業日・決済 {closes} 回以上（ほかに損益などの条件あり）"


def gate_text(r, root: Path | None = None) -> str:
    need, shown, s = split_checks(r)
    tier, needs = _tier(s, root) if r["passed"] else ("", "")
    # the verdict first: a notification shows two or three lines (2026-12-26)
    verdict = "✅ **GOLD ゲート 合格" + (f"（{tier}）" if tier else "") if r["passed"] else "❌ **GOLD ゲート 不合格"
    lines = [f"{verdict}** `{r['name']}`", summary_line(r["name"], root)]
    if r["passed"]:
        lines.append("フォワード用ホスト EA（KIWAMI デモ）に組み込みます")
    if needs:
        lines.append(needs)
    if r["passed"] and s.get("seen"):
        lines.append("デモの取引や最新の相場を見て生まれた案なので、本番候補の強さ t はフォワードの取引だけで計算します")
    if need:
        lines += ["", "**合否を決める項目**"] + [f"{'✅' if ok else '❌'} {check_text(k, m, s)}" for k, ok, m in need]
    if shown:
        lines += ["", "**参考（合否に使いません）**"] + [f"{'○' if ok else '△'} {check_text(k, m, s)}" for k, ok, m in shown]
    lines.append("")
    if s.get("window"):
        lines.append(f"-# 期間 {s['window'][0]} 〜 {s['window'][1]}（最終確認は {s.get('holdout_start')} から）｜v{r['version']}")
    else:
        lines.append(f"-# v{r['version']}")
    if s.get("params"):
        lines.append(f"-# 選んだ設定: {params_text(s['params'])}")
    if r["passed"]:
        lines.append("-# 独立レビューは次の GOLD 研究で行います")
    return "\n".join(lines)


# ------------------------------------------------------------------ the runs behind a post
def _state(root: Path) -> Path:
    return Path(root) / "state" / "fx" / "gold"


def _connect(root: Path) -> sqlite3.Connection:
    db = sqlite3.connect(f"{(_state(root) / 'registry.sqlite').as_uri()}?mode=ro", uri=True, timeout=30)
    db.row_factory = sqlite3.Row
    return db


def _csv(root: Path, run_id: str) -> Path:
    return _state(root) / "runs" / run_id / f"{run_id}.csv"


def gate_points(db: sqlite3.Connection, r) -> list[list]:
    """The tester runs of each grid point of a gate job, one per data segment (the last one that worked)."""
    s = json.loads(r["summary_json"] or "{}")
    runs = db.execute("select * from tester_runs where kind = 'gate' and status = 'done' and job_id = ? and name = ? "
                      "and version = ? order by id", (r["job_id"], r["name"], r["version"])).fetchall()
    out = []
    for p in s.get("grid") or []:
        seg = {(x["from_date"], x["to_date"]): x for x in runs if json.loads(x["params_json"] or "{}") == p}
        out.append([seg[k] for k in sorted(seg)])
    return out


def render_child(kind: str, row_id: int, root: Path) -> dict:
    """{"png", "md"} of a post, made in a child process; {} when it failed (the post then goes out without them)."""
    try:
        p = subprocess.run([sys.executable, "-m", "botterter.ops.gold_report", kind, str(row_id), "--root", str(root)],
                           stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=RENDER_TIMEOUT_S, creationflags=NO_WINDOW,
                           env={**os.environ, "PYTHONIOENCODING": "utf-8"})
    except (OSError, subprocess.TimeoutExpired) as e:
        log.warning("gold %s chart %s: %s", kind, row_id, e)
        return {}
    d = last_json(p.stdout) if p.returncode == 0 else None
    if d is None:
        log.warning("gold %s chart %s failed (exit %s): %s", kind, row_id, p.returncode, p.stderr[-1500:])
    return d or {}


# ------------------------------------------------------------------ the chart (child process only)
BLUE, RED, INK, SUB, GRID, SURFACE, SHADE = "#257de0", "#dc3c3d", "#191919", "#666666", "#e4e4e4", "#ffffff", "#f1f1f1"
FONTS = ("meiryo.ttc", "YuGothM.ttc", "msgothic.ttc")          # Meiryo reads best at a phone's size
FONTS_BOLD = ("meiryob.ttc", "YuGothB.ttc")


def _pyplot(root: Path):
    # the ops service runs as LocalSystem: keep matplotlib's font cache in a folder it can surely write
    os.environ.setdefault("MPLCONFIGDIR", str(_state(root) / "charts" / "mpl"))
    import matplotlib

    matplotlib.use("Agg")
    from matplotlib import font_manager as fm
    from matplotlib import pyplot as plt

    folder = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
    for names in (FONTS, FONTS_BOLD):
        f = next((folder / n for n in names if (folder / n).exists()), None)
        if f is not None:
            fm.fontManager.addfont(str(f))
            if names is FONTS:
                plt.rcParams["font.family"] = fm.FontProperties(fname=str(f)).get_name()
    plt.rcParams.update({"font.size": 11, "text.color": INK, "axes.labelcolor": SUB, "xtick.color": SUB,
                         "ytick.color": SUB, "axes.edgecolor": GRID, "axes.unicode_minus": False,
                         "figure.facecolor": SURFACE, "axes.facecolor": SURFACE})
    return plt


def _style(ax, title: str) -> None:
    from matplotlib.ticker import FuncFormatter

    ax.set_title(title, loc="left", fontsize=12, fontweight="bold", color=INK, pad=8)
    for k in ("top", "right", "left"):
        ax.spines[k].set_visible(False)
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    ax.tick_params(length=0)
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:,.0f}"))


def _bars(ax, title: str, labels: list[str], values: list[float], solid: list[bool] | None = None,
          every: int = 1, value_labels: bool = False) -> None:
    solid = solid or [True] * len(values)
    for i, (v, s) in enumerate(zip(values, solid)):
        ax.bar(i, v, width=0.6, color=BLUE if v >= 0 else RED, alpha=1.0 if s else 0.35)
        if value_labels:
            ax.annotate(f"{v:+,.0f}", (i, v), xytext=(0, 4 if v >= 0 else -4), textcoords="offset points",
                        ha="center", va="bottom" if v >= 0 else "top", fontsize=10, color=INK)
    _style(ax, title)
    ax.axhline(0, color=SUB, linewidth=1)
    ax.set_xticks(range(0, len(labels), every), labels[::every])
    ax.set_xlim(-0.6, max(len(labels), 4) - 0.4)
    if value_labels:
        ax.margins(y=0.18)


def _equity(ax, t, start, end, title: str, shade_from=None, shade_text: str = "最終確認期間") -> None:
    import matplotlib.dates as mdates
    import pandas as pd

    x = [pd.Timestamp(start), *t["close_time"]]
    y = [0.0, *t["net"].cumsum()]
    if shade_from is not None:
        ax.axvspan(pd.Timestamp(shade_from), pd.Timestamp(end), color=SHADE, linewidth=0)
        ax.annotate(shade_text, (pd.Timestamp(shade_from), 1), xycoords=("data", "axes fraction"), xytext=(0, 4),
                    textcoords="offset points", va="bottom", fontsize=10, color=SUB)
    ax.plot(x, y, color=BLUE, linewidth=2, solid_joinstyle="round")
    ax.fill_between(x, y, 0, color=BLUE, alpha=0.1, linewidth=0)
    ax.plot(x[-1], y[-1], "o", color=BLUE, markersize=8, markeredgecolor=SURFACE, markeredgewidth=1.5, clip_on=False)
    ax.annotate(f"{y[-1]:+,.0f}", (x[-1], y[-1]), xytext=(9, 0), textcoords="offset points", va="center",
                fontsize=11, fontweight="bold", color=INK, annotation_clip=False)
    _style(ax, title)
    ax.axhline(0, color=SUB, linewidth=1)
    ax.set_xlim(pd.Timestamp(start), pd.Timestamp(end))
    _dates(ax, mdates)


def _dates(ax, mdates) -> None:
    ax.xaxis.set_major_locator(mdates.AutoDateLocator(minticks=4, maxticks=9))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%y/%m"))


def _month_bars(ax, t, start, end) -> None:
    import pandas as pd

    months = pd.period_range(pd.Timestamp(start), pd.Timestamp(end) - pd.Timedelta(days=1), freq="M")
    by = t.groupby(t["close_time"].dt.to_period("M"))["net"].sum().reindex(months, fill_value=0.0)
    _bars(ax, "月ごとの損益（円）", [f"{m.year % 100:02d}/{m.month:02d}" for m in months], list(by),
          every=max(1, -(-len(months) // 6)))


def _hour_bars(ax, t) -> None:
    by = t.groupby(t["open_time"].dt.hour)["net"].sum()
    hours = list(range(int(by.index.min()), int(by.index.max()) + 1))
    _bars(ax, "エントリー時刻ごとの損益（円、サーバー時刻）", [str(h) for h in hours],
          [float(by.get(h, 0.0)) for h in hours], every=2 if len(hours) > 12 else 1)


def _head(fig, title: str, sub: str) -> None:
    fig.suptitle(title, x=0.02, y=0.985, ha="left", va="top", fontsize=15, fontweight="bold", color=INK)
    fig.text(0.02, 0.945, sub, ha="left", va="top", fontsize=11, color=SUB)


def test_chart(r, t, root: Path, out: Path) -> None:
    plt = _pyplot(root)
    fig = plt.figure(figsize=(10, 9.2), dpi=130)
    gs = fig.add_gridspec(3, 2, height_ratios=[2.2, 1, 1.7], left=0.09, right=0.89, top=0.87, bottom=0.05, hspace=0.5,
                          wspace=0.28)
    _head(fig, r["name"], f"バックテスト　{r['from_date']} 〜 {r['to_date']}　取引 {len(t)} 回　{yen(t['net'].sum())}"
                          f"（{rr(t['r'].sum())}）")
    _equity(fig.add_subplot(gs[0, :]), t, r["from_date"], r["to_date"], "累積損益（円）")
    import matplotlib.dates as mdates
    import pandas as pd

    ax = fig.add_subplot(gs[1, :])
    eq = t["net"].cumsum()
    dd = eq - eq.cummax().clip(lower=0)
    ax.fill_between([pd.Timestamp(r["from_date"]), *t["close_time"]], [0.0, *dd], 0, color=RED, alpha=0.35, linewidth=0)
    _style(ax, f"ドローダウン（円）　最大 {dd.min():,.0f} 円")
    ax.set_xlim(pd.Timestamp(r["from_date"]), pd.Timestamp(r["to_date"]))
    _dates(ax, mdates)
    _month_bars(fig.add_subplot(gs[2, 0]), t, r["from_date"], r["to_date"])
    _hour_bars(fig.add_subplot(gs[2, 1]), t)
    fig.savefig(out)
    plt.close(fig)


def deciding_folds(s: dict) -> list[bool]:
    """Which walk-forward windows the verdict of a gate rests on (the others are only shown)."""
    n, req, n_rec = len(s["folds"]), s.get("required"), int(s.get("recent_folds") or 0)
    every = req is None or bool({"oos_net", "costs_stressed", "window_consistency"} & set(req))
    return [every or i >= n - n_rec for i in range(n)]


def _grid_labels(grid: list[dict]) -> list[str]:
    vary = [k for k in sorted(grid[0]) if len({json.dumps(p.get(k)) for p in grid}) > 1]
    return ["\n".join(f"{k}={p[k]:g}" if isinstance(p.get(k), (int, float)) else f"{k}={p.get(k)}" for k in vary)
            for p in grid]


def gate_chart(r, s: dict, t, points: list[list], root: Path, out: Path) -> None:
    import pandas as pd

    plt = _pyplot(root)
    fig = plt.figure(figsize=(10, 10.4), dpi=130)
    gs = fig.add_gridspec(3, 2, height_ratios=[2, 1.6, 1.6], left=0.09, right=0.89, top=0.885, bottom=0.085, hspace=0.5,
                          wspace=0.28)
    start, end = s["window"]
    _head(fig, f"{r['name']}　{'合格' if r['passed'] else '不合格'}",
          f"ゲート　{start} 〜 {end}　選んだ設定: {params_text(s.get('params'))}")
    _equity(fig.add_subplot(gs[0, :]), t, start, end, "累積損益（円、選んだ設定で全期間）", s["holdout_start"])
    folds, dep, decides = s["folds"], float(s["deposit"]), deciding_folds(s) + [True]
    labels = [f"{pd.Timestamp(f['test_start']):%y/%m}〜{pd.Timestamp(f['test_end']):%y/%m}" for f in folds] + \
        ["最終確認"]
    labels = [f"{a}\n{'【合否】' if d else '参考'}" for a, d in zip(labels, decides)]
    _bars(fig.add_subplot(gs[1, :]), "検証区間ごとの損益（円、区間ごとに直前までのデータで選んだ設定）", labels,
          [f["test_return"] * dep for f in folds] + [s["holdout_net"]], solid=decides, value_labels=True)
    _month_bars(fig.add_subplot(gs[2, 0]), t, start, end)
    ax = fig.add_subplot(gs[2, 1])
    if len(points) > 1 and all(points):
        names = _grid_labels(s["grid"])
        names[s["chosen"]] += "\n【採用】"
        _bars(ax, "設定ごとの損益（円、全期間）", names, [sum(float(x["net"] or 0) for x in p) for p in points])
        ax.tick_params(axis="x", labelsize=10 if len(points) <= 4 else 8)
    else:
        _hour_bars(ax, t)
    fig.savefig(out)
    plt.close(fig)


# ------------------------------------------------------------------ the details (Markdown)
def _stats_md(t, deposit: float) -> list[str]:
    from ..fx.gold.tester import trade_stats

    st = trade_stats(t, deposit)
    if not st["trades"]:
        return ["- 取引なし"]
    pf = "―" if st["pf"] is None else f"{st['pf']:.2f}"
    out = [f"- 損益: {yen(st['net'])}（元本 {deposit:,.0f} 円の {st['net'] / deposit:+.2%}）、{rr(st['net_r'])}",
           f"- 取引: {st['trades']} 回、勝率 {st['win_rate']:.0%}、PF {pf}、平均保有 {st['avg_hold_min']:.0f} 分",
           f"- 最大ドローダウン: {yen(st['max_dd'])}（{st['max_dd_pct']:+.2%}）、{rr(st['max_dd_r'])}",
           "- 決済の理由: " + "、".join(f"{REASON_JA.get(k, k)} {v} 回" for k, v in
                                  sorted(st["reasons"].items(), key=lambda kv: -kv[1]))]
    for title, key in (("年", "by_year"), ("向き", "by_side"), ("月", "by_month"), ("エントリー時刻（サーバー）", "by_hour")):
        out += ["", f"| {title} | 取引 | 損益（円） | R |", "|---|---:|---:|---:|"]
        out += [f"| {SIDE_JA.get(k, k)} | {v['trades']} | {v['net']:+,.0f} | {v['r']:+.1f} |"
                for k, v in st[key].items()]
    return out


def test_details(r, t, deposit: float) -> str:
    res = json.loads(r["result_json"] or "{}")
    lines = [f"# GOLD バックテスト {r['name']} v{r['version']}", "",
             f"- 期間: {r['from_date']} 〜 {r['to_date']}（終了日は含まない）、銘柄 {res.get('symbol') or '?'}",
             f"- 設定: {params_text(r['params_json'])}", f"- テスター実行: {r['run_id']}"]
    skips = {k[5:]: v for k, v in (res.get("summary") or {}).items() if k.startswith("skip_") and v not in ("0", "")}
    if skips:
        lines.append("- フレームワークが見送ったエントリー: " + "、".join(f"{k} {v}" for k, v in skips.items()))
    return "\n".join([*lines, "", *_stats_md(t, deposit)]) + "\n"


def gate_details(r, s: dict, t, points: list[list], root: Path) -> str:
    need, shown, _ = split_checks(r)
    lines = [f"# GOLD ゲート {r['name']} v{r['version']}: {'合格' if r['passed'] else '不合格'}", "",
             f"- 期間: {s['window'][0]} 〜 {s['window'][1]}、最終確認期間は {s['holdout_start']} から",
             f"- 選んだ設定: {params_text(s.get('params'))}（最終確認期間より前のデータで選択）", "",
             "| 項目 | 合否に使う | 結果 |", "|---|---|---|"]
    lines += [f"| {check_text(k, m, s)} | {'はい' if u else '参考'} | {'達成' if ok else '未達'} |"
              for u, rows in ((True, need), (False, shown)) for k, ok, m in rows]
    lines += ["", "| 検証区間 | 設定 | 取引 | 損益（円） |", "|---|---|---:|---:|"]
    lines += [f"| {f['test_start'][:10]} 〜 {f['test_end'][:10]} | {params_text(f['params'])} | {f['test_trades']} | "
              f"{f['test_return'] * float(s['deposit']):+,.0f} |" for f in s["folds"]]
    lines += ["", f"- 検証期間すべて: {yen(s['oos_net'])}、{rr(s['oos_r'])}、最大ドローダウン {yen(s['oos_max_dd_jpy'])}・"
                  f"{rr(s['oos_max_dd_r'])}、年率シャープ {s['oos_sharpe']:.2f}、1 日 {s['trades_per_day']:.2f} 回",
              "", "## 選んだ設定の全期間", *_stats_md(t, float(s["deposit"])),
              "", "| 設定 | 取引 | 損益（円） | MT5 レポート |", "|---|---:|---:|---|"]
    for p, runs in zip(s["grid"], points):
        html = "、".join(str(f) if (f := _csv(root, x["run_id"]).with_name(f"gold_{x['run_id']}.htm")).exists() else "―"
                         for x in runs)
        lines.append(f"| {params_text(p)} | {sum(x['trades'] or 0 for x in runs)} | "
                     f"{sum(float(x['net'] or 0) for x in runs):+,.0f} | {html} |")
    return "\n".join(lines) + "\n"


def _trades(root: Path, run_ids: list[str]):
    import pandas as pd

    from ..fx.gold.tester import read_trades

    parts = [read_trades(_csv(root, x)) for x in run_ids]
    parts = [p for p in parts if len(p)]
    if not parts:
        return None
    return pd.concat(parts, ignore_index=True).sort_values("close_time", kind="stable").reset_index(drop=True)


def prune(folder: Path) -> None:
    for f in folder.glob("*.*"):
        try:
            days = KEEP_TEXT_DAYS if f.suffix == ".md" else KEEP_DAYS
            if f.is_file() and time.time() - f.stat().st_mtime > days * 86400:
                f.unlink()
        except OSError:
            pass


def render(kind: str, row_id: int, root: Path) -> dict:
    """Write the chart and the details of a post: {"png": path or None, "md": path or None}."""
    root = Path(root)
    folder = _state(root) / "charts"
    folder.mkdir(parents=True, exist_ok=True)
    prune(folder)
    db = _connect(root)
    try:
        r = db.execute(f"select * from {'gate_results' if kind == 'gate' else 'tester_runs'} where id = ?",
                       (row_id,)).fetchone()
        if r is None:
            raise SystemExit(f"no {kind} row {row_id}")
        s = json.loads(r["summary_json"] or "{}") if kind == "gate" else {}
        points = gate_points(db, r) if kind == "gate" else []
    finally:
        db.close()
    if kind == "gate":
        if not s.get("folds") or not points or not points[s["chosen"]]:
            return {"png": None, "md": None}        # stopped before the walk-forward: the message says why
        t = _trades(root, [x["run_id"] for x in points[s["chosen"]]])
    else:
        t = _trades(root, [r["run_id"]])
    if t is None:
        return {"png": None, "md": None}
    stem = f"gate_{r['name']}_{r['version']}" if kind == "gate" else f"backtest_{r['name']}_{r['run_id']}"
    png, md = folder / f"{stem}.png", folder / f"{stem}.md"
    if kind == "gate":
        md.write_text(gate_details(r, s, t, points, root), encoding="utf-8")
        gate_chart(r, s, t, points, root, png)
    else:
        from ..fx.gold.settings import load_gold_settings

        try:
            deposit = float(load_gold_settings(root=root)["tester"]["deposit"])
        except Exception:                           # noqa: BLE001 - only the percentages need it
            deposit = 300_000.0
        md.write_text(test_details(r, t, deposit), encoding="utf-8")
        test_chart(r, t, root, png)
    return {"png": str(png), "md": str(md)}


def main(argv: list[str] | None = None) -> int:
    from ..data.query import research_cutoff_ms

    ap = argparse.ArgumentParser()
    ap.add_argument("kind", choices=("test", "gate"))
    ap.add_argument("id", type=int)
    ap.add_argument("--root", required=True)
    a = ap.parse_args(argv)
    if research_cutoff_ms() is not None:
        print("not in a research session: a gate chart shows the holdout", file=sys.stderr)
        return 2
    print(json.dumps(render(a.kind, a.id, Path(a.root))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
