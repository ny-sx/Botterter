"""A made-up GOLD lane for the GOLD app (ops/gold_app/): a module in every stage, its gate, tests, demo and live trades,
日報, comments, questions and posts. The tests read it, and the screens can be looked at without anything real:

    PYTHONPATH=src python tests/gold_app_sample.py <port> [now]

serves the app on it at http://127.0.0.1:<port> until it is stopped; a device registers with the code 1234 5678, once:
the port's devices are kept in tmp/ (now: its days end today, not on 2026-12-16). No figure in here is real."""
from __future__ import annotations

import asyncio
import hashlib
import json
import re
import shutil
import sys
import tempfile
import threading
import time
from collections.abc import Callable
from contextlib import suppress
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import numpy as np
import pandas as pd

from botterter.agent.report import daily_report_path, warnings_ja
from botterter.config import PROJECT_ROOT
from botterter.fsutil import replace_atomic
from botterter.fx.gold import comments
from botterter.fx.gold import control as C
from botterter.fx.gold import forward as F
from botterter.fx.gold import gate as G
from botterter.fx.gold import live as L
from botterter.fx.gold import old_years
from botterter.fx.gold.mql import load_module, pin_module
from botterter.fx.gold.registry import GoldRegistry
from botterter.fx.gold.tester import TRADE_COLS, RunResult, trade_stats, weekdays
from botterter.ops import gold_live_report as LR
from botterter.ops.gold_app import lanes
from gold_helpers import gold_cfg, make_root, synthetic_trades, write_module

NOW = datetime(2026, 12, 16, 13, 50, tzinfo=timezone.utc).timestamp()       # a Wednesday, 22:50 in Japan
DAY = 86400
WINDOW = (date(2025, 9, 1), date(2026, 12, 1))
START = 300_000.0
GOLD = {"symbol": "GOLD#", "server_time": "eet", "holdout_days": 90,
        "tester": {"deposit": 300000, "fixed_lots": 0.01},
        "gate": {"required": ["history", "log_matches_tester", "recent_windows", "recent_costs_stressed", "holdout"],
                 "min_trades_oos": 200},
        "forward": {"start_balance": 3000000, "max_modules": 30}}

# name: (stage, edge in R, trades a day, days since the gate, what it does)
MODULES = {
    "gold_sample_trend": ("live", 0.28, 2, 60, "M15：数日の勢いが続く方向へ、押し目で入る（夜またぎあり）"),
    "gold_sample_level": ("live", 0.24, 2, 55, "M5：出来高を伴う節目抜けに乗る。目標の 75% まで進んで戻ったら建値付近で決済する"),
    "gold_sample_pool": ("candidate", 0.30, 1, 32, "M15：前日や前週の高値・安値を抜けた方向へ乗る"),
    "gold_sample_round": ("forward", 0.25, 1, 12, "M5：アジア時間に 50 ドル刻みの価格を抜けたら、抜けた方向へ入る"),
    "gold_sample_sar": ("forward", 0.12, 1, 9, "M15：出来高を伴ってパラボリック SAR が反転したら、H4 の流れの方向に入る"),
    "gold_sample_fade": ("forward", 0.02, 1, 20, "M5：値動きが小さいときだけ、ボリンジャーバンドの外への行き過ぎに逆張りする"),
    "gold_sample_next": ("queued", 0.0, 1, 0, "M15：ロンドンの朝に、アジア時間に動いた方向へ入る（1 日 1 回）"),
    "gold_sample_orb": ("failed", -0.08, 1, 6, "M5：米国の取引開始から 30 分の値幅を抜けた方向へ入る"),
    "gold_sample_old": ("removed", 0.15, 1, 45, "M15：移動平均から大きく離れたら、戻る方向へ入る"),
}
IDEA = "gold_sample_idea"
IDEA_JA = "M5：東京の仲値の前後だけ、直前の動きに逆らって入る"
# name: (why, entry, exit, weak): the pages of the others have the first one's words
DETAILS = {
    "gold_sample_trend": (
        "GOLD は、大口の買い手が注文を何日にも分けて出すため、数日単位の流れが続きます。その流れに、途中の押し目で乗ります。",
        "次の両方がそろったら買います。売りはこの逆です。\n\n1. 終値が、20 日平均から標準偏差 1 つ分より上にある\n"
        "2. M15 の足が `slow` 本の移動平均まで下げてから、その上で引ける",
        "損切りは H1 の ATR（平均の値幅）の 0.75 倍、利確は 4 倍。平日の夜をまたいで、最長 1 日持ちます。`be` が 75 なら、目標まで 75% 進んで"
        "戻ったときに、入った価格の近くで決済します。",
        "利益の大半は買いから出ていて、勝つのは 3 回に 1 回ほどです。`gold_sample_pool` と同じ向きで重なることがあります。"),
    "gold_sample_level": (
        "切りのよい価格や直近の高値・安値の先には、損切りの注文がたまっています。出来高を伴ってそこを抜けると、値が伸びやすくなります。",
        "M5 の足の出来高が直近 1 日の中央値の 1.5 倍を超え、節目を抜けて引け、H4 の流れも同じ方向なら、その方向へ入ります。",
        "損切りは M5 の ATR（平均の値幅）の 1.5 倍、利確は 2 倍。最長 2 時間です。目標まで `be` % 進んで戻ったら、入った価格の近くで決済します。",
        "普通の出来高での節目抜けは、あまり利益になりません。"),
    IDEA: ("東京の仲値の前後は、実需の注文で一時的に動きが行き過ぎることがあります。その戻りを取ります。",
           "日本時間の 9:55 の直前 15 分の動きが ATR の 1 倍を超えたら、逆の方向へ入ります。",
           "損切りは ATR の 1 倍、最長 `hold` 分で決済します。", ""),
}
REPORT = """# GOLD EA の日報（{day}、gold-{run}）

## コメントへの回答
{answer}

## 今日の流れ
- **前回送ったゲート（本番前の最終検定）の結果が 1 本届きました。** `gold_sample_orb` は**不合格**です。直近 2 期間が、どちらもマイナスでした。
- **調べたアイデアは {n} 案**です。ブレイク、時間帯ごとの勢い、レンジの逆張りを測りました。
  - `gold_sample_idea` を実ティックで 2 回テストしました。どちらもプラスですが、取引が少なすぎます。
- **新しいモジュールは {gates} 本**です。

## 有望なアイデア
数字は Python の計算で、コスト込みです。

| 案 | 2015〜2020 年 | 2024 年から | 直近 180 日 | 見送った理由 |
|---|---:|---:|---:|---|
| 2 回目の合図に乗る | +113R / 1,098 回 | +98R / 547 回 | +28R / 85 回 | 今の戦略と同じ賭け |
| 流れがないときだけの逆張り | +6R / 829 回 | +18R / 455 回 | +20R / 99 回 | 設定を少し変えると利益が消える |

## 学び
1. **数日の流れに乗る戦略は、もう十分そろっています。**
2. 逆張りは、場面を選ばないと負けます。`python research/sample.py --from 2024` で再現できます。

## 次の候補
1. 金曜の強制決済が近い入りを取らない形。
2. 十分に伸びた後だけ損切りを動かす形。

## 懸念
新しい懸念はありません。
"""


