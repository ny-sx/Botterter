"""Daily report (日報) for the human: the agent's own write-up plus deterministic facts around it."""
from __future__ import annotations

import json
import re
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


NOT_JUDGED_JA = "再検証がエラーで未判定（要再実行）"
EQ_STATUS_JA = {"paper": "模擬口座で運用中", "live_small": "少額で本番運用中", "live": "本番運用中",
                "rejected": "不合格", "retired": "終了", "candidate": "検証待ち"}


def _jst(iso: str | None) -> str:
    if not iso:
        return "なし"
    try:
        return datetime.fromisoformat(iso).astimezone(JST).strftime("%m/%d %H:%M")
    except ValueError:
        return iso


# the runner's fixed warnings (agent/research.py) in plain Japanese, for the equity, FX and GOLD 日報 and the GOLD posts.
# {0}, {1}: the groups. Each must stay true: a failed review is not done again, a rejected version leaves the demo
_WARNINGS_JA = (
    (r"agent exit=(\S+) subtype=\S+ api_error=429", "研究エージェントが Claude の利用上限で途中終了しました（終了コード {0}）"),
    (r"agent exit=(\S+) subtype=\S+ api_error=\S+", "研究エージェントがエラーで途中終了しました（終了コード {0}）"),
    (r"agent timed out and was killed", "研究エージェントが制限時間を超えたため停止しました"),
    (r"Claude の利用上限に達したため、この回は途中で終了しました: (?P<en>.*)。次の (\S+) 時間の定時実行は自動でスキップします",
     "Claude の利用上限に達したため、この回は途中で終わりました。次の {1} 時間の定時実行は見送ります"),
    (r"could not read \S+: .*", "研究が書いた日報のファイルを読めませんでした。日報の本文が短いか、ないことがあります"),
    (r"PROTECTED FILES CHANGED \(restored (.*), quarantined (.*)\)",
     "保護されたファイルが変更されていたため、元に戻しました（戻したもの: {0}。よけたもの: {1}）"),
    (r"APPEND-ONLY RECORDS CHANGED .*", "追記専用の記録が変更されていたため、元に戻しました"),
    (r"(\S+) passed the gate but its re-validation ended in an error twice -> not judged, run the gate again \((.*)\)",
     "{0} はゲートに合格しましたが、再検証が2回ともエラーで未判定です。ゲートの再実行が必要です（{1}）"),
    (r"(\S+) reached paper but FAILED re-validation -> rejected", "{0} はゲートに合格しましたが、再検証で不合格になりました"),
    (r"(\S+) was written but never recorded through the gate", "{0} は作成されましたが、ゲートを通していません"),
    (r"(\S+) was written but never run through `botterter fx gold test`",
     "{0} は作成されましたが、テスターで一度も試していません"),
    (r"wiki page missing: (\S+)", "wiki のページがありません: {0}"),
    (r"(\S+) rejected by the independent reviewer: (.*)", "{0} は独立レビューで却下されました（{1}）"),
    (r"(\S+)@(\S+) rejected by the independent reviewer \(removed from the forward host\): .*",
     "`{0}` v{1} は独立レビューで却下されました。デモのフォワードでは動かしません。本番の取引には影響しません"),
    (r"review of (\S+)@(\S+) failed: .*", "`{0}` v{1} の独立レビューが終わりませんでした。判定は付いていません"),
    (r"review of (\S+) failed: .*", "{0} の独立レビューが終わりませんでした。判定は付いていません"),
    (r"GOLD RECORDS WRITTEN DURING THE RESEARCH RUN REMOVED: (\S+) rows of (\S+) .*",
     "研究の間に書き込まれた GOLD の記録（{1}）{0} 行を取り消しました。アプリと Discord での答えは残っています"),
    (r"gold_answers.json is not JSON: .*",
     "コメントへの回答の一覧を読めませんでした。コメントは未回答のまま残り、次の GOLD の研究が答えます"),
    (r"research/gold_answers.json names unknown comment ids (.*)",
     "研究が、存在しないコメント（{0}）に答えました。その分は記録していません"),
    (r"TAINTED \([^)]*\): ([^\s:]+) ?([^:]*).*",
     "`{0}` {1} は無効になりました。記録のないテストが見つかったためです。フォワードのデモか本番の口座で動いていれば、そこからも"
     "外します"),
    (r"tester journal scan failed: .*", "記録のないテストがないかを調べられませんでした。PC の自動処理が、もう一度調べます"),
)
_TABLES_JA = {"gate_results": "ゲートの結果", "forward_events": "フォワードの出入り", "forward_slots": "フォワードの枠",
              "approvals": "昇格の答え"}


