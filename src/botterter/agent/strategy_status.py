"""Strategy status report (human request 2026-12-16): after every research run, one Japanese message per domain
listing every strategy and hypothesis that is not finally dropped, posted to that domain's `strategy` Discord channel.

Built here, in the research-run wrapper (normal user, the same account that already runs screens), because the HL
part reads the confirmation queue, which loads hypothesis files: the ops service (SYSTEM) never imports agent code,
it only posts the text file this writes (reports/strategy_status/<domain>_<YYYY-MM-DD_HHMM>.md).

"Not finally dropped": registry paper / live_small / live, human paper-only exceptions, event and fast-lane bots,
queue entries that are eligible, gate-direct (not gated yet) or held, and the forward watch list. Rejected
strategies and blocked hypotheses are left out; hypotheses that are simply below the queue rule are counted.
"""
from __future__ import annotations

import json
import math
import re
import sqlite3
from datetime import datetime
from pathlib import Path

from ..config import PROJECT_ROOT, Settings, load_settings
from .report import JST

LIVE_LABEL = {"live_small": "パイロット（少額の実弾）", "live": "本番サイズ"}


def status_path(started: float, domain: str, root: Path = PROJECT_ROOT) -> Path:
    stamp = datetime.fromtimestamp(started, tz=JST).strftime("%Y-%m-%d_%H%M")
    return root / "reports" / "strategy_status" / f"{domain}_{stamp}.md"


def _json(p: Path) -> dict:
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def _pct(x) -> str:
    return "-" if x is None or (isinstance(x, float) and math.isnan(x)) else f"{float(x):+.1%}"


SIDE = {"follow": "順張り", "fade": "逆張り"}


def _horizon(minutes: int) -> str:
    m = int(minutes)
    return f"{m // 1440}日" if m % 1440 == 0 else f"{m // 60}時間" if m % 60 == 0 else f"{m}分"


# ---- HL ---------------------------------------------------------------------------------------------------------
def _hl_registry(root: Path) -> list[dict]:
    from ..pipeline.registry import Registry

    return Registry(root / "state" / "registry.sqlite").list() if (root / "state" / "registry.sqlite").exists() else []