def _runs(root: Path, run_id: str, t: pd.DataFrame) -> None:
    d = root / "state" / "fx" / "gold" / "runs" / run_id
    d.mkdir(parents=True)
    _csv(d / f"{run_id}.csv", t)


def _csv(p: Path, t: pd.DataFrame) -> None:
    t = t.copy()
    for c in ("signal_time", "open_time", "close_time"):
        t[c] = pd.to_datetime(t[c]).dt.strftime("%Y.%m.%d %H:%M:%S")
    p.parent.mkdir(parents=True, exist_ok=True)
    t.to_csv(p, index=False)


def _record(reg: GoldRegistry, root: Path, run_id: str, kind: str, name: str, version: str, t: pd.DataFrame,
            params: dict, job_id: int | None = None, research: str | None = None, window: tuple = WINDOW,
            status: str = "done", message: str = "") -> None:
    done = status == "done"
    if done:
        _runs(root, run_id, t)
    st = trade_stats(t, START) if done else {}
    reg.record_run({"run_id": run_id, "kind": kind, "name": name, "version": version, "params_json": params,
                    "from_date": str(window[0]), "to_date": str(window[1]), "job_id": job_id, "research_run": research,
                    "started": time.time() - 300, "finished": time.time(), "status": status,
                    "trades": len(t) if done else None, "net": float(t["net"].sum()) if done else None,
                    "net_r": float(t["r"].sum()) if done else None, "quality": 0.98 if done else None,
                    "result_json": {"symbol": "GOLD#", "message": message,
                                    "stats": {k: st.get(k) for k in ("win_rate", "pf", "max_dd")}}})


def _gate(reg: GoldRegistry, root: Path, g: dict, name: str, version: str, edge: float, per_day: int,
          seed: int, late: float) -> dict:
    grid, results = [{"be": 0.0, "slow": 50.0}, {"be": 75.0, "slow": 50.0}], []
    job = reg.request_gate(name, version, "gold_trend", len(grid), None)
    for i, p in enumerate(grid):
        t = synthetic_trades(*WINDOW, edge - 0.03 * i, per_day, seed=seed + i, sd=1.2, late_edge=late,
                             late_from=date(2026, 7, 1), spread_cost=40.0, risk=2500.0)
        _record(reg, root, f"g{seed}-{i}", "gate", name, version, t, p, job)
        results.append(RunResult(None, "done", trades=t, quality=0.98))
    ok, checks, s = G.evaluate(results, grid, g, 40, *WINDOW)
    reg.record_gate_result(job, name, version, "gold_trend", ok, json.loads(json.dumps(checks, default=str)),
                           json.loads(json.dumps(s, default=float)), "")
    reg.update_job(job, "done")
    return s


