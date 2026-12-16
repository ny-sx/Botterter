"""Daily report (日報) for the human: the agent's own write-up plus deterministic facts around it."""
from __future__ import annotations

import json
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from ..config import PROJECT_ROOT, load_settings
from ..pipeline.registry import Registry

JST = timezone(timedelta(hours=9))


def _runs(days: float = 30, log_file: str = "agent_runs.jsonl") -> list[dict]:
    p = PROJECT_ROOT / "state" / log_file
    if not p.exists():
        return []
    cutoff = time.time() - days * 86400
    out = []
    for line in p.read_text(encoding="utf-8").splitlines():
        try:
            r = json.loads(line)
        except json.JSONDecodeError:
            continue
        if r.get("started", 0) >= cutoff:
            out.append(r)
    return out


def _candidate_counts(hours: float = 24) -> list[tuple]:
    import sqlite3

    p = PROJECT_ROOT / "state" / "candidates.sqlite"
    if not p.exists():
        return []
    db = sqlite3.connect(p)
    return db.execute("select scanner, count(*), sum(status='new') from candidates where ts > ? group by 1 order by 2 desc",
                      (time.time() - hours * 3600,)).fetchall()


def _collector_line() -> str:
    p = load_settings().data_dir / "_status.json"
    if not p.exists():
        return "collector: status file missing"
    d = json.loads(p.read_text(encoding="utf-8"))
    age = time.time() - d["updated"]
    errs = sum(c.get("errors", 0) for c in d["components"].values())
    state = "停止" if d.get("stopped") else ("応答なし" if age > 300 else "稼働中")
    return f"collector: {state}（status更新 {age:.0f}秒前, 稼働 {(d['updated'] - d['started']) / 3600:.1f}h, 累計エラー {errs}）"


def daily_report_path(started: float, out_dir: Path | None = None) -> Path:
    """reports/daily/YYYY-MM-DD_HHMM.md (JST start time; several runs a day each keep their report)."""
    out_dir = out_dir or PROJECT_ROOT / "reports" / "daily"
    return out_dir / (datetime.fromtimestamp(started, tz=JST).strftime("%Y-%m-%d_%H%M") + ".md")


EQ_STATUS_JA = {"paper": "模擬口座で運用中", "live_small": "少額で本番運用中", "live": "本番運用中",
                "rejected": "不合格", "retired": "終了", "candidate": "検証待ち"}


def _jst(iso: str | None) -> str:
    if not iso:
        return "なし"
    try:
        return datetime.fromisoformat(iso).astimezone(JST).strftime("%m/%d %H:%M")
    except ValueError:
        return iso


def _warning_ja(w: str) -> str:
    """Plain Japanese for the runner's fixed warnings (equity 日報)."""
    import re

    m = re.match(r"agent exit=(\S+) subtype=(\S+) api_error=(\S+)", w)
    if m:
        why = "Claude の利用上限" if m.group(3) == "429" else "エラー"
        return f"研究エージェントが{why}で途中終了しました（終了コード {m.group(1)}）"
    if w == "agent timed out and was killed":
        return "研究エージェントが制限時間を超えたため停止しました"
    m = re.match(r"(\S+) was written but never recorded through the gate", w)
    if m:
        return f"{m.group(1)} は作成されましたが、ゲートを通していません"
    m = re.match(r"wiki page missing: (\S+)", w)
    if m:
        return f"wiki のページがありません: {m.group(1)}"
    m = re.match(r"(\S+) rejected by the independent reviewer: (.*)", w)
    if m:
        return f"{m.group(1)} は独立レビューで却下されました（{m.group(2)}）"
    if w.startswith("PROTECTED FILES CHANGED"):
        return "保護されたファイルが変更されていたため、元に戻しました（" + w.split("(", 1)[-1]
    if w.startswith("APPEND-ONLY RECORDS CHANGED"):
        return "追記専用の記録が変更されていたため、元に戻しました（" + w.split("(", 1)[-1]
    return w


def _eq_pipeline_lines() -> list[str]:
    """Equity facts for the equity 日報 (never in the HL one)."""
    from ..equity import screen
    from ..equity.gate import registry
    from ..equity.update import load_state

    by_status: dict[str, int] = {}
    for r in registry().list():
        by_status[r["status"]] = by_status.get(r["status"], 0) + 1
    con = screen.db()
    n_x = con.execute("select count(distinct name || file_hash) from screens where mode = 'explore'").fetchone()[0]
    n_c, n_p = con.execute("select count(*), coalesce(sum(passed), 0) from confirmations").fetchone()
    st = load_state(load_settings().data_dir)
    strat = "、".join(f"{EQ_STATUS_JA.get(k, k)} {v}本" for k, v in sorted(by_status.items())) or "まだありません"
    return [f"- 戦略: {strat}",
            f"- 仮説: これまでに探索 {n_x} 件、確認 {n_c} 回（合格 {n_p} 回）",
            f"- データ: 最終更新 {_jst(st.get('last_update'))}、エラー {st.get('last_error_count', 0)} 件"]