def hl_lines(root: Path = PROJECT_ROOT, s: Settings | None = None, queue_items: list | None = None) -> list[str]:
    s = s or load_settings(root)
    rows = _hl_registry(root)
    paper = {p["strategy"]: p for p in (_json(root / "state" / "paper_summary.json").get("strategies") or [])}
    pinned = (s.get("paper.human_paper_only", {}) or {})

    out = ["**■ 実弾で運用中**"]
    live = [r for r in rows if r["status"] in LIVE_LABEL]
    out += [f"- `{r['name']}`：{LIVE_LABEL[r['status']]}" for r in live] or ["- なし"]

    out += ["", "**■ ペーパー運用中（計算だけ）**"]
    pp = []
    for r in rows:
        if r["status"] == "paper":
            p = paper.get(r["name"], {})
            pp.append(f"- `{r['name']}`：ゲート合格。損益 {_pct(p.get('return'))}、最大下落 {_pct(p.get('max_drawdown'))}、"
                      f"{p.get('days', 0):.0f}日・リバランス {p.get('rebalances', 0)}回")
    for name, cfg in pinned.items():
        cfg = cfg if isinstance(cfg, dict) else {}
        p = paper.get(name, {})
        stop = cfg.get("stop_drawdown")
        pp.append(f"- `{name}`：人間の特例（ゲート不合格のままペーパーのみ）。損益 {_pct(p.get('return'))}、"
                  f"最大下落 {_pct(p.get('max_drawdown'))}" + (f"（−{float(stop):.1%} で停止）" if stop else "")
                  + f"、{p.get('days', 0):.0f}日" + (f"。再ゲート {cfg['regate_on']}" if cfg.get("regate_on") else ""))
    out += pp or ["- なし"]

    ev = (_json(root / "state" / "event_paper_summary.json").get("bots") or {})
    out += ["", "**■ イベントbot（ペーパー、コストの実測）**"]
    eb = []
    for name, b in ev.items():
        led = "台帳で昇格済み" if b.get("ledger") == "promoted" else "台帳で未昇格"
        cr = f"、コスト比 {b['cost_ratio']:.2f}" if b.get("cost_ratio") is not None else ""
        eb.append(f"- `{name}`：完了 {b.get('closed', 0)}件{cr}、{led}、本番の条件 "
                  f"{'達成' if b.get('live_ready') else '未達'}")
    out += eb or ["- なし"]

    fl = _json(root / "state" / "fast_lane_summary.json")
    if fl.get("bots"):
        out += ["", f"**■ 先行レーン（少額の実弾、損失枠の残り ${float(fl.get('budget_left_usd', 0)):.2f}）**"]
        for name, b in fl["bots"].items():
            out.append(f"- `{name}`：{'承認済み' if b.get('approved') else '承認待ち'}。完了 {b.get('closed', 0)}件・"
                       f"保有中 {b.get('open', 0)}件")

    out += ["", "**■ 仮説（確認・ゲート待ち、保留）**"]
    try:
        if queue_items is None:
            from ..discovery.queue import build_queue

            queue_items = build_queue(root, s=s)
    except Exception as e:
        queue_items = None
        out.append(f"- （確認キューを読めませんでした：{type(e).__name__}）")
    if queue_items is not None:
        label = {"eligible": "確認できる", "gate-direct": "ゲート直行（戦略化待ち）", "held": "保留",
                 "held (expired)": "保留の期限切れ（人間の判断待ち）"}
        hq = [i for i in queue_items if i.status in label]
        for i in hq:
            m = re.search(r"until (\d{4}-\d{2}-\d{2})", " ".join(i.reasons))
            why = f"、期限 {m.group(1)}" if i.status.startswith("held") and m else ""
            hs = f"{_horizon(i.horizon)} {SIDE.get(i.side, i.side)}" if i.horizon else "-"
            out.append(f"- `{i.name}`：{label[i.status]}（{hs}、探索 e {i.e:.3g}{why}）")
        if not hq:
            out.append("- なし")
        rest: dict[str, int] = {}
        for i in queue_items:
            if i.status in ("ineligible", "not explored", "not pre-registered"):
                rest[i.status] = rest.get(i.status, 0) + 1
        if rest:
            names = {"ineligible": "基準未達", "not explored": "未探索", "not pre-registered": "事前登録なし"}
            out.append("- そのほか（棄却ではないが確認の対象外）：" +
                       "、".join(f"{names[k]} {v}件" for k, v in rest.items()))

    watch = s.get("discovery.watch", {}) or {}
    leads = _json(root / "state" / "discovery" / "leads.json")
    promoted = leads.get("promoted") if isinstance(leads.get("promoted"), list) else []
    out += ["", "**■ 前向き記録で追跡中（HLの実データ）**",
            "- 監視リスト：" + ("、".join(f"`{k}`（{_horizon(v)}）" for k, v in watch.items()) if watch else "なし"),
            f"- 台帳で昇格したリード：{len(promoted)}件"]
    return out


# ---- equity -----------------------------------------------------------------------------------------------------
def _eq_paper(root: Path) -> dict[str, dict]:
    p = root / "state" / "eq_paper.sqlite"
    if not p.exists():
        return {}
    con = sqlite3.connect(f"file:{p.as_posix()}?mode=ro", uri=True, timeout=30)
    try:
        out: dict[str, dict] = {}
        for strat, ret in con.execute("select strategy, ret from days order by strategy, day"):
            d = out.setdefault(strat, {"days": 0, "growth": 1.0})
            d["days"] += 1
            d["growth"] *= 1.0 + float(ret or 0.0)
        return out
    except sqlite3.OperationalError:
        return {}
    finally:
        con.close()