def fills(name: str, version: str, magic: int, build: str, days: list[date], per_day: float, edge: float, risk: float,
          lots: float, seed: int) -> list[dict]:
    """Closed trades as a host EA logs them (server clock)."""
    rng, rows, price = np.random.default_rng(seed), [], 4210.0
    for d in days:
        for _ in range(int(rng.poisson(per_day))):
            t = pd.Timestamp(d) + pd.Timedelta(minutes=int(rng.integers(3 * 60, 15 * 60)))
            hold, buy = int(rng.integers(8, 190)), bool(rng.random() < 0.6)
            r = float(np.clip(rng.normal(edge, 1.0), -1.1, 2.6))
            price += float(rng.normal(0, 9))
            move = r * risk / (lots * 100 * 155) * (1 if buy else -1)
            why = "tp" if r > 1 else "sl" if r < -0.8 else str(rng.choice(["manage", "time", "news"]))
            rows.append({"run_id": build, "module": name, "version": version, "magic": magic,
                         "position_id": seed * 10000 + len(rows), "side": "buy" if buy else "sell", "lots": lots,
                         "conviction": 1.0, "signal_time": t, "signal_bid": price, "signal_ask": price + 0.3,
                         "open_time": t, "open_price": price + 0.3, "sl": price - 7, "tp": price + 14, "sl_dist": 7.0,
                         "risk_money": risk, "spread_cost": 40.0, "close_time": t + pd.Timedelta(minutes=hold),
                         "close_price": price + 0.3 + move, "close_reason": why, "profit": round(r * risk),
                         "commission": 0.0, "swap": 0.0, "net": round(r * risk), "r": round(r, 4),
                         "hold_min": float(hold)})
    return rows


def write_status(g: dict, now_s: float, balance: float, week: float, month: float, positions: list[tuple] = (),
                 **over: object) -> None:
    """The live EA's status file."""
    srv = C.server_now(g, now_s)
    pos = ";".join(":".join(map(str, (*p, srv - 2400))) for p in positions)     # magic, side, lots, price, sl, tp, JPY
    floating = sum(p[-1] for p in positions)
    s = {"kind": "live", "build": "live-sample", "ts_utc": int(now_s - 8), "server_time": srv - 8,
         "login": "123456", "trade_mode": "real", "currency": "JPY", "connected": "1",
         "terminal_trade_allowed": "1", "ea_trade_allowed": "1",
         "modules": "2", "positions": len(positions), "pos": pos, "other_positions": "0", "balance": balance,
         "equity": balance + floating, "start_balance": START, "peak": max(START, balance + 2100),
         "day_start_equity": balance - 900, "day_start_balance": balance - 900,
          "week_net": week, "month_net": month, "killed": "0", "halt": "",
         "news_ok": "1", "price_ok": "1", "control": C.read_control(g)["id"],
         "trial": "78002:12:2310.00:30000.00:trial", **over, "end": "1"}
    p = L.host_dir(g) / "status_123456.txt"
    p.parent.mkdir(parents=True, exist_ok=True)
    f = p.with_suffix(".tmp")
    f.write_text("".join(f"{k}={v}\n" for k, v in s.items()), encoding="utf-8")
    replace_atomic(f, p)                                    # the app may be reading it


class ActingEa(threading.Thread):
    """What the live host does with an operation (Framework.mqh), looking every `every` seconds: stop file, halts and
    control file -> positions -> status file. With it, every button works without MT5."""

    def __init__(self, w: SimpleNamespace, every: float = 0.01):
        super().__init__(daemon=True)
        assert L.common_files(w.g).is_relative_to(w.root.parent)        # never the files of a real EA
        self.w, self.every, self.stop, self.positions = w, every, threading.Event(), list(w.positions)

    def look(self) -> None:
        g = self.w.g
        ctl = C.read_control(g)
        killed = (L.live_kill_path(g).exists() or (L.common_files(g) / C.KILL_ALL_FILE).exists() or bool(L.halts(g)))
        window = bool(C.running(ctl, C.server_now(g)))
        gone = {int(x["magic"]) for x in ctl["stops"]}
        self.positions = [p for p in self.positions if not (killed or window or p[0] in gone)]
        write_status(g, time.time(), *self.w.account, self.positions, ts_utc=int(time.time()), killed=int(killed),
                     paused=int(ctl["pause"]), manual_window=int(window))

    def run(self) -> None:
        while not self.stop.wait(self.every):
            with suppress(PermissionError):                             # a reader has the file open just now
                self.look()

    def __enter__(self) -> ActingEa:
        self.look()
        self.start()
        return self

    def __exit__(self, *a: object) -> None:
        self.stop.set()
        self.join()