def in_japanese(raw: str, table: tuple, names: dict[str, str]) -> tuple[str, str] | None:
    """(the Japanese of the first pattern of `table` that fits all of `raw`, the English to show behind it: all of it,
    or the pattern's group "en"). A group is shown by its name in `names`, a Python list by its items."""
    def shown(x: str) -> str:
        if x.startswith("["):
            return "、".join(re.sub(r"""[\[\]'"]""", "", x).split(", ")) or "なし"
        return names.get(x, x)

    for pattern, text in table:
        if m := re.fullmatch(pattern, raw, flags=re.S):
            return text.format(*map(shown, m.groups())), m.groupdict().get("en", raw)
    return None


def listed(said: list[tuple[str, str]]) -> list[str]:
    """[(Japanese, the English behind it)] as the lines of a list, the English under it (human decision 2026-12-25)."""
    english = " / ".join(" ".join(en.split())[:300] for _, en in said if en)
    return [f"- {ja}" for ja, _ in said] + (["", f"詳細（英語）: {english[:1500]}"] if english else [])


def _warning_ja(w: str) -> tuple[str, str]:
    if said := in_japanese(w, _WARNINGS_JA, _TABLES_JA):
        return said
    if re.search("[ぁ-ん]", w):
        return w, ""
    return "説明を用意していない警告です。内容は英語の詳細にあります", w


def warnings_ja(warnings: list[str]) -> list[str]:
    return listed([_warning_ja(w) for w in warnings])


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


FX_STATUS_JA = {"paper": "ゲート合格（デモ口座で取引）", "live_small": "少額で本番運用中", "live": "本番運用中",
                "rejected": "不合格（取引しない）", "retired": "終了", "candidate": "検証待ち"}
# GOLD EA lane (2026-12-20): statuses derived by fx/gold/registry.py GoldRegistry.status
GOLD_STATUS_JA = {"gate queued": "ゲート待ち", "gate running": "ゲート実行中", "gate manual": "手動テスト待ち",
                  "gate returned": "ゲート前の点検で差し戻し",
                  "gate failed": "ゲート不合格", "waiting": "合格（フォワード待ち）", "forward": "フォワード中（デモ）",
                  "candidate": "本番昇格の質問中", "approved": "本番承認済み（組み込み待ち）", "live": "本番稼働中",
                  "bench": "本番の控え（デモで点検中）", "bench ready": "本番の控え（復帰の質問中）",
                  "retired": "本番から外した", "declined": "見送り",
                  "removed": "フォワード終了", "tainted": "無効（記録外のテスト実行）", "not gated": "未ゲート"}


def _gold_gate_counts(days: float) -> tuple[int, int]:
    """(gate results, passes) of the GOLD lane in the last `days` days."""
    from ..fx.gold.registry import GoldRegistry

    with GoldRegistry() as reg:
        rows = [r for r in reg.gate_results() if r["ts"] >= time.time() - days * 86400]
    return len(rows), sum(int(r["passed"]) for r in rows)


def _gold_pipeline_lines(run_id: str = "") -> list[str]:
    """GOLD EA facts for the GOLD 日報 (never in the HL, equity or FX one)."""
    from ..fx.gold.comments import open_comments
    from ..fx.gold.lineage import report_lines
    from ..fx.gold.registry import GoldRegistry
    from ..fx.gold.settings import paths as gold_paths

    by_status: dict[str, int] = {}
    with GoldRegistry() as reg:
        for r in reg.gate_calls_since(0):
            st = reg.status(r["name"], r["version"])
            by_status[st] = by_status.get(st, 0) + 1
        n_tests = len(reg.runs(kind="test"))
        manual = reg.jobs("manual")
    mods = "、".join(f"{GOLD_STATUS_JA.get(k, k)} {v}本" for k, v in sorted(by_status.items())) or "まだありません"
    out = [f"- モジュール（ゲートに送ったもの）: {mods}", f"- 探索テスト: これまでに {n_tests} 回"]
    if manual:
        out.append(f"- 手動テストの依頼中: " + "、".join(f"ジョブ {j['id']}（{j['name']}）" for j in manual))
    ws = gold_paths().worker_status
    if ws.exists():
        age = (time.time() - json.loads(ws.read_text(encoding="utf-8")).get("ts", 0)) / 60
        out.append(f"- ワーカー: 最終実行 {age:.0f} 分前")
    else:
        out.append("- ワーカー: 未起動（運用 PC の `botterter-fx-gold-worker`）")
    out.append(f"- 未回答のコメント: {len(open_comments())} 件（reports/fx_gold/comments.md）")
    return out + report_lines(run_id)