def eq_lines(root: Path = PROJECT_ROOT) -> list[str]:
    from ..equity.gate import registry
    from ..equity.settings import load_moomoo_settings

    rows = registry().list()
    paper = _eq_paper(root)

    def perf(name: str) -> str:
        p = paper.get(name)
        return f"損益 {p['growth'] - 1:+.1%}、{p['days']}営業日" if p else "まだ取引日なし"

    out = ["**■ 実弾で運用中**"]
    out += [f"- `{r['name']}`：{LIVE_LABEL[r['status']]}。{perf(r['name'])}"
            for r in rows if r["status"] in LIVE_LABEL] or ["- なし"]
    out += ["", "**■ ペーパー運用中（moomoo の SIMULATE 口座）**"]
    gated = [r for r in rows if r["status"] == "paper" and r["family"] != "eq_lead"]
    out += [f"- `{r['name']}`：ゲート合格。{perf(r['name'])}" for r in gated] or ["- なし"]
    out += ["", "**■ 短期リード（前向き監視の警報から自動作成、ゲートなし）**"]
    leads = [r for r in rows if r["status"] == "paper" and r["family"] == "eq_lead"]
    out += [f"- `{r['name']}`：{perf(r['name'])}" for r in leads] or ["- なし"]

    out += ["", "**■ 仮説（最新の版）**"]
    from ..equity import screen

    con = screen.db(root)
    rcfg = load_moomoo_settings(root).get("research") or {}
    min_t = float(rcfg.get("min_explore_t", 2.0))
    latest: dict[str, tuple[str, dict]] = {}
    for name, fh, res in con.execute("select name, file_hash, result_json from screens where mode = 'explore' "
                                     "order by id"):
        latest[name] = (fh, json.loads(res or "{}"))
    conf = {(n, f): (p, e) for n, f, p, e in con.execute("select name, file_hash, passed, e from confirmations")}
    names = {r["name"] for r in rows}
    gd, gt = screen.gate_direct(rcfg), screen.gated(root)
    hyp_lines, below, failed = [], 0, 0
    for name in sorted(set(gd) | set(gt)):                # routed to the gate: never confirmed (2026-12-20)
        if name in gt:
            hyp_lines.append(f"- `{name}`：ゲート直行、戦略 `{gt[name]}` をゲートにかけ済み")
            continue
        fh, res = latest.get(name, (None, {}))
        cf = res.get("confirm") or {}
        st = ((res.get("horizons") or {}).get(str(cf.get("horizon_days"))) or {}).get(cf.get("side")) or {}
        if not res:
            hyp_lines.append(f"- `{name}`：ゲート直行（人間の判断）、まだ探索していない")
        elif st.get("batches") and st.get("net_bps", 0) > 0 and st.get("t", 0) >= min_t:
            hyp_lines.append(f"- `{name}`：ゲート直行（人間の判断）、戦略化待ち（探索 net {st['net_bps']:+.1f} bps、"
                             f"t {st['t']:.2f}）")
        else:
            hyp_lines.append(f"- `{name}`：ゲート直行（人間の判断）、探索が基準未達のため戦略化しない")
    for name, (fh, res) in sorted(latest.items()):
        if name in gd or name in gt:
            continue
        c = conf.get((name, fh))
        cf = res.get("confirm") or {}
        st = ((res.get("horizons") or {}).get(str(cf.get("horizon_days"))) or {}).get(cf.get("side")) or {}
        if c is not None:
            if c[0] and name not in names:
                hyp_lines.append(f"- `{name}`：確認に合格（e {c[1]:.1f}）、戦略化待ち")
            elif not c[0]:
                failed += 1
            continue
        if st.get("batches") and st.get("net_bps", 0) > 0 and st.get("t", 0) >= min_t:
            hyp_lines.append(f"- `{name}`：確認できる（{cf.get('horizon_days')}日 {SIDE.get(cf.get('side'), cf.get('side'))}、探索 net "
                             f"{st['net_bps']:+.1f} bps、t {st['t']:.2f}）")
        else:
            below += 1
    out += hyp_lines or ["- 確認できる・戦略化待ちの仮説はなし"]
    if below or failed:
        out.append(f"- そのほか：探索の基準未達 {below}件、確認で不合格 {failed}件（新しい版なら再挑戦できる）")

    fw = _json(root / "state" / "eq_forward.json")
    out += ["", "**■ 前向き監視**",
            f"- 監視中のテスト {len(fw.get('tests') or {})}件、最終実行 {fw.get('last_run', 'なし')}"]
    return out