def _calendar(cfg: dict, tmp: Path, now_s: float) -> None:
    """The rolling calendar of a terminal: this week's releases."""
    term = tmp / "CAL" / "terminal64.exe"
    files = term.parent / "MQL5" / "Files"
    files.mkdir(parents=True)
    cfg["bridges"] = {"cal": {"terminal": str(term)}}
    cfg["server_time"] = "eet"
    day0 = int(now_s // DAY) * DAY
    rows = [(day0 + d * DAY + h * 3600 + m * 60, code, name, imp) for d, h, m, code, name, imp in (
        (0, 13, 30, "retail-sales", "小売売上高", 3), (0, 19, 0, "fed-interest-rate-decision", "FRB 政策金利", 3),
        (0, 19, 30, "fomc-press-conference", "FOMC 記者会見", 3), (1, 13, 30, "initial-jobless-claims", "新規失業保険申請件数", 3),
        (2, 13, 30, "core-pce-price-index", "PCE 物価指数", 3))]
    cols = ("value_id", "event_id", "time_server", "time_mode", "currency", "country", "importance", "sector",
            "event_code", "name", "actual", "forecast", "prev", "revised_prev", "unit", "multiplier")
    lines = ["\t".join(cols)]
    lines += ["\t".join(map(str, (i, i, ts + 7200, 0, "USD", "US", imp, 1, code, name, "", "", "", "", 0, 0)))
              for i, (ts, code, name, imp) in enumerate(rows)]
    (files / "botterter_calendar.tsv").write_text("\n".join(lines) + "\n", encoding="utf-8")


def build(tmp: Path, now_s: float = NOW) -> SimpleNamespace:
    """The whole world below tmp: {root, cfg, g, now, views (arguments of Views), versions}."""
    root, clock = make_root(tmp), [now_s]
    live_term = tmp / "LIVE"
    live_term.mkdir()
    cfg, g = gold_cfg(tmp, root, gold={**GOLD, "live": {"terminal": str(live_term / "terminal64.exe")}})
    _calendar(cfg, tmp, now_s)
    with mock.patch("time.time", lambda: clock[0]):
        world = SimpleNamespace(root=root, cfg=cfg, g=g, now=now_s, versions={}, magic={}, asked={})
        _lane(world, clock)
        clock[0] = now_s
        _live(world)
        _papers(world, clock)
        _research_lanes(world)
        _watched(world)
    world.views = {"root": root, "settings": lambda: (cfg, g), "autofix": root / "autofix", "clock": lambda: now_s,
                   "task": lambda: {"running": False, "next": now_s + 7800, "last": now_s - 9 * 3600 - 640}}
    return world


def _lane(w: SimpleNamespace, clock: list[float]) -> None:
    """Modules, gates, tests, the forward demo."""
    rows, log = [], []
    today = F.server_date(w.now, w.g["server_time"])
    lines = [f"{n}: \"{m[-1]}\"" for n, m in MODULES.items()] + [f"{IDEA}: \"{IDEA_JA}\""]
    (w.root / "strategies" / "gold" / "summaries_ja.yaml").write_text("\n".join(lines) + "\n", encoding="utf-8")
    parts, first = ("why", "entry", "exit", "weak"), DETAILS["gold_sample_trend"]
    (w.root / "strategies" / "gold" / "details_ja.yaml").write_text(json.dumps(
        {n: dict(zip(parts, DETAILS.get(n, first))) for n in (*MODULES, IDEA)}, ensure_ascii=False), encoding="utf-8")
    with GoldRegistry(root=w.root) as reg:
        oldest_first = sorted(enumerate(MODULES.items()), key=lambda x: -x[1][1][3])
        for i, (name, (stage, edge, per_day, ago, what)) in oldest_first:
            path = write_module(w.root, name)
            path.write_text(re.sub(r"^TIMEFRAME: \w+", f"TIMEFRAME: {what.split('：')[0]}", path.read_text("utf-8"),
                                   flags=re.M), encoding="utf-8")
            m = load_module(path, w.root)
            pin_module(m, w.root)
            v = w.versions[name] = m.version
            clock[0] = w.now - (ago + 1) * DAY - 3 * 3600
            for k in range(1 + i % 3):
                t = synthetic_trades(*WINDOW, edge, per_day, seed=900 + 10 * i + k, sd=1.2, spread_cost=40.0,
                                     risk=2500.0)
                _record(reg, w.root, f"t{i}-{k}", "test", name, v, t, {"be": 0.0, "slow": 50.0 + 25 * k},
                        research="20261214-160013")
            if stage == "queued":
                reg.request_gate(name, v, "gold_trend", 2, None)
                continue
            s = _gate(reg, w.root, w.g, name, v, edge, per_day, 200 + 10 * i,
                      edge if stage == "failed" else max(edge, 0.25))
            if stage == "failed":
                continue
            assert reg.gate_result(name, v)["passed"], name
            clock[0] = w.now - ago * DAY
            magic = w.magic[name] = reg.slot(name, v)
            reg.forward_event(name, v, "entered", {"magic": magic, "build": "fwd-sample", "tier": "strong"})
            first = F.server_date(clock[0], w.g["server_time"])
            days = weekdays(first, today + timedelta(days=1))
            mine = fills(name, v, magic, "fwd-sample", days, 1.3, edge, 9000.0, 0.06, 30 + i)
            log += mine
            r = np.array([x["r"] for x in mine])
            tier, business = F.evidence_tier(s, w.g["forward"]), len(weekdays(first, today))
            row = {"name": name, "version": v, "magic": magic, "status": reg.status(name, v), "entered": str(first),
                   "days": business, "closes": len(mine), "net": float(sum(x["net"] for x in mine)),
                   "r": float(r.sum()), "r_trades": len(mine), "live_closes": max(0, len(mine) - i % 4),
                   "live_r": float(r.sum()),
                   "unseen_t": round(0.4 + 2.2 * edge / 0.3, 2), "need_t": 1.5, "cost_ratio": 1.7 if name.endswith("sar") else 1.05,
                   "dd_r": float(np.min(np.append(np.cumsum(r) - np.maximum.accumulate(np.cumsum(r)), 0.0))),
                   "gate_dd_r": s["oos_max_dd_r"], "tier": tier, "slow": False, "removed": False, "skips_shared": 0,
                   "look_day": F.look_days(tier, w.g["forward"], business)[0]}
            if stage in ("candidate", "live"):
                clock[0] = w.now - (0.4 if stage == "candidate" else 24 - i) * DAY
                reg.forward_event(name, v, "alarm", {"why": f"{row['days']} 営業日・決済 {len(mine)} 回"})
                w.asked[name] = f"{row['days']} 営業日・決済 {len(mine)} 回"
            if stage == "live":
                clock[0] += 5400
                reg.approve(name, v, "approve", 42, m.sha256)
                clock[0] += 900
                reg.forward_event(name, v, "live_entered", {"magic": magic, "build": "live-sample", "params": {}})
            if stage == "removed":
                clock[0] = w.now - 3 * DAY
                reg.forward_event(name, v, "removed", {"why": "20 営業日たって R が 0 以下でした（枠が満員のため）"})
                row["removed"] = True
            row["status"] = reg.status(name, v)
            rows.append(row)
        clock[0] = w.now - 9 * 3600
        v = w.versions[IDEA] = hashlib.sha256(IDEA.encode()).hexdigest()[:12]
        for k in range(2):
            t = synthetic_trades(*WINDOW, 0.1, 1, seed=70 + k, sd=1.2, spread_cost=40.0, risk=2500.0).iloc[::6]
            _record(reg, w.root, f"idea-{k}", "test", IDEA, v, t, {"hold": 30.0 + 30 * k}, research="20261216-040012")
        _record(reg, w.root, "idea-2", "test", IDEA, v, t, {"hold": 90.0}, research="20261216-040012", status="timeout",
                message="no result within 120 min")
    F.forward_state_path(w.root).write_text(json.dumps({"day": str(today), "ts": w.now - 9 * 3600, "rows": rows}),
                                            encoding="utf-8")
    _csv(L.host_dir(w.g) / "host_111.csv", pd.DataFrame(log, columns=TRADE_COLS))


def _live(w: SimpleNamespace) -> None:
    """The real account: its trades, daily records and status."""
    g, names = w.g, ("gold_sample_trend", "gold_sample_level")
    today, log = F.server_date(w.now, g["server_time"]), []
    lately = pd.Timestamp(C.server_now(g, w.now) - 5400, unit="s")
    for i, name in enumerate(names):
        who = (name, w.versions[name], w.magic[name], "live-sample")
        start = min(pd.Timestamp(today) + pd.Timedelta(hours=9 + i), lately)
        log += fills(*who, weekdays(today - timedelta(days=22 - i), today), 1.2, 0.35, 2600.0, 0.01, 60 + i)
        log += [{**x, "open_time": start, "signal_time": start, "close_time": start + pd.Timedelta(minutes=72)}
                for x in fills(*who, [today] * 4, 1.0, 0.4, 2600.0, 0.01, 80 + i)[:1]]                     # one today
    t = pd.DataFrame(log, columns=TRADE_COLS).sort_values("close_time")
    _csv(L.host_dir(g) / "host_222.csv", t)
    prev, days = None, weekdays(t["close_time"].min().date(), today)
    for d in days:
        balance = START + float(t.loc[t["close_time"].dt.date <= d, "net"].sum())
        clock = LR._server_s(d + timedelta(days=1)) + 60
        row = LR.new_rows([d], t[t["close_time"].dt.date <= d],
                          {"server_time": str(clock), "balance": str(balance)}, prev)
        LR.write_days(row, w.root)
        prev = row[0]

    def net(first: date) -> float:
        return float(t.loc[t["close_time"] >= pd.Timestamp(first), "net"].sum())
    C.add_window(g, w.now + 2 * DAY, w.now + 2 * DAY + 5400, "FRB 議長の講演")
    w.account = (START + float(t["net"].sum()), net(today - timedelta(days=today.weekday())), net(today.replace(day=1)))
    w.positions = [(w.magic[names[0]], "buy", 0.01, 4212.35, 4205.10, 4226.80, 1240.0)]
    write_status(g, w.now, *w.account, w.positions)


def _watched(w: SimpleNamespace) -> None:
    """The demo's EA and the worker run, and the watch found nothing wrong with them."""
    st = w.root / "state"
    for p, x in ((st / "gold_watch.json", {"alerted": {}}), (st / "fx" / "gold" / "host_fwd.json", {}),
                 (st / "fx" / "gold" / "worker_status.json", {})):
        p.write_text(json.dumps(x), encoding="utf-8")


def _papers(w: SimpleNamespace, clock: list[float]) -> None:
    """日報, comments, the questions for the human and a fix that waits."""
    out, path = [], w.root / "state" / "gold_agent_runs.jsonl"
    for k, h in enumerate((85, 77, 57, 45, 33, 21, 9)):
        ts = w.now - h * 3600 - 640
        run = datetime.fromtimestamp(ts, timezone.utc).strftime("%Y%m%d-%H%M%S")
        day = datetime.fromtimestamp(ts + 9 * 3600, timezone.utc)
        answer = "#1「夜の時間帯も試せますか？」: 試しました。スプレッドが広く、プラスになりませんでした。" if k == 5 else \
            "未回答のコメントはありませんでした。"
        out.append({"run_id": run, "started": ts, "finished": ts + 2400 + 60 * k,
                    "strategies": [{"name": "gold_sample_next", "version": "x"}] if k == 6 else [],
                    "candidates_touched": {"gold_tests": k},
                    "warnings": ["wiki page missing: wiki/fx_gold/gold_sample_next.md"] if k == 3 else [],
                    "summary": REPORT.format(day=f"{day:%Y-%m-%d}", run=run, n=14 + k, gates=int(k == 6),
                                             answer=answer)})
        f = w.root / "reports" / "fx_gold" / "daily" / f"{day:%Y-%m-%d_%H%M}.md"
        f.parent.mkdir(parents=True, exist_ok=True)
        checks = ["## ⚠ 要確認", *warnings_ja(out[-1]["warnings"]), "", ""] if out[-1]["warnings"] else []
        f.write_text(f"# GOLD EA（MT5 / XM KIWAMI極）日報 {day:%Y-%m-%d %H:%M}（実行ID `{run}`）\n\n" + "\n".join(checks)
                     + f"## エージェントの報告\n\n{out[-1]['summary']}\n## 検証結果（自動集計）\n\n_ゲートで検証した戦略はありません_\n", encoding="utf-8")
    path.write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in out), encoding="utf-8")
    w.runs = [x["run_id"] for x in out]
    comments.record_post("900", w.runs[4], "daily", w.root)
    comments.record_post("901", w.runs[6], "daily", w.root)
    comments.ingest(1, 5, 42, "human", "夜の時間帯も試せますか？", 900, ts=w.now - 30 * 3600, root=w.root)
    (w.root / "research" / "gold_answers.json").write_text(json.dumps(
        {"answered": [{"id": 1, "summary": "試しました。スプレッドが広く、プラスになりませんでした。"}]}), encoding="utf-8")
    clock[0] = w.now - 20 * 3600
    comments.record_answers(w.runs[5], w.root)
    clock[0] = w.now
    comments.ingest(2, 5, 42, "human", "このチャートのように、急落のあとの戻りを取る形はどうですか？", 901, ["att/x.png"], w.now - 4 * 3600, w.root)
    (w.root / "state" / "autofix").mkdir(parents=True, exist_ok=True)
    (w.root / "state" / "autofix" / "decisions.json").write_text(json.dumps({"items": {
        "gold-sample-question": {"domains": ["gold"], "status": "open", "question": "金曜の夜の新規を、何時まで許しますか？",
                                 "options": ["今のまま（22 時まで）", "20 時まで", "金曜の夜は入らない"],
                                 "detail": "直近 1 年の金曜 20 時以降の取引は 41 回、-3.2R でした。"},
        "gold-sample-answered": {"domains": ["gold"], "status": "resolved", "question": "重なる 2 本のうち、どちらを残しますか？",
                                 "answer": "(a) gold_sample_level に入れ替える", "closed_at": w.now - 5 * 3600},
        "hl-other": {"domains": ["hl"], "status": "open", "question": "GOLD ではない質問"}}}, ensure_ascii=False),
        encoding="utf-8")
    lines = lambda *rows: "".join(json.dumps(x, ensure_ascii=False) + "\n" for x in rows)             # noqa: E731
    (w.root / "state" / "autofix" / "proposals.jsonl").write_text(lines(
        {"id": "gold-20261215-160013", "domain": "gold", "status": "no_change", "finished": w.now - 21 * 3600,
         "items": [
            {"kind": "info", "title": "新しい懸念なし"},
            {"kind": "protected", "title": "テスト報告に R で数えた PF を足す",
             "summary": "人間が管理するファイルなので、提案だけです。"}]},
        {"id": "gold-20261216-040012", "domain": "gold", "status": "proposed", "finished": w.now - 9 * 3600, "items": [
            {"kind": "bug", "fixed": False, "title": "まだ直していない不具合"},
            {"kind": "bug", "fixed": True, "title": "期間の終わりの日が 1 日ずれていた"},
            {"kind": "bug", "fixed": True, "title": "取引のない日を数えていた"}]}), encoding="utf-8")
    pool = ("gold_sample_pool", w.versions["gold_sample_pool"])
    (w.root / "state" / "reviews.jsonl").write_text(lines(
        {"domain": "gold", "name": "@".join(pool), "started": w.now - 31 * DAY, "verdict": "concern",
         "summary": "ゲートの結果を無効にする欠陥は見つかりませんでした。利益は、値動きの大きい月に偏っています。", "issues": [
             {"severity": "high", "title": "利益が 3 つの月に集中している", "evidence": "上位 3 か月を除くと、1 回平均は +0.02R です。"},
             {"severity": "low", "title": "コスト耐性は十分", "evidence": "スプレッドを 2 倍にしても、プラスのままです。"}]},
        {"domain": "hl", "name": "@".join(pool), "started": w.now, "verdict": "reject", "summary": "GOLD ではない検査"}),
        encoding="utf-8")
    with GoldRegistry(root=w.root) as reg:
        reg.forward_event(*pool, old_years.EVENT, {
            "seen": {"n": 310, "avg_r": 0.05, "t": 0.9,
                     "years": {"2018": [60, 0.02], "2019": [120, -0.01], "2020": [130, 0.11]}},
            "hidden": {"n": 330, "avg_r": 0.03, "t": 0.6,
                       "years": {"2021": [110, 0.04], "2022": [110, -0.02], "2023": [110, 0.07]}},
            "cost": 1.0})
    (w.root / "autofix").mkdir()
    (w.root / "autofix" / "autofix_pins.json").write_text(json.dumps({"pins": {
        "gold-20261216-040012": {"status": "pending", "domain": "gold", "posted_at": w.now - 8.9 * 3600,
                                 "files": ["src/botterter/fx/gold/screen.py", "tests/test_fx_gold_screen.py"]},
        "eq-1": {"status": "pending", "domain": "eq", "files": ["x.py"]}}}), encoding="utf-8")