def write_daily_report(rec, out_dir: Path | None = None, domain: str = "hl") -> Path:
    path = daily_report_path(rec.started, out_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    day = datetime.fromtimestamp(rec.started, tz=JST).strftime("%Y-%m-%d %H:%M")
    eq = domain == "eq"
    title = "株（moomoo / 米国株）日報" if eq else "日報"
    lines = [f"# {title} {day}（{'実行ID' if eq else 'agent run'} `{rec.run_id}`）", ""]
    if rec.warnings:
        lines += ["## ⚠ 要確認", *[f"- {_warning_ja(w) if eq else w}" for w in rec.warnings], ""]
    summary = rec.summary.strip()
    if eq and summary and len(summary) < 200 and ("limit" in summary.lower() and "hit" in summary.lower()):
        summary = "_（Claude の利用上限に達したため、報告を書く前に終了しました）_"
    lines += ["## エージェントの報告", "", summary or "_（報告なし: 実行失敗またはタイムアウト）_", ""]

    lines += ["## 検証結果（自動集計）", ""]
    if rec.strategies and eq:
        lines += ["| 戦略 | 結果 | 詳細レポート |", "|---|---|---|"]
        lines += [f"| {s['name']} | {EQ_STATUS_JA.get(s['from'], s['from']) if s['from'] else '新規'} → "
                  f"**{EQ_STATUS_JA.get(s['to'], s['to'])}** | `{Path(str(s.get('report'))).name}` |"
                  for s in rec.strategies]
    elif rec.strategies:
        lines += ["| strategy | 遷移 | report |", "|---|---|---|"]
        lines += [f"| {s['name']} | {s['from'] or '(new)'} → **{s['to']}** | `{s.get('report')}` |" for s in rec.strategies]
    else:
        lines.append("_ゲートで検証した戦略はありません_" if eq else "_検証された戦略なし_")
    if rec.revalidation:
        lines += ["", "独立再検証: " + ", ".join(f"{r['name']}={'PASS' if r['passed'] else 'FAIL'}" for r in rec.revalidation)]
    for rv in getattr(rec, "reviews", []) or []:
        lines += ["", f"独立レビュー `{rv['name']}`: **{rv['verdict']}** — {rv.get('summary') or ''}"
                      + (f"（`{rv['file']}`）" if rv.get("file") else "")]
    lines.append("")

    if eq:
        try:
            lines += ["## 全体の状況（株）", "", *_eq_pipeline_lines(), ""]
        except Exception as e:  # noqa: BLE001 - the report must still be written
            lines += ["## 全体の状況（株）", "", f"_集計失敗: {e}_", ""]
    else:
        reg_rows = Registry().list()
        by_status: dict[str, int] = {}
        for r in reg_rows:
            by_status[r["status"]] = by_status.get(r["status"], 0) + 1
        lines += ["## パイプライン全体", "",
                  "- registry: " + (", ".join(f"{k}={v}" for k, v in sorted(by_status.items())) or "empty"),
                  f"- {_collector_line()}"]
        cc = _candidate_counts()
        if cc:
            lines.append("- 過去24hの候補: " + ", ".join(f"{s} {n}件(未処理{u})" for s, n, u in cc))
        lines.append("")

    runs = _runs(30, "eq_agent_runs.jsonl" if eq else "agent_runs.jsonl")
    cost = sum(r.get("cost_usd_equiv") or 0 for r in runs)
    tested = sum(len(r.get("strategies", [])) for r in runs)
    passed = sum(1 for r in runs for s in r.get("strategies", []) if s.get("to") == "paper")
    if eq:
        lines += ["## コスト（過去30日）", "",
                  f"- 今回: {rec.minutes:.0f}分、{rec.num_turns or 0}回のやり取り、API料金に換算して ${rec.cost_usd_equiv or 0:.2f}",
                  f"- 30日間の合計: 実行 {len(runs)} 回、ゲート検証 {tested} 本、合格 {passed} 本、API料金換算 ${cost:.2f}",
                  "- 収益とのコスト比較は、本番運用で収益が出始めてから計算します", ""]
    else:
        lines += ["## コスト効率（過去30日）", "",
                  f"- 今回: {rec.minutes:.1f}分, {rec.num_turns or 0} turns, API換算 ${rec.cost_usd_equiv or 0:.2f}",
                  f"- 30日累計: {len(runs)} runs, 検証 {tested} 本, 合格 {passed} 本, API換算 ${cost:.2f}",
                  "- PPT（収益 / LLMコスト）: live収益が発生するPhase 4以降に算出", ""]
    path.write_text("\n".join(lines), encoding="utf-8")
    return path