# ---- FX (MT5 / XM) ----------------------------------------------------------------------------------------------
def fx_lines(root: Path = PROJECT_ROOT) -> list[str]:
    """The engine's books (every strategies/fx file trades on the DEMO account) and the FX gate's verdicts."""
    st = _json(root / "state" / "fx" / "engine_status.json")
    books = st.get("books") or {}
    acct = st.get("account") or {}
    regp = root / "state" / "fx_registry.sqlite"
    gate: dict[str, str] = {}
    if regp.exists():
        con = sqlite3.connect(f"file:{regp.as_posix()}?mode=ro", uri=True, timeout=30)
        try:
            gate = {n: s for n, s in con.execute("select name, status from strategies")}
        except sqlite3.OperationalError:
            gate = {}
        finally:
            con.close()
    label = {"paper": "ゲート合格", "rejected": "ゲート不合格", "live_small": "実弾（少額）", "live": "実弾",
             "retired": "終了"}
    out = ["**■ 実弾で運用中**", "- なし（実口座は段階4: まだ作っていません）", "",
           "**■ デモ口座のエンジン（本番想定: ゲート合格版と配線確認用）**"]
    if not st:
        out.append("- エンジンの状態ファイルなし（`botterter fx engine` が未起動）")
    else:
        start = st.get("start_equity") or 0
        eq = acct.get("equity") or 0
        out.append(f"- 口座 {eq:,.0f} {acct.get('currency') or ''}（開始比 {(eq / start - 1) if start else 0:+.1%}）"
                   + ("、**口座停止中**" if st.get("stopped") else "")
                   + f"、経済指標カレンダー {(st.get('calendar') or {}).get('state', '?')}")
        state = {"active": "取引中", "disabled": "停止（損失上限かエラー）", "rejected": "取引しない（ゲート不合格）"}
        for n, b in sorted(books.items()):
            how = "ゲート合格の Sharpe" if b.get("validated") else "未検証（試験用の Sharpe）"
            out.append(f"- `{n}` [{b.get('tf')}]：{state.get(b.get('status'), b.get('status'))}、{how} "
                       f"{b.get('sharpe_used', 0):.2f}、帰属損益 {b.get('cum_pnl') or 0:,.0f}、"
                       f"ゲート {label.get(gate.get(n), '未実施')}")
    out += fx_lab_lines(root)
    fac = root / "reports" / "fx_factors.md"
    if fac.exists():
        m = re.search(r"## Leads \((\d+)\)", fac.read_text(encoding="utf-8"))
        out += ["", "**■ ルールの総当たり（reports/fx_factors.md）**",
                f"- リード {m.group(1) if m else '?'} 件（候補であって証拠ではない。戦略にしてゲートで判定）"]
    return out


def fx_lab_lines(root: Path = PROJECT_ROOT) -> list[str]:
    """The demo lab (fx/lab.py): its account, counts and alarms only. These lines reach the research agent's
    reports/ too, so the forward results of unalarmed strategies stay out (they cover the FX gate's holdout)."""
    st = _json(root / "state" / "fx" / "lab" / "engine_status.json")
    ev = _json(root / "state" / "fx" / "lab" / "lab_eval.json")
    if not st and not ev:
        return []
    out = ["", "**■ 実験室（デモ口座 2: 未検証・ゲート不合格・試作・総当たりの上位ルール）**"]
    if st:
        acct = st.get("account") or {}
        start = st.get("start_equity") or 0
        eq = acct.get("equity") or 0
        books = st.get("books") or {}
        active = sum(1 for b in books.values() if b.get("status") == "active")
        out.append(f"- 口座 {eq:,.0f} {acct.get('currency') or ''}（開始比 {(eq / start - 1) if start else 0:+.1%}）"
                   + ("、**口座停止中**" if st.get("stopped") else "")
                   + f"、取引中 {active} 本 / 読み込み {len(books)} 本（各戦略 {st.get('strategy_leverage') or '?'} 倍の"
                   "固定サイズ）")
    if ev:
        out.append(f"- これまでに試した版 {ev.get('versions', 0)} 本、結果あり {ev.get('tested', 0)} 本、"
                   f"アラーム {ev.get('alarms', 0)} 本（e ≥ {(ev.get('rules') or {}).get('eval_e_alarm', '?')}）")
        for r in [r for r in ev.get("rows") or [] if r.get("alarm")]:
            out.append(f"  - `{r['name']}` [{r.get('tf')}] e {r['e']:.1f}、{r['days']} 日、{r['trades']} 取引、"
                       f"累積 {r['cum_ret']:+.1%}、e-BH {'通過' if r.get('survives_bh') else '未通過'}")
        out.append("- アラームの出ていない戦略の成績は載せません（ゲートの holdout 期間と重なるため。"
                   "人間は `botterter fx lab` で全件を見られます）")
    return out