def _research_lanes(w: SimpleNamespace) -> None:
    """The lanes that only do research: the Nikkei goes on, the currencies used up their looks at the sealed years."""
    for name in ("fx.yaml", "fx_majors.yaml"):
        shutil.copy(PROJECT_ROOT / "config" / name, w.root / "config" / name)
    w.lane_runs = {}
    for lane, made, seals in ((lanes.LANES[0], 3, 0), (lanes.LANES[1], 2, 4)):
        out = []
        for k, h in enumerate((55, 31, 7)):
            ts = w.now - h * 3600
            run = datetime.fromtimestamp(ts, timezone.utc).strftime("%Y%m%d-%H%M%S")
            ideas = [{"name": f"{lane.key}_{k}_{i}", "version": f"{lane.key}{k}{i}", "to": "test failed"}
                     for i in range(made)]
            if lane.key == "majors" and k == 2:
                ideas[0]["to"] = "seal failed"
            out.append({"run_id": run, "started": ts, "finished": ts + 300, "strategies": ideas, "warnings": [],
                        "candidates_touched": {f"{lane.key}_tests": made, f"{lane.key}_total": made * (k + 1)},
                        "summary": f"# {lane.name} の研究日報\n\n## 結論\n{made}案を測り、**合格はありません**でした（{k + 1} 回目）。"
                                   "\n\n## 懸念\nなし"})
            f = daily_report_path(ts, w.root / "reports" / lane.key / "daily")
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(f"# {lane.name} 研究日報\n\n## エージェントの報告\n\n{out[-1]['summary']}\n", encoding="utf-8")
            with lane.registry(w.root) as reg, reg.db:
                for x in ideas:
                    reg.db.execute("insert into trials (ts, run_id, name, version, kind, passed, result_json, source) "
                                   "values (?, ?, ?, ?, 'x', ?, '{}', '')",
                                   (ts, run, x["name"], x["version"], int(x["to"] != "test failed")))
        with lane.registry(w.root) as reg, reg.db:
            for i in range(seals):
                reg.db.execute("insert into seals (ts, name, version, passed) values (?, ?, ?, 0)",
                               (w.now, f"s{i}", f"s{i}"))
        (w.root / "state" / f"{lane.key}_agent_runs.jsonl").write_text(
            "".join(json.dumps(x, ensure_ascii=False) + "\n" for x in out), encoding="utf-8")
        w.lane_runs[lane.key] = [f"{lane.key}-{x['run_id']}" for x in out]