def _fx_pipeline_lines() -> list[str]:
    """FX facts for the FX 日報 (never in the HL or equity one)."""
    from ..fx.gate import registry

    by_status: dict[str, int] = {}
    reg = registry()
    try:
        for r in reg.list():
            by_status[r["status"]] = by_status.get(r["status"], 0) + 1
    finally:
        reg.db.close()
    strat = "、".join(f"{FX_STATUS_JA.get(k, k)} {v}本" for k, v in sorted(by_status.items())) or "まだありません"
    out = [f"- 戦略（FX ゲート）: {strat}"]
    fac = PROJECT_ROOT / "reports" / "fx_factors.md"
    if fac.exists():
        m = re.search(r"## Leads \((\d+)\)", fac.read_text(encoding="utf-8"))
        when = datetime.fromtimestamp(fac.stat().st_mtime, tz=JST).strftime("%m/%d %H:%M")
        out.append(f"- ルールの総当たり: リード {m.group(1) if m else '?'} 件（{when} 更新）")
    else:
        out.append("- ルールの総当たり: まだ実行されていません（`botterter fx sweep`）")
    p = PROJECT_ROOT / "state" / "fx" / "engine_status.json"
    if p.exists():
        st = json.loads(p.read_text(encoding="utf-8"))
        acct = st.get("account") or {}
        age = (time.time() * 1000 - (st.get("ts") or 0)) / 60_000
        out.append(f"- デモ口座のエンジン: 口座 {acct.get('equity') or 0:,.0f} {acct.get('currency') or ''}、"
                   f"戦略 {len(st.get('books') or {})} 本、状態の更新 {age:.0f} 分前"
                   + ("、**口座停止中**" if st.get("stopped") else ""))
    else:
        out.append("- デモ口座のエンジン: 状態ファイルなし（未起動）")
    lab = PROJECT_ROOT / "state" / "fx" / "lab" / "engine_status.json"
    if lab.exists():               # counts and alarms only: unalarmed lab results cover the FX gate's holdout
        st = json.loads(lab.read_text(encoding="utf-8"))
        acct = st.get("account") or {}
        ev_p = PROJECT_ROOT / "state" / "fx" / "lab" / "lab_eval.json"
        ev = json.loads(ev_p.read_text(encoding="utf-8")) if ev_p.exists() else {}
        out.append(f"- 実験室（デモ口座 2）: 口座 {acct.get('equity') or 0:,.0f} {acct.get('currency') or ''}、"
                   f"戦略 {len(st.get('books') or {})} 本、アラーム {ev.get('alarms', 0)} 本（reports/fx_lab.md）"
                   + ("、**口座停止中**" if st.get("stopped") else ""))
    return out


LANE_STATUS_JA = {"test failed": "不合格", "test passed": "研究期間に合格", "seal passed": "封印期間にも合格",
                   "seal failed": "封印期間で不合格"}


def _jp225_pipeline_lines() -> list[str]:
    from ..fx.jp225.registry import Jp225Registry
    from ..fx.jp225.settings import load_jp225_settings
    from ..fx.settings import load_fx_settings

    return _lane_lines(Jp225Registry, load_jp225_settings(load_fx_settings())["limits"])


def _majors_pipeline_lines() -> list[str]:
    from ..fx.majors.registry import MajorsRegistry
    from ..fx.majors.settings import load_majors_settings

    return _lane_lines(MajorsRegistry, load_majors_settings()["limits"])


def _lane_lines(registry, lim: dict) -> list[str]:
    """A research-only lane: what was tried and looked at, against its limits."""
    with registry() as reg:
        t, s, why = reg.trials(), reg.seals(), reg.stop_reason(lim)
    out = [f"- 試した案: {len(t)} 件（上限 {lim['tests']} 件）、研究期間に合格 {sum(r['passed'] for r in t)} 件",
           f"- 封印期間での確認: {len(s)} 回（上限 {lim['seals']} 回）、合格 {sum(r['passed'] for r in s)} 件"]
    return out + ([f"- **研究は止まります**: {why}"] if why else [])