# ---- GOLD EA lane (2026-12-20) ------------------------------------------------------------------------------------
def gold_lines(root: Path = PROJECT_ROOT) -> list[str]:
    """Every GOLD module version sent to the gate, by its derived status; the forward host; open comments."""
    from ..fx.gold.comments import open_comments
    from ..fx.gold.registry import GoldRegistry
    from .report import GOLD_STATUS_JA

    out = ["**■ ゲートに送ったモジュール**"]
    fw = _json(root / "state" / "fx" / "gold" / "forward_state.json")
    rows = {(r["name"], r["version"]): r for r in fw.get("rows") or []}
    hidden = 0
    with GoldRegistry(root=root) as reg:
        calls = reg.gate_calls_since(0)
        for c in calls:
            st = reg.status(c["name"], c["version"])
            if st in ("gate failed", "gate returned", "removed", "declined", "tainted"):
                hidden += 1
                continue
            line = f"- `{c['name']}` v{c['version']}：{GOLD_STATUS_JA.get(st, st)}"
            r = rows.get((c["name"], c["version"]))
            if r:
                line += f"（フォワード {r['days']} 営業日、決済 {r['closes']} 回、e {r['e_edge']:.1f}）"
            out.append(line)
        jobs = reg.jobs("manual")
    if len(out) == 1:
        out.append("- なし")
    if hidden:
        out.append(f"- そのほか：不合格・終了・見送り・無効 {hidden} 本")
    if jobs:
        out += ["", "**■ 手動テストの依頼**"] + [f"- ジョブ {j['id']}：`{j['name']}` v{j['version']}（`botterter fx gold "
                                               f"import {j['id']}` で取り込み）" for j in jobs]
    host = _json(root / "state" / "fx" / "gold" / "host_fwd.json")
    out += ["", "**■ フォワード用ホスト EA（KIWAMI デモ）**",
            f"- ビルド {host.get('build_id', 'まだありません')}、モジュール {len(host.get('modules') or [])} 本"]
    try:
        n = len(open_comments(root))
    except Exception:  # noqa: BLE001
        n = 0
    out += ["", f"**■ コメント**", f"- 未回答 {n} 件"]
    return out


def jp225_lines(root: Path = PROJECT_ROOT) -> list[str]:
    from ..fx.jp225.registry import Jp225Registry

    return _lane_lines(Jp225Registry, root)


def majors_lines(root: Path = PROJECT_ROOT) -> list[str]:
    from ..fx.majors.registry import MajorsRegistry

    return _lane_lines(MajorsRegistry, root)


def _lane_lines(registry, root: Path) -> list[str]:
    """The ideas that passed the research bars; a research-only lane has nothing that trades."""
    with registry(root) as reg:
        good, sealed = [r for r in reg.trials() if r["passed"]], {r["version"]: r["passed"] for r in reg.seals()}
    words = {None: "封印期間での確認はまだ", 1: "封印期間にも合格", 0: "封印期間で不合格"}
    return ["**■ 研究期間に合格した案**"] + ([f"- `{r['name']}`：{words[sealed.get(r['version'])]}" for r in good] or ["- なし"])


# ---- entry point --------------------------------------------------------------------------------------------------
TITLES = {"hl": "HL（暗号資産）", "eq": "株（moomoo・米国株）", "fx": "FX（MT5・XM）", "gold": "GOLD EA（MT5・XM KIWAMI極）",
          "jp225": "日経225（研究だけ）", "majors": "主要通貨（研究だけ）"}


def build(domain: str, root: Path = PROJECT_ROOT, now: float | None = None) -> str:
    when = datetime.fromtimestamp(now, tz=JST) if now else datetime.now(JST)
    title = TITLES[domain]
    body = {"hl": hl_lines, "eq": eq_lines, "fx": fx_lines, "gold": gold_lines, "jp225": jp225_lines,
            "majors": majors_lines}[domain](root)
    return "\n".join([f"📋 **戦略の現状：{title}**（{when:%m/%d %H:%M}）", "", *body]) + "\n"


def write(domain: str, started: float, root: Path = PROJECT_ROOT) -> Path:
    p = status_path(started, domain, root)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(build(domain, root), encoding="utf-8")
    return p