def posts(w: SimpleNamespace) -> list[tuple[float, dict]]:
    """(when, event) of the last days, as ops sends them."""
    m = {n: f"module/{n}@{v}" for n, v in w.versions.items()}
    pool = f"gold_sample_pool@{w.versions['gold_sample_pool']}"

    def ev(hours_ago: float, kind: str, text: str, **kw) -> tuple[float, dict]:
        return w.now - hours_ago * 3600, {"kind": kind, "domain": "gold", "text": text, **kw}
    return [
        ev(60, "gate", "❌ **GOLD ゲート 不合格** `gold_sample_orb`\n📝 M5：米国の取引開始から 30 分の値幅を抜けた方向へ入る\n\n**合否を決める項目**\n"
           "✅ 実ティックの割合: 98%（基準 95% 以上）\n❌ 直近 2 区間: -21,300 円・-8.5 R・84 回", ref=m["gold_sample_orb"]),
        ev(31, "alert", "⚠ GOLD ワーカーのフォワードの評価が失敗しました: デモ口座に接続できません。15 分ごとに自動で再試行します。"),
        ev(30.6, "alert", "✅ GOLD ワーカーのフォワードの評価が復旧しました"),
        ev(16, "gold_result", "📊 **GOLD 本番の日報　12/15（火）**\n-# 日本時間 12/15 07:00〜12/16 07:00\n"
           "🟢 **+3,120 円**（+1.2 R、+1.02%）　取引 3 回（2 勝 1 敗）\n残高 **311,480 円**｜今週 +4,010 円｜今月 +9,730 円｜通算 +11,480 円"),
        ev(10, "gold_live", "✅ GOLD 本番の MT5 が XM のサーバーにまたつながりました（切断は 4 分）"),
        ev(9.6, "gold_candidate", f"🔔 GOLD `gold_sample_pool` がフォワードで本番候補の条件を満たしました: {w.asked['gold_sample_pool']}\n"
           "本番口座に昇格しますか？"
           "（昇格すると GOLD ワーカーが本番ホスト EA に自動で組み込みます。発注するのは EA で、損失上限・指標停止・停止ボタンが効きます。最初の決済 30 回は"
           "試用期間で、その損失が残高の 10% に達したら自動で外します）\n研究が見ていない取引（ゲートの最終確認期間とフォワード）の合計の強さは t = 2.6 です。\n"
           "残高 311,480 円なら、1 回のリスクは残高の 0.9% ほどです（中央値）。\n本番は今 2 本です（上限 3 本）。", strategy=pool),
        ev(8.4, "daily", f"📓 GOLD の研究 `{w.runs[-1]}` 完了（46.0分）\n探索テスト 6 回、ゲート依頼: `gold_sample_next` vx\n"
           "この投稿に返信すると、その内容は次の GOLD 研究が読んで答えます。", run_id=w.runs[-1]),
        ev(8.3, "strategy", "📋 **戦略の現状：GOLD EA（MT5・XM KIWAMI極）**（12/16 14:20）\n\n"
           "**■ ゲートに送ったモジュール**\n- `gold_sample_trend`：本番稼働中\n- `gold_sample_pool`：本番昇格の質問中"),
        ev(8.2, "forward", "📈 **GOLD フォワードの状況**（KIWAMI デモ、12/16 14:21）\n\n"
           "動いている戦略 6 本（枠 4/30）：決済 118 回、合計 +84,300 円（今日 +0 円）"),
        ev(8.1, "backtest", f"🧪 **GOLD バックテスト** `{IDEA}`\n📝 {IDEA_JA}\n🟢 **プラス　+8,200 円（+3.3 R）**\n"
           "取引 55 回｜勝率 49%｜PF 1.18", ref="test/15"),
        ev(3, "decision", "❓ 人間の判断待ち `gold-sample-question` [GOLD]\n金曜の夜の新規を、何時まで許しますか？\n(a) 今のまま（22 時まで）\n(b) 20 時まで\n"
           "(c) 金曜の夜は入らない\n判断材料: 直近 1 年の金曜 20 時以降の取引は 41 回、-3.2R でした。\n下のボタンで選んでください。",
           strategy="gold-sample-question"),
        ev(0.2, "gold_live", "⏳ 指標の時間帯に入ったので、新規を止めています（FRB 政策金利）")]