def write_daily_report(rec, out_dir: Path | None = None, domain: str = "hl") -> Path:
    path = daily_report_path(rec.started, out_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    day = datetime.fromtimestamp(rec.started, tz=JST).strftime("%Y-%m-%d %H:%M")
    eq = domain == "eq"
    ja = domain != "hl"         # the equity, FX, GOLD, Nikkei and currencies 日報 are written in plain Japanese
    status_ja = {"fx": FX_STATUS_JA, "gold": GOLD_STATUS_JA, "jp225": LANE_STATUS_JA,
                 "majors": LANE_STATUS_JA}.get(domain, EQ_STATUS_JA)
    title = {"eq": "株（moomoo / 米国株）日報", "fx": "FX（MT5 / XM）日報",
             "gold": "GOLD EA（MT5 / XM KIWAMI極）日報", "jp225": "日経225 研究日報",
             "majors": "主要通貨 研究日報"}.get(domain, "日報")
    lines = [f"# {title} {day}（{'実行ID' if ja else 'agent run'} `{rec.run_id}`）", ""]
    if rec.warnings:
        lines += ["## ⚠ 要確認", *(warnings_ja(rec.warnings) if ja else [f"- {w}" for w in rec.warnings]), ""]
    summary = rec.summary.strip()
    if ja and summary and len(summary) < 200 and ("limit" in summary.lower() and "hit" in summary.lower()):
        summary = "_（Claude の利用上限に達したため、報告を書く前に終了しました）_"
    lines += ["## エージェントの報告", "", summary or "_（報告なし: 実行失敗またはタイムアウト）_", ""]

    lines += ["## 検証結果（自動集計）", ""]
    if rec.strategies and ja:
        lines += ["| 戦略 | 結果 | 詳細レポート |", "|---|---|---|"]
        lines += [f"| {s['name']} | {status_ja.get(s['from'], s['from']) if s['from'] else '新規'} → "
                  f"**{NOT_JUDGED_JA if s.get('not_judged') else status_ja.get(s['to'], s['to'])}** | "
                  + (f"`{Path(str(s['report'])).name}` |" if s.get("report") else "- |")
                  for s in rec.strategies]
    elif rec.strategies:
        lines += ["| strategy | 遷移 | report |", "|---|---|---|"]
        lines += [f"| {s['name']} | {s['from'] or '(new)'} → "
                  f"**{NOT_JUDGED_JA if s.get('not_judged') else s['to']}** | `{s.get('report')}` |" for s in rec.strategies]
    else:
        lines.append("_ゲートで検証した戦略はありません_" if ja else "_検証された戦略なし_")
    if rec.revalidation:
        lines += ["", "独立再検証: " + ", ".join(f"{r['name']}={'PASS' if r['passed'] else 'エラー（未判定）' if r.get('error') else 'FAIL'}"
                                            for r in rec.revalidation)]
    for rv in getattr(rec, "reviews", []) or []:
        lines += ["", f"独立レビュー `{rv['name']}`: **{rv['verdict']}** — {rv.get('summary') or ''}"
                      + (f"（`{rv['file']}`）" if rv.get("file") else "")]
    lines.append("")

    if ja:
        head = {"eq": "## 全体の状況（株）", "gold": "## 全体の状況（GOLD EA）", "jp225": "## 全体の状況（日経225）",
                "majors": "## 全体の状況（主要通貨）"}.get(domain, "## 全体の状況（FX）")
        fn = {"eq": _eq_pipeline_lines, "gold": lambda: _gold_pipeline_lines(rec.run_id),
              "jp225": _jp225_pipeline_lines, "majors": _majors_pipeline_lines}.get(domain, _fx_pipeline_lines)
        try:
            lines += [head, "", *fn(), ""]
        except Exception as e:  # noqa: BLE001 - the report must still be written
            lines += [head, "", f"_集計失敗: {e}_", ""]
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

    runs = _runs(30, {"eq": "eq_agent_runs.jsonl", "fx": "fx_agent_runs.jsonl",
                      "gold": "gold_agent_runs.jsonl", "jp225": "jp225_agent_runs.jsonl",
                      "majors": "majors_agent_runs.jsonl"}.get(domain, "agent_runs.jsonl"))
    cost = sum(r.get("cost_usd_equiv") or 0 for r in runs)
    tested = sum(len(r.get("strategies", [])) for r in runs)
    passed = sum(1 for r in runs for s in r.get("strategies", []) if s.get("to") == "paper")
    if domain == "gold":       # the worker gates after the run, whose record only says "gate queued" (2026-12-23)
        try:
            tested, passed = _gold_gate_counts(30)
        except Exception:  # noqa: BLE001 - the report must still be written
            tested = passed = "?"
    if domain in ("jp225", "majors"):  # no gate: what counts is the research bars
        passed = sum(1 for r in runs for s in r.get("strategies", []) if s.get("to") != "test failed")
    if ja:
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