def isolated(w: SimpleNamespace, patch: Callable[[object, str, object], None]) -> None:
    """The operations that reach beyond the lane's folder stay in the made-up world: the queue of decisions, a merge,
    the restart of MT5. patch: setattr, or a test's monkeypatch.setattr."""
    from botterter.agent import fixer
    from botterter.ops import autofix_watch as af
    from botterter.ops import gold_panel as P
    from botterter.ops import post_merge
    from botterter.ops.gold_app import asks

    patch(asks, "WORK_FROM", 0.0)                           # the made-up days are before it
    at = w.root / "state" / "autofix"
    for name, path in (("DECISIONS", at / "decisions.json"), ("DECISIONS_MD", w.root / "reports" / "decisions.md"),
                       ("AUTOFIX_DIR", at), ("OUTCOMES", at / "outcomes.jsonl")):
        patch(fixer, name, path)

    def close(status: str, said: str) -> Callable[[str, object, af.AutofixStore], str]:
        def do(fix_id: str, who: object, store: af.AutofixStore) -> str:
            with store.transaction() as d:
                d["pins"][fix_id].update(status=status, by=who)
            return said.format(fix_id)
        return do
    patch(af, "merge", close("merged", "✅ 自動修正 `{}` を main にマージしました（見本）。"))
    patch(af, "discard", close("discarded", "🗑 自動修正 `{}` を破棄しました（見本）。"))
    patch(post_merge, "start_error", lambda: None)
    patch(P, "restart", lambda g, who, root=None: "🔄 本番の MT5 を再起動しました（見本）。EA は動いています（建玉 1 件）。")


async def preview(port: int, real: bool) -> None:
    """Prints what ops would post on Discord. With the clock running every button works."""
    from botterter.ops.gold_app import GoldApp
    from botterter.ops.gold_app.views import Views

    tmp, now, say = Path(tempfile.mkdtemp(prefix="gold-app-")), time.time() if real else NOW, asyncio.Queue()
    clock = time.time if real else (lambda: now)
    w = build(tmp, now)
    isolated(w, setattr)
    kept = Path(__file__).resolve().parents[1] / "tmp" / f"gold_app_{port}.sqlite"
    app = GoldApp(port, say, Views(**{**w.views, "clock": clock}), kept, clock)
    app.actions.to_stop = lambda: w.g
    n = app.notifier
    for ts, ev in [] if n.store.inbox() else posts(w):
        n.clock = n.throttle.clock = lambda ts=ts: ts
        await n.take(ev)
        n.outbox.get_nowait()                               # it is old: no notification
    n.clock = n.throttle.clock = clock

    async def codes() -> None:
        while True:
            app._code = ("12345678", clock() + 60)          # used, or too often wrong: valid again
            await asyncio.sleep(1)

    async def discord() -> None:
        while True:
            print("Discord:", (await say.get())["text"], flush=True)

    if real:
        ActingEa(w, 2.0).start()
    await asyncio.gather(app.run(), n.run(), codes(), discord())


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    asyncio.run(preview(int(sys.argv[1]), "now" in sys.argv[2:]))
